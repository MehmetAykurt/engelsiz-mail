# -*- coding: utf-8 -*-
"""Başlığı okunamayan tek ileti, klasör eşitlemesinin tamamını durdurmamalıdır."""

import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support.module_loader import load_mail_module, module  # noqa: E402


IYI = (
    b'1 (UID 11 X-GM-MSGID 100 X-GM-THRID 200 FLAGS (\\Seen) '
    b'INTERNALDATE "01-Jan-2026 10:00:00 +0000" RFC822.SIZE 321 '
    b'BODY[HEADER.FIELDS (FROM TO SUBJECT)] {40}',
    b"From: a@example.com\r\nSubject: Merhaba\r\n\r\n",
)
# Sunucu başlık bölümü için NIL döndürür: tuple yok, ham başlık baytı yok.
BASLIKSIZ = [
    b'2 (UID 12 X-GM-MSGID 101 X-GM-THRID 201 FLAGS () '
    b'INTERNALDATE "02-Jan-2026 10:00:00 +0000" RFC822.SIZE 55 '
    b'BODY[HEADER.FIELDS (FROM TO SUBJECT)] NIL)'
]


class SahteImap:
    def __init__(self, yanitlar):
        self.yanitlar = yanitlar
        self.untagged_responses = {"UIDVALIDITY": [b"7"]}

    def uid(self, komut, uidler, *ayrinti):
        if komut == "FETCH":
            sonuc = []
            for uid in str(uidler).split(","):
                sonuc.extend(self.yanitlar[uid])
            return "OK", sonuc
        raise AssertionError(komut)


class TestBozukBaslikliIleti(unittest.TestCase):
    def setUp(self):
        self.kaydedilen = []
        self.tamamlanan = []
        mail_store = module(
            "mail.mail_store",
            bayrak_paketini_kaydet=lambda *a: None,
            baslik_paketini_kaydet=lambda hesap, klasor, uv, kayitlar: self.kaydedilen.extend(kayitlar),
            hesap_ve_klasor_hazirla=lambda *a: (1, 1, False),
            kayitli_uidleri_al=lambda *a: set(),
            klasor_senkronizasyonunu_tamamla=lambda klasor, uv, uidler: self.tamamlanan.append(list(uidler)),
        )
        logger = module("mail.logger", hata_kaydet=mock.Mock(), uyari_kaydet=mock.Mock())
        self.logger = logger
        cm = load_mail_module("header_sync", stubs={"mail.mail_store": mail_store, "mail.logger": logger})
        self.hs = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def test_basliksiz_ileti_yine_de_kaydedilir_ve_esitleme_tamamlanir(self):
        imap = SahteImap({"11": [IYI, b")"], "12": BASLIKSIZ})
        sonuc = self.hs.klasor_basliklarini_senkronize_et(
            imap, "kisi@example.com", "Gelen Kutusu", "INBOX", sunucu_uidleri=["11", "12"]
        )
        self.assertFalse(sonuc["iptal_edildi"])
        self.assertEqual(["11", "12"], sorted(k["uid"] for k in self.kaydedilen))
        self.assertEqual([["11", "12"]], [sorted(u) for u in self.tamamlanan])
        bozuk = next(k for k in self.kaydedilen if k["uid"] == "12")
        # İleti listede görünmeye devam eder: kimlik, bayrak ve tarih bilgisi korunur.
        self.assertEqual("101", bozuk["gmail_message_id"])
        self.assertEqual(55, bozuk["size_bytes"])
        self.assertEqual("", bozuk["subject"])

    def test_iyi_ileti_bozuk_komsusundan_etkilenmez(self):
        imap = SahteImap({"11": [IYI, b")"], "12": BASLIKSIZ})
        self.hs.klasor_basliklarini_senkronize_et(
            imap, "kisi@example.com", "Gelen Kutusu", "INBOX", sunucu_uidleri=["11", "12"]
        )
        iyi = next(k for k in self.kaydedilen if k["uid"] == "11")
        self.assertEqual("Merhaba", iyi["subject"])
        self.assertEqual(["\\Seen"], iyi["flags"])

    def test_beklenmeyen_ayristirma_hatasi_tek_iletiye_sinirli_kalir(self):
        imap = SahteImap({"11": [IYI, b")"], "12": BASLIKSIZ})
        gercek = self.hs.baslik_kaydini_hazirla

        def bazen_patlayan(uid, fetch, basliksiz=False):
            if str(uid) == "11" and not basliksiz:
                raise ValueError("beklenmeyen")
            return gercek(uid, fetch, basliksiz=basliksiz)

        with mock.patch.object(self.hs, "baslik_kaydini_hazirla", bazen_patlayan):
            self.hs.klasor_basliklarini_senkronize_et(
                imap, "kisi@example.com", "Gelen Kutusu", "INBOX", sunucu_uidleri=["11", "12"]
            )
        self.assertEqual(["11", "12"], sorted(k["uid"] for k in self.kaydedilen))
        self.assertEqual(1, len(self.tamamlanan))


if __name__ == "__main__":
    unittest.main()
