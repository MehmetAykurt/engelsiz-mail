# -*- coding: utf-8 -*-
"""Aşama 2, Madde 2.1: E-postalardan HTML gövde ayrıştırma ve MIME testleri."""

import email.message
from email.message import EmailMessage
import unittest
from unittest.mock import Mock, patch

from support import load_mail_module, module, nvda_module_stubs

LOGGER = module(
    "mail.logger",
    hata_kaydet=lambda *a, **k: None,
    uyari_kaydet=lambda *a, **k: None,
)


class TestHtmlGövdeAyrıştırma(unittest.TestCase):
    def setUp(self):
        stubs, _, _ = nvda_module_stubs(".")
        stubs["mail.logger"] = LOGGER
        with load_mail_module("attachments", stubs=stubs) as attachments:
            self.attachments = attachments

    def test_hem_duz_metin_hem_html_iceren_turkce_eposta(self):
        """Hem text/plain hem text/html içeren çok parçalı Türkçe e-posta."""
        msg = EmailMessage()
        msg["Subject"] = "Türkçe Test İletisi"
        msg["From"] = "gonderen@example.com"
        msg["To"] = "alici@example.com"

        duz_icerik = "Merhaba Mehmet Bey,\nTürkçe karakterler: ç, ğ, ı, ö, ş, ü, İ, Ğ, Ş, Ç, Ö, Ü."
        html_icerik = "<html><body><p>Merhaba <b>Mehmet Bey</b>,</p><p>Türkçe karakterler: ç, ğ, ı, ö, ş, ü, İ, Ğ, Ş, Ç, Ö, Ü.</p></body></html>"

        msg.set_content(duz_icerik)
        msg.add_alternative(html_icerik, subtype="html")

        # Geriye dönük uyumluluk: html_dahil=False (varsayılan)
        metin, ekler = self.attachments.mesaj_metni_ve_ekleri_cikar(msg)
        self.assertIn("Merhaba Mehmet Bey", metin)
        self.assertIn("ç, ğ, ı, ö, ş, ü", metin)
        self.assertEqual(len(ekler), 0)

        # HTML dahil çağrısı (ayrıntılı=False)
        metin, ekler, html = self.attachments.mesaj_metni_ve_ekleri_cikar(msg, html_dahil=True)
        self.assertIn("Merhaba Mehmet Bey", metin)
        self.assertIn("<b>Mehmet Bey</b>", html)
        self.assertIn("Türkçe karakterler: ç, ğ, ı, ö, ş, ü", html)

        # Yeni kolaylaştırıcı fonksiyon
        metin2, ekler2, html2 = self.attachments.mesaj_metni_html_ve_ekleri_cikar(msg)
        self.assertEqual(metin, metin2)
        self.assertEqual(html, html2)

    def test_yalnizca_html_iceren_iso8859_9_bulten_epostasi(self):
        """Yalnızca HTML içeren ve ISO-8859-9 ile kodlanmış e-posta."""
        ham_baytlar = (
            b"Content-Type: text/html; charset=iso-8859-9\r\n"
            b"Content-Transfer-Encoding: 8bit\r\n"
            b"Subject: =?iso-8859-9?Q?B=FClten?=\r\n\r\n"
            b"<html><body><h1>Duyuru</h1><p>\xdd\xfe Bankas\xfd Bildirimi: Say\xfdn M\xfc\xfeterimiz</p></body></html>"
        )
        msg = email.message_from_bytes(ham_baytlar)

        metin, ekler, html = self.attachments.mesaj_metni_html_ve_ekleri_cikar(msg)

        # HTML tam olarak alınmalı
        self.assertIn("<h1>Duyuru</h1>", html)
        self.assertIn("İş Bankası Bildirimi: Sayın Müşterimiz", html)

        # Düz metin ekran okuyucu için HTML etiketlerinden temizlenmiş olmalı
        self.assertNotIn("<h1>", metin)
        self.assertNotIn("<html>", metin)
        self.assertIn("Duyuru", metin)
        self.assertIn("İş Bankası Bildirimi: Sayın Müşterimiz", metin)

    def test_yalnizca_duz_metin_iceren_epostada_html_bostur(self):
        """Sadece düz metin içeren e-postada HTML alanının boş dönmesi."""
        msg = EmailMessage()
        msg.set_content("Sadece düz metin içeriği olan bir ileti.")

        metin, ekler, html = self.attachments.mesaj_metni_html_ve_ekleri_cikar(msg)
        self.assertEqual(metin, "Sadece düz metin içeriği olan bir ileti.")
        self.assertEqual(html, "")

    def test_duz_metin_icinde_html_etiketleri_olan_hatali_eposta(self):
        """Düz metin parçasına yanlışlıkla HTML yazılmış iletinin kurtarılması."""
        msg = EmailMessage()
        msg.set_content("<p>Bu bir <strong>yanlış yapılandırılmış</strong> e-postadır.</p>")

        metin, ekler, html = self.attachments.mesaj_metni_html_ve_ekleri_cikar(msg)
        # HTML olarak yakalanmalı
        self.assertIn("<strong>yanlış yapılandırılmış</strong>", html)
        # Düz metinde etiketler temizlenmiş olmalı
        self.assertNotIn("<p>", metin)
        self.assertNotIn("<strong>", metin)
        self.assertIn("yanlış yapılandırılmış", metin)

    def test_ekli_ve_html_iceren_eposta_ayristirma(self):
        """Hem ek dosyası hem HTML gövdesi olan e-posta."""
        msg = EmailMessage()
        msg.set_content("Düz metin")
        msg.add_alternative("<p>HTML Metin</p>", subtype="html")
        msg.add_attachment(b"PDF ICERIGI", maintype="application", subtype="pdf", filename="rapor.pdf")

        metin, ekler, atlanan, html = self.attachments.mesaj_metni_ve_ekleri_cikar(msg, ayrintili=True, html_dahil=True)
        self.assertEqual(metin, "Düz metin")
        self.assertEqual(html, "<p>HTML Metin</p>")
        self.assertEqual(len(ekler), 1)
        self.assertEqual(ekler[0][0], "rapor.pdf")
        self.assertEqual(ekler[0][1], b"PDF ICERIGI")
        self.assertEqual(atlanan, 0)


