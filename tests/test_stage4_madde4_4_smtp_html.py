# -*- coding: utf-8 -*-
"""Aşama 4, Madde 4.4: SMTP çok parçalı alternatif (HTML ve düz metin) gönderim testleri."""

import pathlib
import sys
import unittest
from email.message import EmailMessage
from unittest.mock import Mock, patch

TESTS_DIR = pathlib.Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import load_mail_module, module, nvda_module_stubs

LOGGER = module(
    "mail.logger",
    hata_kaydet=lambda *a, **k: None,
    uyari_kaydet=lambda *a, **k: None,
)


class TestSmtpHtmlSending(unittest.TestCase):
    def setUp(self):
        stubs, _, _ = nvda_module_stubs(".")
        stubs["mail.logger"] = LOGGER
        with load_mail_module("smtp_client", stubs=stubs) as smtp_client:
            self.smtp_client = smtp_client

    def test_eposta_mesaji_olustur_yalnizca_duz_metin(self):
        mesaj = self.smtp_client.eposta_mesaji_olustur(
            gonderen="gonderen@test.com",
            kime_basligi="alici@test.com",
            konu="Düz Metin Testi",
            icerik="Merhaba dünya",
            ek_kayitlari=[],
            html_icerik=None,
        )
        self.assertFalse(mesaj.is_multipart())
        self.assertEqual(mesaj.get_content_type(), "text/plain")
        self.assertEqual(mesaj.get_content().strip(), "Merhaba dünya")

    def test_eposta_mesaji_olustur_cok_parcali_html_ve_duz_metin(self):
        html = "<!DOCTYPE html><html><body><p><b>Merhaba</b> dünya</p></body></html>"
        duz = "Merhaba dünya"
        mesaj = self.smtp_client.eposta_mesaji_olustur(
            gonderen="gonderen@test.com",
            kime_basligi="alici@test.com",
            konu="HTML Çok Parçalı Test",
            icerik=duz,
            ek_kayitlari=[],
            html_icerik=html,
        )
        self.assertTrue(mesaj.is_multipart())
        self.assertEqual(mesaj.get_content_type(), "multipart/alternative")

        govdeler = list(mesaj.iter_parts())
        self.assertEqual(len(govdeler), 2)
        self.assertEqual(govdeler[0].get_content_type(), "text/plain")
        self.assertEqual(govdeler[0].get_content().strip(), "Merhaba dünya")
        self.assertEqual(govdeler[1].get_content_type(), "text/html")
        self.assertIn("<b>Merhaba</b>", govdeler[1].get_content())

    def test_eposta_mesaji_olustur_ekli_ve_htmlli(self):
        html = "<!DOCTYPE html><html><body><p>Rapor</p></body></html>"
        duz = "Rapor"
        ekler = [{"tur": "hazir", "ad": "rapor.txt", "veri": b"Rapor verisi"}]
        mesaj = self.smtp_client.eposta_mesaji_olustur(
            gonderen="gonderen@test.com",
            kime_basligi="alici@test.com",
            konu="Ekli HTML",
            icerik=duz,
            ek_kayitlari=ekler,
            html_icerik=html,
        )
        self.assertTrue(mesaj.is_multipart())
        self.assertEqual(mesaj.get_content_type(), "multipart/mixed")

        parcalar = list(mesaj.iter_parts())
        self.assertEqual(len(parcalar), 2)
        self.assertEqual(parcalar[0].get_content_type(), "multipart/alternative")
        self.assertEqual(parcalar[1].get_filename(), "rapor.txt")


if __name__ == "__main__":
    unittest.main()
