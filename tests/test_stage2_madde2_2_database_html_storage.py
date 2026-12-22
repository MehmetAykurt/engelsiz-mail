# -*- coding: utf-8 -*-
"""Aşama 2, Madde 2.2: SQLite veri tabanında HTML gövde saklama ve okuma testleri."""

from __future__ import annotations

import importlib
import unittest

from support import temporary_database


class TestDatabaseHtmlDepolama(unittest.TestCase):
    eposta = "mehmet@example.com"
    klasor = "INBOX"
    uidvalidity = 888

    def _ortam_hazirla(self, store):
        hesap_id, klasor_id, degisti = store.hesap_ve_klasor_hazirla(
            self.eposta, self.klasor, "Gelen Kutusu", self.uidvalidity
        )
        store.baslik_paketini_kaydet(
            hesap_id,
            klasor_id,
            self.uidvalidity,
            [
                {
                    "uid": 101,
                    "gmail_message_id": "gm101",
                    "gmail_thread_id": "th100",
                    "rfc_message_id": "<101@example.com>",
                    "subject": "Türkçe Kültür ve Edebiyat",
                    "sender": "Mehmet Aykurt <m.aykurt38@gmail.com>",
                    "recipients_to": self.eposta,
                    "internal_date": 5000,
                    "date_header": "Fri, 7 Nov 2026 12:00:00 +0300",
                    "preview": "İlk ön izleme",
                    "has_attachments": False,
                    "flags": [],
                },
                {
                    "uid": 102,
                    "gmail_message_id": "gm102",
                    "gmail_thread_id": "th100",
                    "rfc_message_id": "<102@example.com>",
                    "subject": "Yalnızca düz metin olan ileti",
                    "sender": "Dost <dost@example.com>",
                    "recipients_to": self.eposta,
                    "internal_date": 6000,
                    "date_header": "Fri, 7 Nov 2026 13:00:00 +0300",
                    "preview": "İkinci ön izleme",
                    "has_attachments": False,
                    "flags": [],
                },
            ],
        )

    def test_html_ve_duz_metin_birlikte_kaydedilir_ve_okunur(self):
        """Düz metin ve HTML metin SQLite'a kaydedilir, mesaj_govdesini_al ile tam okunur."""
        with temporary_database():
            store = importlib.import_module("mail.mail_store")
            self._ortam_hazirla(store)

            duz = "Merhaba Mehmet Bey,\nBu bir test metnidir: ç, ğ, ı, ö, ş, ü."
            html = "<h1>Başlık</h1><p>Merhaba <b>Mehmet Bey</b>,<br>Bu bir test metnidir: ç, ğ, ı, ö, ş, ü.</p>"

            basari = store.mesaj_govdesini_kaydet(
                self.eposta, self.klasor, 101, duz, len(duz.encode("utf-8")), html_metin=html
            )
            self.assertTrue(basari)

            govde = store.mesaj_govdesini_al(self.eposta, self.klasor, 101)
            self.assertIsNotNone(govde)
            self.assertEqual(govde["plain_text"], duz)
            self.assertEqual(govde["html_text"], html)
            self.assertIn("<b>Mehmet Bey</b>", govde["html_text"])
            self.assertIn("ç, ğ, ı, ö, ş, ü", govde["html_text"])

    def test_geriye_donuk_uyumluluk_html_belirtilmeden_kaydedilir(self):
        """html_metin verilmeden kaydedildiğinde sorunsuz çalışır ve boş metin döner."""
        with temporary_database():
            store = importlib.import_module("mail.mail_store")
            self._ortam_hazirla(store)

            duz = "Eski usul yalnız düz metin."
            basari = store.mesaj_govdesini_kaydet(
                self.eposta, self.klasor, 102, duz, len(duz.encode("utf-8"))
            )
            self.assertTrue(basari)

            govde = store.mesaj_govdesini_al(self.eposta, self.klasor, 102)
            self.assertIsNotNone(govde)
            self.assertEqual(govde["plain_text"], duz)
            self.assertEqual(govde["html_text"], "")

    def test_mevcut_govde_guncellendiginde_html_korunur(self):
        """Bir iletinin gövdesi güncellendiğinde veri bütünlüğü bozulmaz."""
        with temporary_database():
            store = importlib.import_module("mail.mail_store")
            self._ortam_hazirla(store)

            # İlk kayıt
            store.mesaj_govdesini_kaydet(
                self.eposta, self.klasor, 101, "İlk Düz", 10, html_metin="<p>İlk HTML</p>"
            )
            govde1 = store.mesaj_govdesini_al(self.eposta, self.klasor, 101)
            self.assertEqual(govde1["plain_text"], "İlk Düz")
            self.assertEqual(govde1["html_text"], "<p>İlk HTML</p>")

            # İkinci kayıt (yeni HTML ile güncelleme)
            store.mesaj_govdesini_kaydet(
                self.eposta, self.klasor, 101, "Güncel Düz", 15, html_metin="<p>Güncel HTML</p>"
            )
            govde2 = store.mesaj_govdesini_al(self.eposta, self.klasor, 101)
            self.assertEqual(govde2["plain_text"], "Güncel Düz")
            self.assertEqual(govde2["html_text"], "<p>Güncel HTML</p>")

    def test_konusma_mesajlari_listesinde_html_text_bulunur(self):
        """Konuşma (thread) gruplaması sorgusunda da html_text alanı döner."""
        with temporary_database():
            store = importlib.import_module("mail.mail_store")
            self._ortam_hazirla(store)

            store.mesaj_govdesini_kaydet(
                self.eposta, self.klasor, 101, "Thread Düz", 10, html_metin="<em>Thread HTML</em>"
            )

            konusma = store.konusma_mesajlarini_listele(self.eposta, self.klasor, "th100")
            self.assertGreaterEqual(len(konusma), 1)
            ilk_mesaj = next(m for m in konusma if m["uid"] == 101)
            self.assertEqual(ilk_mesaj["plain_text"], "Thread Düz")
            self.assertEqual(ilk_mesaj["html_text"], "<em>Thread HTML</em>")


if __name__ == "__main__":
    unittest.main()
