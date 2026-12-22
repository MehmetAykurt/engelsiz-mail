# -*- coding: utf-8 -*-
"""Son iyileştirmeler: gecikmiş toplu silme koruması, hesap silince önbellek, kişi sınırı."""

import importlib
import json
import os
import pathlib
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support import FakeIMAP, load_mail_module, module, temporary_database  # noqa: E402
from test_deletion_queue_and_processing import (  # noqa: E402
    deletion_environment,
    message_record,
    seed_folder,
)

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
MAIN_WINDOW_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "main_window.py"
TRASH = '"[Gmail]/Trash"'


def _toplu_islem(database, gecikme_saniye):
    """Kuyruğa alınmış toplu işi, istenen yaşta döndürür."""
    with database.veritabani_baglantisi(yazma=True) as db:
        db.execute(
            "UPDATE pending_bulk_operations SET created_at = ?",
            (int(time.time()) - int(gecikme_saniye),),
        )
    with database.veritabani_baglantisi() as db:
        return dict(db.execute(
            "SELECT pbo.*, a.email FROM pending_bulk_operations pbo "
            "JOIN accounts a ON a.id = pbo.account_id"
        ).fetchone())


def _sahte_imap(uidvalidity, sunucu_uidleri):
    imap = FakeIMAP()
    imap.script("response:UIDVALIDITY", ("OK", [str(uidvalidity).encode()]))
    imap.uid_responses["SEARCH"] = ("OK", [" ".join(str(u) for u in sunucu_uidleri).encode()])
    imap.uid_responses["FETCH"] = (
        "OK",
        [(f"{i} (UID {u} X-GM-MSGID {u}000)".encode(), b"") for i, u in enumerate(sunucu_uidleri, 1)],
    )
    return imap


class TestGecikmisTopluSilmeKorumasi(unittest.TestCase):
    def _calistir(self, gecikme, sunucu_uidvalidity=111, yerel_mesajlar=True):
        with deletion_environment() as (database, _workspace, store, pending, _wx):
            seed_folder(
                store, "kullanici@example.com", TRASH, "Çöp", 111,
                [message_record(1, "501"), message_record(2, "502")] if yerel_mesajlar else [],
            )
            pending.toplu_silme_istegini_kuyruga_al(
                "kullanici@example.com", "empty_trash", TRASH, "cop", "permanent", TRASH,
            )
            bulk = _toplu_islem(database, gecikme)
            imap = _sahte_imap(sunucu_uidvalidity, [1, 2, 5, 6])
            pending._toplu_islem_anlik_goruntusunu_hazirla(imap, bulk)
            with database.veritabani_baglantisi() as db:
                return [int(r["source_uid"]) for r in db.execute(
                    "SELECT source_uid FROM pending_deletions ORDER BY source_uid"
                ).fetchall()]

    def test_gecikmis_islem_istekten_sonra_gelen_iletileri_silmez(self):
        self.assertEqual([1, 2], self._calistir(gecikme=3600))

    def test_hemen_islenen_istek_eskisi_gibi_tum_klasoru_kapsar(self):
        self.assertEqual([1, 2, 5, 6], self._calistir(gecikme=5))

    def test_uidvalidity_degistiyse_tavan_guvenilmez_oldugundan_uygulanmaz(self):
        self.assertEqual([1, 2, 5, 6], self._calistir(gecikme=3600, sunucu_uidvalidity=999))

    def test_yerel_bilgi_yoksa_tavan_uygulanmaz(self):
        self.assertEqual([1, 2, 5, 6], self._calistir(gecikme=3600, yerel_mesajlar=False))


