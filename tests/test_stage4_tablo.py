# -*- coding: utf-8 -*-
"""Aşama 4: Tablo ekleme, panodan tablo yapıştırma ve HTML dönüşüm testleri."""

import ast
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock, patch

TESTS_DIR = pathlib.Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import load_mail_module, module, nvda_module_stubs


class TestTabloOzellikleri(unittest.TestCase):
    def setUp(self):
        stubs, _, _ = nvda_module_stubs(".")
        stubs["mail.logger"] = module(
            "mail.logger",
            hata_kaydet=lambda *a, **k: None,
            uyari_kaydet=lambda *a, **k: None,
        )
        if hasattr(stubs.get("wx"), "__dict__"):
            stubs["wx"].Dialog = type("Dialog", (), {"__init__": lambda *a, **k: None})
            stubs["wx"].SpinCtrl = type("SpinCtrl", (), {"__init__": lambda *a, **k: None})
            stubs["wx"].CheckBox = type("CheckBox", (), {"__init__": lambda *a, **k: None})
        with load_mail_module("html_composer", stubs=stubs) as composer:
            self.composer = composer
        with load_mail_module("clipboard_helpers", stubs=stubs) as clipboard_helpers:
            self.clipboard_helpers = clipboard_helpers
        with load_mail_module("ui.table_dialog", stubs=stubs) as table_dialog:
            self.table_dialog = table_dialog

    def test_tablo_sablonu_olustur_baslikli(self):
        sablon = self.table_dialog.tablo_sablonu_olustur(satir_sayisi=3, sutun_sayisi=2, baslik_var=True)
        self.assertIn("[Tablo Başlangıcı]", sablon)
        self.assertIn("[Tablo Bitişi]", sablon)
        self.assertIn("| Başlık 1 | Başlık 2 |", sablon)
        self.assertIn("| Hücre 1 | Hücre 2 |", sablon)

    def test_tablo_sablonu_olustur_basliksiz(self):
        sablon = self.table_dialog.tablo_sablonu_olustur(satir_sayisi=2, sutun_sayisi=2, baslik_var=False)
        self.assertNotIn("Başlık", sablon)
        self.assertIn("| Hücre 1 | Hücre 2 |", sablon)

    def test_basliksiz_sablon_baslangic_isaretinde_basliksiz_der(self):
        sablon = self.table_dialog.tablo_sablonu_olustur(satir_sayisi=2, sutun_sayisi=2, baslik_var=False)
        self.assertTrue(sablon.splitlines()[0].startswith("[Tablo Başlangıcı"))
        self.assertIn("başlıksız", sablon.splitlines()[0])

    def test_basliksiz_tablo_htmlde_th_uretmez(self):
        sablon = self.table_dialog.tablo_sablonu_olustur(satir_sayisi=2, sutun_sayisi=2, baslik_var=False)
        html = self.composer.tablo_bloklarini_htmle_donustur(sablon)
        self.assertIn("<table", html)
        self.assertNotIn("<th ", html)
        self.assertNotIn("<thead", html)
        self.assertEqual(4, html.count("<td"))
        self.assertNotIn("Tablo Başlangıcı", html)

    def test_baslikli_tablo_htmlde_ilk_satir_basliktir(self):
        sablon = self.table_dialog.tablo_sablonu_olustur(satir_sayisi=3, sutun_sayisi=2, baslik_var=True)
        html = self.composer.tablo_bloklarini_htmle_donustur(sablon)
        self.assertEqual(2, html.count("<th "))
        self.assertIn("<thead", html)

    def test_tsv_metnini_tabloya_donustur_excel_verisi(self):
        excel_kopyasi = "Ad\tSoyad\tNot\nMehmet\tAykurt\t100\nAhmet\tYılmaz\t95"
        tablo = self.clipboard_helpers.tsv_metnini_tabloya_donustur(excel_kopyasi)
        self.assertIn("[Tablo Başlangıcı]", tablo)
        self.assertIn("| Ad | Soyad | Not |", tablo)
        self.assertIn("| Mehmet | Aykurt | 100 |", tablo)
        self.assertIn("[Tablo Bitişi]", tablo)

    def test_tablo_bloklarini_htmle_donustur(self):
        metin = (
            "Sayın İlgili,\n\n"
            "[Tablo Başlangıcı]\n"
            "| Ders | Not |\n"
            "| Türkçe | 100 |\n"
            "| Müzik | 100 |\n"
            "[Tablo Bitişi]\n\n"
            "Bilgilerinize arz ederim."
        )
        html = self.composer.tablo_bloklarini_htmle_donustur(metin)
        self.assertIn("<table", html)
        self.assertIn("<th", html)
        self.assertIn("Ders</th>", html)
        self.assertIn("<td", html)
        self.assertIn("Türkçe</td>", html)
        self.assertNotIn("[Tablo Başlangıcı]", html)

    def test_zengin_metinden_htmle_tabloyu_dogru_yerlestirir(self):
        txt_icerik = Mock()
        txt_icerik.GetValue.return_value = (
            "Ders Çizelgesi:\n\n"
            "[Tablo Başlangıcı]\n"
            "| Gün | Ders |\n"
            "| Pazartesi | Bağlama |\n"
            "[Tablo Bitişi]\n\n"
            "İyi dersler."
        )
        txt_icerik.GetStyle = Mock(return_value=False)

        html = self.composer.zengin_metinden_htmle_donustur(
            txt_icerik,
            imza="",
            baglantilar={},
            ekli_resimler={},
        )
        self.assertIn("<table", html)
        self.assertIn("Pazartesi", html)
        self.assertIn("Bağlama", html)


if __name__ == "__main__":
    unittest.main()
