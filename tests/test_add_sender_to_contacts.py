# -*- coding: utf-8 -*-
"""Bağlam menüsünden göndereni Kişilere ekleme testleri."""

from __future__ import annotations

import unittest

from support import load_mail_module, module


class AddSenderToContactsTests(unittest.TestCase):
    def _load_contacts(self):
        stubs = {
            "globalVars": module("globalVars", appArgs=module("appArgs", configPath="/tmp")),
            "logHandler": module(
                "logHandler",
                log=module("log", error=lambda *a, **k: None, warning=lambda *a, **k: None, info=lambda *a, **k: None),
            ),
        }
        return load_mail_module("contacts", stubs=stubs)

    def test_gonderenden_kisi_ayristir_splits_name_and_email(self):
        with self._load_contacts() as contacts:
            self.assertEqual(
                {"ad": "Savaş", "soyad": "Avcı", "eposta": "yamahasavas@gmail.com"},
                contacts.gonderenden_kisi_ayristir("Savaş Avcı <yamahasavas@gmail.com>"),
            )
            self.assertEqual(
                {"ad": "Mehmet Ali", "soyad": "Yılmaz", "eposta": "ali@example.com"},
                contacts.gonderenden_kisi_ayristir('"Mehmet Ali Yılmaz" <ali@example.com>'),
            )
            self.assertEqual(
                {"ad": "Destek", "soyad": "", "eposta": "destek@example.com"},
                contacts.gonderenden_kisi_ayristir("Destek <destek@example.com>"),
            )
            self.assertEqual(
                {"ad": "", "soyad": "", "eposta": "sade@example.com"},
                contacts.gonderenden_kisi_ayristir("sade@example.com"),
            )
            self.assertIsNone(contacts.gonderenden_kisi_ayristir("Bilinmiyor"))
            self.assertIsNone(contacts.gonderenden_kisi_ayristir(""))

    def test_kisi_kayitli_mi_case_insensitive(self):
        with self._load_contacts() as contacts:
            mevcut = [{"ad": "Savaş", "soyad": "Avcı", "eposta": "YamahaSavas@Gmail.com"}]
            self.assertTrue(contacts.kisi_kayitli_mi("yamahasavas@gmail.com", kisiler=mevcut))
            self.assertFalse(contacts.kisi_kayitli_mi("baska@gmail.com", kisiler=mevcut))
            self.assertFalse(contacts.kisi_kayitli_mi("", kisiler=mevcut))


if __name__ == "__main__":
    unittest.main()
