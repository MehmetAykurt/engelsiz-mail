# -*- coding: utf-8 -*-
"""Aşama 4, Madde 4.1: HTML biçimlendirme ve dönüştürme motoru birim testleri."""

import importlib.util
import pathlib
import unittest

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML_COMPOSER_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "html_composer.py"

spec = importlib.util.spec_from_file_location("html_composer", HTML_COMPOSER_PY)
composer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(composer)


class TestHtmlComposer(unittest.TestCase):
    def test_url_guvenli_yap_protokol_ve_temizlik(self):
        self.assertEqual(composer.url_guvenli_yap("mehmetaykurt.com.tr"), "https://mehmetaykurt.com.tr")
        self.assertEqual(composer.url_guvenli_yap("http://ornek.com"), "http://ornek.com")
        self.assertEqual(composer.url_guvenli_yap("https://ornek.com/sayfa"), "https://ornek.com/sayfa")
        self.assertEqual(composer.url_guvenli_yap("mailto:test@example.com"), "mailto:test@example.com")
        self.assertEqual(composer.url_guvenli_yap(""), "")
        self.assertEqual(composer.url_guvenli_yap(None), "")

    def test_metni_etiketle_kalin_italik_ve_alticizili(self):
        # Kalın yapma
        self.assertEqual(composer.metni_etiketle("Merhaba", "b"), "<b>Merhaba</b>")
        # Kalın metni tekrar seçip kısayola basınca kaldırma (toggle unwrap)
        self.assertEqual(composer.metni_etiketle("<b>Merhaba</b>", "b"), "Merhaba")
        # İtalik yapma
        self.assertEqual(composer.metni_etiketle("Önemli", "i"), "<i>Önemli</i>")
        self.assertEqual(composer.metni_etiketle("<i>Önemli</i>", "i"), "Önemli")
        # Altı çizili yapma
        self.assertEqual(composer.metni_etiketle("Dikkat", "u"), "<u>Dikkat</u>")
        self.assertEqual(composer.metni_etiketle("<u>Dikkat</u>", "u"), "Dikkat")
        # Boş metin seçimi
        self.assertEqual(composer.metni_etiketle("", "b"), "<b></b>")

    def test_baglanti_olustur(self):
        # Normal bağlantı
        sonuc = composer.baglanti_olustur("Web Sitem", "mehmetaykurt.com.tr")
        self.assertEqual(sonuc, '<a href="https://mehmetaykurt.com.tr">Web Sitem</a>')

        # Görünen metin boşsa URL kullanılır
        sonuc2 = composer.baglanti_olustur("", "https://example.com")
        self.assertEqual(sonuc2, '<a href="https://example.com">https://example.com</a>')

        # URL içinde tırnak işareti varsa kaçırılır
        sonuc3 = composer.baglanti_olustur("Test", 'https://example.com?a="1"')
        self.assertIn('&quot;', sonuc3)

    def test_metin_bicimlendirme_iceriyor_mu(self):
        self.assertFalse(composer.metin_bicimlendirme_iceriyor_mu("Sıradan bir düz metin."))
        self.assertFalse(composer.metin_bicimlendirme_iceriyor_mu("5 < 10 ve 20 > 5 matematiksel ifade"))
        self.assertTrue(composer.metin_bicimlendirme_iceriyor_mu("Burada <b>kalın</b> sözcük var."))
        self.assertTrue(composer.metin_bicimlendirme_iceriyor_mu("Burada <i>italik</i> sözcük var."))
        self.assertTrue(composer.metin_bicimlendirme_iceriyor_mu("Burada <u>altı çizili</u> sözcük var."))
        self.assertTrue(composer.metin_bicimlendirme_iceriyor_mu('Burada <a href="https://ornek.com">bağlantı</a> var.'))

    def test_eposta_metnini_htmle_donustur(self):
        metin = (
            "Merhaba Mehmet Bey,\n\n"
            "Bu <b>önemli</b> ve <i>özel</i> bir duyurudur.\n"
            "Detaylar için <a href=\"https://mehmetaykurt.com.tr\">Web Sitemizi</a> ziyaret edin.\n\n"
            "Saygılarımla."
        )
        imza = "Mehmet Aykurt\nŞair / Yazar"
        html_cikti = composer.eposta_metnini_htmle_donustur(metin, imza)

        self.assertIn("<!DOCTYPE html>", html_cikti)
        self.assertIn('<html lang="tr">', html_cikti)
        self.assertIn('<meta charset="utf-8">', html_cikti)
        self.assertIn("<p>Merhaba Mehmet Bey,</p>", html_cikti)
        self.assertIn("<b>önemli</b>", html_cikti)
        self.assertIn("<i>özel</i>", html_cikti)
        self.assertIn('<a href="https://mehmetaykurt.com.tr">Web Sitemizi</a>', html_cikti)
        self.assertIn('<div class="imza"', html_cikti)
        self.assertIn("Mehmet Aykurt<br>\nŞair / Yazar", html_cikti)

    def test_eposta_metnini_htmle_donustur_serbest_kucuktur_buyuktur_kacirir(self):
        # Matematiksel veya serbest < ve > karakterleri HTML etiketlerini bozmamalıdır
        metin = "Sayımız 5 < 10 ve x > y durumunda <b>kalın</b> olsun."
        html_cikti = composer.eposta_metnini_htmle_donustur(metin)

        self.assertIn("5 &lt; 10", html_cikti)
        self.assertIn("x &gt; y", html_cikti)
        self.assertIn("<b>kalın</b>", html_cikti)

    def test_eposta_metnini_duz_metne_donustur(self):
        metin = (
            "Merhaba Mehmet Bey,\n\n"
            "Bu <b>önemli</b> ve <i>özel</i> bir duyurudur.\n"
            "Detaylar için <a href=\"https://mehmetaykurt.com.tr\">Web Sitemizi</a> ziyaret edin.\n\n"
            "Saygılarımla."
        )
        imza = "Mehmet Aykurt"
        duz_cikti = composer.eposta_metnini_duz_metne_donustur(metin, imza)

        self.assertIn("Merhaba Mehmet Bey,", duz_cikti)
        self.assertIn("Bu önemli ve özel bir duyurudur.", duz_cikti)
        # Bağlantı açık formatta: Metin (URL)
        self.assertIn("Web Sitemizi (https://mehmetaykurt.com.tr)", duz_cikti)
        self.assertNotIn("<b>", duz_cikti)
        self.assertNotIn("<i>", duz_cikti)
        self.assertNotIn("<a ", duz_cikti)
        self.assertIn("-- \nMehmet Aykurt", duz_cikti)

    def test_eposta_metnini_duz_metne_donustur_ayni_url_ve_metin(self):
        # Bağlantı metni ile URL aynıysa iki kez yazılmamalı
        metin = 'Lütfen <a href="https://example.com">https://example.com</a> adresini açın.'
        duz_cikti = composer.eposta_metnini_duz_metne_donustur(metin)
        self.assertEqual(duz_cikti, "Lütfen https://example.com adresini açın.")


if __name__ == "__main__":
    unittest.main()
