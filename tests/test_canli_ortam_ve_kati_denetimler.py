# -*- coding: utf-8 -*-
"""Canlı ortam wxWidgets C++ sınırlarını, uç MIME yapılarını ve zamanlama çakışmalarını sınayan katı testler."""

import importlib.util
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock

TESTS_DIR = pathlib.Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent
MAIL_KOKU = PROJECT_ROOT / "addon" / "globalPlugins" / "mail"

if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import FakeListCtrl, FakeWx, wxAssertionError


def _modul(ad, **uyeler):
    sonuc = types.ModuleType(ad)
    for uye_adi, deger in uyeler.items():
        setattr(sonuc, uye_adi, deger)
    return sonuc


class KatiArayuzVeCanliOrtamTestleri(unittest.TestCase):
    def test_fake_listctrl_sinir_asimi_wxassertionerror_firlatir(self):
        """Yeni sahte liste denetimimiz, C++ wxWidgets gibi sınır aşımlarında katı biçimde hata fırlatmalıdır."""
        liste = FakeListCtrl()
        liste.InsertColumn(0, "Klasörler")
        liste.InsertColumn(1, "Sayılar")

        # Boşken SetItem çağrısı hata vermelidir
        with self.assertRaises(wxAssertionError):
            liste.SetItem(0, 1, "test")

        # 1 öğe ekleyelim
        liste.InsertItem(0, "Gelen Kutusu")
        liste.SetItem(0, 1, "3 ileti")
        self.assertEqual(liste.GetItemText(0, 1), "3 ileti")

        # Var olmayan 2. indekse yazmaya çalışalım
        with self.assertRaises(wxAssertionError):
            liste.SetItem(2, 1, "hata")

        # Var olmayan sütuna yazmaya çalışalım
        with self.assertRaises(wxAssertionError):
            liste.SetItem(0, 99, "sütun hatası")

    def test_klasor_sayilari_liste_bosaltildigi_anda_gelirse_cokmez(self):
        """Kullanıcı klasör değiştirirken liste DeleteAllItems ile boşaldığı anda gelen CallAfter çökmemelidir."""
        sahteler = {
            "wx": FakeWx(),
            "logHandler": _modul("logHandler", log=Mock()),
            "mail": _modul("mail"),
            "mail.ui": _modul("mail.ui"),
            "mail.logger": _modul("mail.logger", hata_kaydet=Mock()),
            "mail.folder_counts": _modul("mail.folder_counts", klasor_secimi_sayisi_mesaji=lambda k, b: "5 ileti"),
            "mail.folders": _modul("mail.folders", klasor_gorunen_adi=lambda k: k),
            "mail.ui_helpers": _modul("mail.ui_helpers", pencere_kullanilabilir_mi=lambda p: True),
        }
        sahteler["mail"].__path__ = [str(MAIL_KOKU)]
        sahteler["mail.ui"].__path__ = [str(MAIL_KOKU / "ui")]

        eskiler = {ad: sys.modules.get(ad) for ad in sahteler}
        sys.modules.update(sahteler)
        try:
            sys.modules.pop("mail.ui.folder_view", None)
            spec = importlib.util.spec_from_file_location("mail.ui.folder_view", MAIL_KOKU / "ui" / "folder_view.py")
            fv = importlib.util.module_from_spec(spec)
            sys.modules["mail.ui.folder_view"] = fv
            spec.loader.exec_module(fv)

            # Gerçek katı FakeListCtrl kullanıyoruz
            katiliste = FakeListCtrl()
            katiliste.InsertColumn(0, "Klasörler")
            katiliste.InsertColumn(1, "Sayılar")
            # Liste tamamen BOŞ: GetItemCount() == 0

            class SahtePencere:
                def __init__(self):
                    self.liste = katiliste
                    self.liste_modu = "klasor"
                    self._klasor_sayisi_cache = {"Gelen Kutusu": {"toplam": 10, "okunmamis": 2}}
                    self.kategori_isimleri = ["Gelen Kutusu", "Taslaklar"]
                    self.ozel_klasorler = []
                def _bekleyen_toplu_islem_sayilarini_uygula(self, c):
                    return c
                def klasor_liste_ogeleri(self):
                    return fv.klasor_liste_ogeleri(self)

            pencere = SahtePencere()
            # Bu çağrı katı FakeListCtrl ile çalışacak; eğer kodda sınır denetimi yoksa wxAssertionError patlayacaktır!
            fv.klasor_sayilarini_gorunumde_guncelle(pencere, ["Gelen Kutusu", "Taslaklar"])

            # Şimdi listeye 1 öğe ekleyelim ama 2. öğe olan Taslaklar için güncelleyelim
            katiliste.InsertItem(0, "Gelen Kutusu")
            # Listede sadece 1 öğe var, Taslaklar indeksi 1 (yani sınır dışı).
            # Kodumuz görünen ada göre eşleşme yapıp eşleşmeyeni güvenle atlamalıdır.
            fv.klasor_sayilarini_gorunumde_guncelle(pencere, ["Taslaklar"])

            # Gelen Kutusu eşleştiğinde ise doğru güncellenmelidir
            fv.klasor_sayilarini_gorunumde_guncelle(pencere, ["Gelen Kutusu"])
            self.assertEqual(katiliste.GetItemText(0, 1), "5 ileti")
        finally:
            for ad, eski in eskiler.items():
                if eski is None:
                    sys.modules.pop(ad, None)
                else:
                    sys.modules[ad] = eski

    def test_uc_durum_tamamen_bos_ve_kirik_mime_eposta_govde_esitlemesi(self):
        """Gövdesi hiç karakter içermeyen veya sadece boşluk/sekme olan HTML iletiler önbelleğe alınmalıdır."""
        import importlib.util

        class MailHatasi(Exception):
            pass

        class OnbellekSiniriHatasi(MailHatasi):
            pass

        kaydedilenler = []

        def sahte_kaydet(eposta, imap_klasoru, uid, metin, ek_sayisi, tarih="", html_metin=""):
            kaydedilenler.append({
                "uid": uid,
                "metin": metin,
                "html_metin": html_metin,
            })
            return True

        sahte_imap = Mock()
        def sahte_uid(komut, uid, arg):
            if "BODYSTRUCTURE" in arg:
                return ("OK", [b'1 (BODYSTRUCTURE ("TEXT" "HTML" ("CHARSET" "UTF-8") NIL NIL "7BIT" 100 5 NIL NIL NIL NIL))'])
            elif "HEADER" in arg or ".MIME" in arg:
                return ("OK", [(b'1 (BODY.PEEK[HEADER] {30}', b'Content-Type: text/html\r\n\r\n')])
            else:
                # Sadece boşluklardan oluşan HTML
                return ("OK", [(b'1 (BODY.PEEK[TEXT] {20}', b'<html>   \n\t  </html>')])

        sahte_imap.uid.side_effect = sahte_uid

        paket = _modul("mail")
        paket.__path__ = [str(MAIL_KOKU)]
        sahteler = {
            "logHandler": _modul("logHandler", log=Mock()),
            "mail": paket,
            "mail.attachments": _modul(
                "mail.attachments",
                AZAMI_EPOSTA_ISLEME_BOYUTU=30 * 1024 * 1024,
                mesaj_metni_ve_ekleri_cikar=lambda msg, ayrintili=True, html_dahil=True: ("", [], [], "<html>   \n\t  </html>"),
            ),
            "mail.cache_limits": _modul(
                "mail.cache_limits",
                OnbellekSiniriHatasi=OnbellekSiniriHatasi,
                onbellek_kotasi_denetle=Mock(),
            ),
            "mail.errors": _modul("mail.errors", MailHatasi=MailHatasi),
            "mail.mail_store": _modul(
                "mail.mail_store",
                govdesi_eksik_uidleri_al=Mock(),
                mesaj_govdesini_kaydet=sahte_kaydet,
            ),
            "mail.message_parser": _modul(
                "mail.message_parser",
                ham_mesaj_verisi_al=lambda v: v[0][1] if isinstance(v, list) and v and isinstance(v[0], tuple) else b"",
            ),
            "mail.text_utils": _modul(
                "mail.text_utils",
                html_temizle=lambda h: "   \n\t  ",
                duz_metni_ekran_okuyucu_icin_temizle=lambda s: s.strip(),
            ),
        }

        eskiler = {ad: sys.modules.get(ad) for ad in sahteler}
        sys.modules.update(sahteler)
        try:
            sys.modules.pop("mail.body_sync", None)
            spec = importlib.util.spec_from_file_location("mail.body_sync", MAIL_KOKU / "body_sync.py")
            modul = importlib.util.module_from_spec(spec)
            sys.modules["mail.body_sync"] = modul
            spec.loader.exec_module(modul)

            # Bu çağrı hata fırlatmadan tamamlanmalı ve veri tabanına kaydedildiğini bildirmelidir
            sonuc = modul.yeni_ileti_govdesini_ek_indirmeden_kaydet(sahte_imap, "test@ornek.com", 7777, "INBOX")
            self.assertTrue(sonuc)
            self.assertEqual(len(kaydedilenler), 1)
            self.assertEqual(kaydedilenler[0]["uid"], 7777)
            # Metin bulunamadığı kullanıcıya bildirilmiştir
            self.assertIn("Görsel veya biçimlendirilmiş içerik", kaydedilenler[0]["metin"])
        finally:
            for ad, eski in eskiler.items():
                if eski is None:
                    sys.modules.pop(ad, None)
                else:
                    sys.modules[ad] = eski


if __name__ == "__main__":
    unittest.main()
