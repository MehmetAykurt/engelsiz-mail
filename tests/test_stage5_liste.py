# -*- coding: utf-8 -*-
"""Aşama 5 - 3. Adım: Liste işlemleri (Madde İşaretli ve Numaralı Liste) birim testleri."""

import pathlib
import sys
import unittest

TESTS_DIR = pathlib.Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import load_mail_module, module, nvda_module_stubs


class TestListeHtml(unittest.TestCase):
    """HTML motorunun madde işaretli ve numaralı listeleri doğru üretip üretmediğini test eder."""

    def setUp(self):
        stubs, _, _ = nvda_module_stubs(".")
        stubs["mail.logger"] = module(
            "mail.logger",
            hata_kaydet=lambda *a, **k: None,
            uyari_kaydet=lambda *a, **k: None,
        )
        with load_mail_module("html_composer", stubs=stubs) as composer:
            self.composer = composer

    def test_madde_isaretli_liste_html_uretimi(self):
        metin = "• Elma\n• Armut\n• Kiraz"
        html_cikti = self.composer.zengin_metinden_htmle_donustur(metin)

        self.assertIn("<ul>", html_cikti)
        self.assertIn("<li>Elma</li>", html_cikti)
        self.assertIn("<li>Armut</li>", html_cikti)
        self.assertIn("<li>Kiraz</li>", html_cikti)
        self.assertIn("</ul>", html_cikti)

    def test_numarali_liste_html_uretimi(self):
        metin = "1. Giriş\n2. Gelişme\n3. Sonuç"
        html_cikti = self.composer.zengin_metinden_htmle_donustur(metin)

        self.assertIn("<ol>", html_cikti)
        self.assertIn("<li>Giriş</li>", html_cikti)
        self.assertIn("<li>Gelişme</li>", html_cikti)
        self.assertIn("<li>Sonuç</li>", html_cikti)
        self.assertIn("</ol>", html_cikti)

    def test_paragraf_ve_liste_birlesimi(self):
        metin = "Gereksinimler şunlardır:\n\n• İnternet bağlantısı\n• Google hesabı\n\nBaşarılar dileriz."
        html_cikti = self.composer.zengin_metinden_htmle_donustur(metin)

        self.assertIn("<p>Gereksinimler şunlardır:</p>", html_cikti)
        self.assertIn("<ul>", html_cikti)
        self.assertIn("<li>İnternet bağlantısı</li>", html_cikti)
        self.assertIn("<li>Google hesabı</li>", html_cikti)
        self.assertIn("</ul>", html_cikti)
        self.assertIn("<p>Başarılar dileriz.</p>", html_cikti)

    def test_duz_metne_donusturuldugunde_madde_imleri_korunur(self):
        metin = "• Madde 1\n• Madde 2"
        duz = self.composer.zengin_metinden_duz_metne_donustur(metin)
        self.assertIn("• Madde 1", duz)
        self.assertIn("• Madde 2", duz)
        self.assertNotIn("<ul>", duz)


if __name__ == "__main__":
    unittest.main()
