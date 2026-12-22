# -*- coding: utf-8 -*-
"""Aşama 5 - 2. Adım: Başlık seviyeleri (H1 - H6 ve Normal Metin) birim testleri."""

import pathlib
import sys
import unittest

TESTS_DIR = pathlib.Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import load_mail_module, module, nvda_module_stubs


class TestBaslikSeviyeleriHtml(unittest.TestCase):
    """HTML motorunun başlık etiketlerini (h1-h6) doğru üretip üretmediğini test eder."""

    def setUp(self):
        stubs, _, _ = nvda_module_stubs(".")
        stubs["mail.logger"] = module(
            "mail.logger",
            hata_kaydet=lambda *a, **k: None,
            uyari_kaydet=lambda *a, **k: None,
        )
        with load_mail_module("html_composer", stubs=stubs) as composer:
            self.composer = composer

    def test_baslik_1_html_uretimi(self):
        metin = "Hakkında"
        basliklar = {(0, len(metin)): 1}
        html_cikti = self.composer.zengin_metinden_htmle_donustur(metin, basliklar=basliklar)

        self.assertIn("<h1>Hakkında</h1>", html_cikti)

    def test_baslik_2_ve_baslik_3_html_uretimi(self):
        p1 = "Ana Bölüm"
        p2 = "Alt Detay"
        tam_metin = f"{p1}\n\n{p2}"

        idx_p1 = 0
        idx_p2 = len(p1) + 2

        basliklar = {
            (idx_p1, idx_p1 + len(p1)): 2,
            (idx_p2, idx_p2 + len(p2)): 3,
        }
        html_cikti = self.composer.zengin_metinden_htmle_donustur(tam_metin, basliklar=basliklar)

        self.assertIn("<h2>Ana Bölüm</h2>", html_cikti)
        self.assertIn("<h3>Alt Detay</h3>", html_cikti)

    def test_ortalanmis_baslik_hem_h1_hem_align_center_icerir(self):
        metin = "Şiirler"
        basliklar = {(0, len(metin)): 1}
        hizalamalar = {(0, len(metin)): "center"}

        html_cikti = self.composer.zengin_metinden_htmle_donustur(
            metin,
            hizalamalar=hizalamalar,
            basliklar=basliklar,
        )

        self.assertIn("<h1", html_cikti)
        self.assertIn('text-align: center;', html_cikti)
        self.assertIn("Şiirler</h1>", html_cikti)

    def test_baslik_ve_altinda_normal_paragraf(self):
        p1 = "Duyuru Başlığı"
        p2 = "Bu normal bir duyuru metnidir."
        tam_metin = f"{p1}\n\n{p2}"

        basliklar = {(0, len(p1)): 1}
        html_cikti = self.composer.zengin_metinden_htmle_donustur(tam_metin, basliklar=basliklar)

        self.assertIn("<h1>Duyuru Başlığı</h1>", html_cikti)
        self.assertIn("<p>Bu normal bir duyuru metnidir.</p>", html_cikti)

    def test_duz_metne_donusturuldugunde_h_etiketi_kalmaz(self):
        metin = "Başlık Metni"
        duz = self.composer.zengin_metinden_duz_metne_donustur(metin)
        self.assertEqual(duz, "Başlık Metni")
        self.assertNotIn("<h1>", duz)
        self.assertNotIn("</h1>", duz)


if __name__ == "__main__":
    unittest.main()