class TestHesapSilinceYerelVeri(unittest.TestCase):
    def test_onbellek_temizlenir(self):
        with deletion_environment() as (database, workspace, store, pending, _wx):
            seed_folder(store, "kullanici@example.com", "INBOX", "Gelen", 111, [message_record(10, "9")])
            (workspace.attachment_dir / "x").mkdir(parents=True, exist_ok=True)
            (workspace.attachment_dir / "x" / "ek.txt").write_text("ek", encoding="utf-8")
            maintenance = importlib.import_module("mail.database_maintenance")
            sonuc = maintenance.hesap_silme_sonrasi_yerel_veriyi_temizle()
            with database.veritabani_baglantisi() as db:
                kalan = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        self.assertEqual("temizlendi", sonuc["durum"])
        self.assertEqual(0, kalan)
        self.assertFalse((workspace.attachment_dir / "x").exists())

    def test_bekleyen_silme_varsa_hicbir_sey_silinmez(self):
        with deletion_environment() as (database, _workspace, store, pending, _wx):
            seed_folder(store, "kullanici@example.com", "INBOX", "Gelen", 111, [message_record(10, "9")])
            pending.silme_isteklerini_kuyruga_al(
                "kullanici@example.com", "INBOX", "gelen", [10], "trash", TRASH,
            )
            maintenance = importlib.import_module("mail.database_maintenance")
            sonuc = maintenance.hesap_silme_sonrasi_yerel_veriyi_temizle()
            with database.veritabani_baglantisi() as db:
                mesaj = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
                kuyruk = db.execute("SELECT COUNT(*) FROM pending_deletions").fetchone()[0]
        self.assertEqual("bekleyen_var", sonuc["durum"])
        self.assertEqual(1, mesaj)
        self.assertEqual(1, kuyruk)

    def test_arayuz_onbellek_sorusunu_sorar(self):
        kaynak = MAIN_WINDOW_PY.read_text(encoding="utf-8")
        self.assertIn("hesap_silme_sonrasi_yerel_veriyi_temizle", kaynak)
        self.assertIn("e-posta önbelleği de silinsin mi", kaynak)


class TestKisiSiniri(unittest.TestCase):
    def _yukle(self):
        klasor = tempfile.mkdtemp()
        stubs = {
            "logHandler": module("logHandler", log=mock.Mock()),
            "globalVars": module("globalVars", appArgs=types.SimpleNamespace(configPath=klasor)),
        }
        cm = load_mail_module("contacts", stubs=stubs)
        contacts = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        os.makedirs(os.path.dirname(contacts.KISILER_DOSYASI), exist_ok=True)
        return contacts

    def _doldur(self, contacts, adet):
        kisiler = [{"ad": f"K{i:04d}", "soyad": "", "eposta": f"k{i}@example.com"} for i in range(adet)]
        with open(contacts.KISILER_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(kisiler, f)
        return kisiler

    def test_sinira_ulasinca_yeni_kisi_kayit_kaybi_olmadan_reddedilir(self):
        contacts = self._yukle()
        kisiler = self._doldur(contacts, contacts.AZAMI_KISI_SAYISI)
        with self.assertRaises(contacts.MailHatasi) as hata:
            contacts.kisi_ekle_veya_guncelle({"ad": "Yeni", "soyad": "", "eposta": "yeni@example.com"})
        self.assertIn(str(contacts.AZAMI_KISI_SAYISI), str(hata.exception))
        with open(contacts.KISILER_DOSYASI, encoding="utf-8") as f:
            self.assertEqual(len(kisiler), len(json.load(f)))

    def test_sinirdayken_mevcut_kisi_guncellenebilir(self):
        contacts = self._yukle()
        self._doldur(contacts, contacts.AZAMI_KISI_SAYISI)
        self.assertTrue(contacts.kisi_ekle_veya_guncelle({"ad": "Degisti", "soyad": "", "eposta": "k5@example.com"}))
        with open(contacts.KISILER_DOSYASI, encoding="utf-8") as f:
            veri = json.load(f)
        self.assertEqual(contacts.AZAMI_KISI_SAYISI, len(veri))
        self.assertTrue(any(k["ad"] == "Degisti" for k in veri))

    def test_sinirin_altinda_ekleme_calisir(self):
        contacts = self._yukle()
        self._doldur(contacts, 3)
        self.assertTrue(contacts.kisi_ekle_veya_guncelle({"ad": "Yeni", "soyad": "", "eposta": "yeni@example.com"}))


if __name__ == "__main__":
    unittest.main()