class TestBodySyncHtmlAktarimi(unittest.TestCase):
    def test_body_sync_kayit_cagrisinda_html_metin_iletilir(self):
        """body_sync modülünün HTML gövdeyi mesaj_govdesini_kaydet fonksiyonuna iletmesi."""
        stubs, _, _ = nvda_module_stubs(".")
        stubs["mail.logger"] = LOGGER
        with load_mail_module("body_sync", stubs=stubs) as body_sync:
            sahte_imap = Mock()
            # FETCH yanıtları: 1. BODYSTRUCTURE, 2. HEADER, 3. TEXT
            sahte_imap.uid.side_effect = [
                ("OK", [b'1 (BODYSTRUCTURE ("TEXT" "HTML" ("CHARSET" "utf-8") NIL NIL "7BIT" 50 2))']),
                ("OK", [(b"1 (BODY.PEEK[HEADER] {30}", b"Subject: Test\r\n\r\n")]),
                ("OK", [(b"1 (BODY.PEEK[TEXT] {50}", b"<h1>Baslik</h1><p>Icerik</p>")]),
            ]

            kaydedilen_argumanlar = {}

            def sahte_govde_kaydet(eposta, klasor, uid, duz, boyut, tarih=None, html_metin=None):
                kaydedilen_argumanlar["eposta"] = eposta
                kaydedilen_argumanlar["klasor"] = klasor
                kaydedilen_argumanlar["uid"] = uid
                kaydedilen_argumanlar["duz"] = duz
                kaydedilen_argumanlar["html"] = html_metin
                return True

            with patch.object(body_sync, "mesaj_govdesini_kaydet", side_effect=sahte_govde_kaydet):
                with patch.object(body_sync, "onbellek_kotasi_denetle"):
                    body_sync.yeni_ileti_govdesini_ek_indirmeden_kaydet(
                        sahte_imap, "test@example.com", 101, "INBOX"
                    )

            self.assertEqual(kaydedilen_argumanlar.get("eposta"), "test@example.com")
            self.assertEqual(kaydedilen_argumanlar.get("uid"), 101)
            self.assertIn("Baslik", kaydedilen_argumanlar.get("duz", ""))
            self.assertIn("<h1>Baslik</h1>", kaydedilen_argumanlar.get("html", ""))


if __name__ == "__main__":
    unittest.main()
