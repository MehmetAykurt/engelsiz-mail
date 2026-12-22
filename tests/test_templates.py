# -*- coding: utf-8 -*-
"""Yerel e-posta şablonları depolama, güncelleme ve silme testleri."""

from __future__ import annotations

import tempfile
import unittest

from support import load_mail_module, module


class TemplatesTests(unittest.TestCase):
    def _load_templates(self, config_dir):
        stubs = {
            "globalVars": module(
                "globalVars", appArgs=module("appArgs", configPath=config_dir)
            ),
            "logHandler": module(
                "logHandler",
                log=module(
                    "log",
                    error=lambda *a, **k: None,
                    warning=lambda *a, **k: None,
                    info=lambda *a, **k: None,
                ),
            ),
        }
        return load_mail_module("templates", stubs=stubs)

    def test_add_load_update_and_delete_templates(self):
        with tempfile.TemporaryDirectory() as gecici:
            with self._load_templates(gecici) as tpl:
                self.assertEqual([], tpl.sablonlari_yukle())

                # Alıcısız (kime boş) şablon kaydedilebilir
                self.assertTrue(
                    tpl.sablon_ekle_veya_guncelle(
                        {
                            "ad": "Haftalık Rapor",
                            "kime": "",
                            "konu": "Haftalık Durum",
                            "icerik": "Merhaba,\nBu haftanın özeti aşağıdadır.",
                        }
                    )
                )
                # Alıcılı şablon da kaydedilebilir
                self.assertTrue(
                    tpl.sablon_ekle_veya_guncelle(
                        {
                            "ad": "Destek Yanıtı",
                            "kime": "destek@example.com",
                            "bilgi": "yonetim@example.com",
                            "konu": "Bilgi",
                            "icerik": "Talebiniz alındı.",
                        }
                    )
                )

                yuklenen = tpl.sablonlari_yukle()
                self.assertEqual(2, len(yuklenen))
                self.assertEqual("Destek Yanıtı", yuklenen[0]["ad"])
                self.assertEqual("destek@example.com", yuklenen[0]["kime"])
                self.assertEqual("Haftalık Rapor", yuklenen[1]["ad"])
                self.assertEqual("", yuklenen[1]["kime"])

                # Güncelleme / yeniden adlandırma
                self.assertTrue(
                    tpl.sablon_ekle_veya_guncelle(
                        {
                            "ad": "Aylık Rapor",
                            "kime": "",
                            "konu": "Aylık Durum",
                            "icerik": "Güncellenmiş metin.",
                        },
                        eski_ad="Haftalık Rapor",
                    )
                )
                yuklenen2 = tpl.sablonlari_yukle()
                self.assertEqual(["Aylık Rapor", "Destek Yanıtı"], [s["ad"] for s in yuklenen2])

                # Silme
                self.assertTrue(tpl.sablon_sil("aylık rapor"))
                self.assertEqual(["Destek Yanıtı"], [s["ad"] for s in tpl.sablonlari_yukle()])
                self.assertFalse(tpl.sablon_sil("olmayan"))

    def test_validation_and_display_name(self):
        with tempfile.TemporaryDirectory() as gecici:
            with self._load_templates(gecici) as tpl:
                with self.assertRaises(tpl.MailHatasi):
                    tpl.sablon_ekle_veya_guncelle({"ad": "", "konu": "Test", "icerik": "Metin"})
                with self.assertRaises(tpl.MailHatasi):
                    tpl.sablon_ekle_veya_guncelle({"ad": "Boş", "konu": "", "icerik": "   "})

                self.assertEqual(
                    "Rapor - Haftalık",
                    tpl.sablon_gorunen_ad({"ad": "Rapor", "konu": "Haftalık"}),
                )
                self.assertEqual(
                    "Rapor",
                    tpl.sablon_gorunen_ad({"ad": "Rapor", "konu": "rapor"}),
                )


if __name__ == "__main__":
    unittest.main()
