# -*- coding: utf-8 -*-
"""Eklenti kısayolları HTML belgeleri, Yardım menüsü entegrasyonu ve sürüm tutarlılığı testleri."""

from __future__ import annotations

import ast
import os
import unittest

PROJE_KOKU = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ADDON_KOKU = os.path.join(PROJE_KOKU, "addon")


class TestKisayollarBelgeleriVeEntegrasyon(unittest.TestCase):
    def test_uc_dilde_kisayollar_html_mevcut_ve_eksiksiz(self):
        beklenen_kisayollar = [
            "NVDA + Shift + M",
            "F1",
            "F9",
            "F7",
            "Alt + C",
            "Alt + Shift + C",
            "Alt + Shift + D",
            "Ctrl + Enter",
            "Shift + F10",
        ]
        for dil in ("tr", "en", "uk"):
            yol = os.path.join(ADDON_KOKU, "doc", dil, "kisayollar.html")
            self.assertTrue(os.path.isfile(yol), f"Eksik dosya: {yol}")
            with open(yol, "r", encoding="utf-8") as f:
                icerik = f.read()
            self.assertIn("2026.12.22", icerik, f"Sürüm numarası eksik: {dil}")
            self.assertIn("readme.html", icerik, f"Kılavuz bağlantısı eksik: {dil}")
            self.assertIn("<table", icerik, f"Tablo yapısı eksik: {dil}")
            for kisayol in beklenen_kisayollar:
                self.assertIn(kisayol, icerik, f"{dil} belgesinde kısayol eksik: {kisayol}")

    def test_main_window_kisayollar_menusu_ve_fonksiyonu(self):
        yol = os.path.join(ADDON_KOKU, "globalPlugins", "mail", "ui", "main_window.py")
        with open(yol, "r", encoding="utf-8") as f:
            kaynak = f.read()
        ast.parse(kaynak)
        self.assertIn("def kisayollar_belgesini_ac(", kaynak)
        self.assertIn("kisayollar.html", kaynak)
        self.assertIn("id_eklenti_kisayollari", kaynak)
        self.assertIn("def eklenti_kisayollari_ac(", kaynak)

    def test_surum_tutarliligi_2026_12_21(self):
        version_py = os.path.join(ADDON_KOKU, "globalPlugins", "mail", "version.py")
        manifest_ini = os.path.join(ADDON_KOKU, "manifest.ini")
        with open(version_py, "r", encoding="utf-8") as f:
            self.assertIn('EKLENTI_SURUMU = "2026.12.22"', f.read())
        with open(manifest_ini, "r", encoding="utf-8") as f:
            self.assertIn('version = "2026.12.22"', f.read())


if __name__ == "__main__":
    unittest.main()
