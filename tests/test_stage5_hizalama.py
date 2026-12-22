# -*- coding: utf-8 -*-
"""Aşama 5 - 1. Adım: Metin hizalama (Sola, Ortala, Sağa Yasla) birim testleri."""

import pathlib
import sys
import unittest
from unittest.mock import Mock

TESTS_DIR = pathlib.Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import load_mail_module, module, nvda_module_stubs


class TestMetinHizalamaHtml(unittest.TestCase):
    """HTML motorunun hizalama stillerini doğru üretip üretmediğini test eder."""

    def setUp(self):
        stubs, _, _ = nvda_module_stubs(".")
        stubs["mail.logger"] = module(
            "mail.logger",
            hata_kaydet=lambda *a, **k: None,
            uyari_kaydet=lambda *a, **k: None,
        )
        with load_mail_module("html_composer", stubs=stubs) as composer:
            self.composer = composer

    def test_ortalanmis_paragraf_html_uretimi(self):
        metin = "Hakkında"
        hizalamalar = {(0, len(metin)): "center"}
        html_cikti = self.composer.zengin_metinden_htmle_donustur(metin, hizalamalar=hizalamalar)

        self.assertIn('style="text-align: center;"', html_cikti)
        self.assertIn("Hakkında", html_cikti)

    def test_saga_yaslanmis_paragraf_html_uretimi(self):
        metin = "Mehmet Aykurt\n09.11.2026"
        hizalamalar = {(0, len(metin)): "right"}
        html_cikti = self.composer.zengin_metinden_htmle_donustur(metin, hizalamalar=hizalamalar)

        self.assertIn('style="text-align: right;"', html_cikti)
        self.assertIn("Mehmet Aykurt", html_cikti)

    def test_farkli_hizalamalara_sahip_paragraflar(self):
        p1 = "Önemli Duyuru"
        p2 = "Yarın saat 10:00'da toplantı yapılacaktır."
        p3 = "Okul Yönetimi"
        tam_metin = f"{p1}\n\n{p2}\n\n{p3}"

        idx_p1 = 0
        idx_p2 = len(p1) + 2
        idx_p3 = idx_p2 + len(p2) + 2

        hizalamalar = {
            (idx_p1, idx_p1 + len(p1)): "center",
            (idx_p2, idx_p2 + len(p2)): "left",
            (idx_p3, idx_p3 + len(p3)): "right",
        }

        html_cikti = self.composer.zengin_metinden_htmle_donustur(tam_metin, hizalamalar=hizalamalar)

        self.assertIn('style="text-align: center;"', html_cikti)
        self.assertIn('style="text-align: right;"', html_cikti)
        self.assertIn("Önemli Duyuru", html_cikti)
        self.assertIn("toplantı yapılacaktır", html_cikti)
        self.assertIn("Okul Yönetimi", html_cikti)

    def test_duz_metne_donusturuldugunde_stil_kodu_gorunmez(self):
        metin = "Ortalanmış Başlık"
        duz = self.composer.zengin_metinden_duz_metne_donustur(metin)
        self.assertEqual(duz, "Ortalanmış Başlık")
        self.assertNotIn("style", duz)
        self.assertNotIn("text-align", duz)


if __name__ == "__main__":
    unittest.main()
