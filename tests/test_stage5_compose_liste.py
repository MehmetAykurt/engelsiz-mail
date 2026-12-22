# -*- coding: utf-8 -*-
"""Aşama 5: compose_window liste_degistir işlevinin birim testleri."""

import pathlib
import sys
import unittest
from unittest.mock import Mock, patch

TESTS_DIR = pathlib.Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import load_mail_module, module, nvda_module_stubs


class TestComposeListeDegistir(unittest.TestCase):
    """YeniPostaPenceresi.liste_degistir metodunun davranışlarını test eder."""

    def setUp(self):
        stubs, _, _ = nvda_module_stubs(".")
        stubs["speech"] = module("speech", speak=Mock())
        if hasattr(stubs.get("wx"), "__dict__"):
            stubs["wx"].Dialog = type("Dialog", (), {"__init__": lambda *a, **k: None})
            stubs["wx"].SpinCtrl = type("SpinCtrl", (), {"__init__": lambda *a, **k: None})
            stubs["wx"].CheckBox = type("CheckBox", (), {"__init__": lambda *a, **k: None})
            stubs["wx"].ListBox = type("ListBox", (), {"__init__": lambda *a, **k: None})
        stubs["mail.logger"] = module(
            "mail.logger",
            hata_kaydet=lambda *a, **k: None,
            uyari_kaydet=lambda *a, **k: None,
        )
        stubs["mail.message_center"] = module(
            "mail.message_center",
            mesaj_soyle_ve_sonra_calistir=lambda msg, callback=None, *a, **k: callback() if callback else None,
        )
        with load_mail_module("ui.compose_window", stubs=stubs) as compose_mod:
            self.compose_mod = compose_mod

    def test_liste_dongusu_bullet_numbered_none(self):
        class SahteTextCtrl:
            def __init__(self, metin):
                self.metin = metin
                self.sel = (0, len(metin))

            def GetValue(self):
                return self.metin

            def GetSelection(self):
                return self.sel

            def SetSelection(self, bas, bit):
                self.sel = (bas, bit)

            def GetInsertionPoint(self):
                return self.sel[0]

            def SetInsertionPoint(self, pos):
                self.sel = (pos, pos)

            def Replace(self, bas, bit, yeni):
                self.metin = self.metin[:bas] + yeni + self.metin[bit:]

            def SetFocus(self):
                pass

        pencere = self.compose_mod.YeniPostaPenceresi.__new__(self.compose_mod.YeniPostaPenceresi)
        pencere.txt_icerik = SahteTextCtrl("Elma\nArmut\nKiraz")

        # 1. Çağrı: bullet
        pencere.liste_degistir()
        self.assertIn("• Elma", pencere.txt_icerik.GetValue())
        self.assertIn("• Armut", pencere.txt_icerik.GetValue())
        self.assertIn("• Kiraz", pencere.txt_icerik.GetValue())

        # 2. Çağrı: numbered
        pencere.txt_icerik.SetSelection(0, len(pencere.txt_icerik.GetValue()))
        pencere.liste_degistir()
        self.assertIn("1. Elma", pencere.txt_icerik.GetValue())
        self.assertIn("2. Armut", pencere.txt_icerik.GetValue())
        self.assertIn("3. Kiraz", pencere.txt_icerik.GetValue())

        # 3. Çağrı: none (liste kaldırılır)
        pencere.txt_icerik.SetSelection(0, len(pencere.txt_icerik.GetValue()))
        pencere.liste_degistir()
        self.assertEqual(pencere.txt_icerik.GetValue(), "Elma\nArmut\nKiraz")


if __name__ == "__main__":
    unittest.main()
