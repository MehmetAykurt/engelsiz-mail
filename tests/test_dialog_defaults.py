# -*- coding: utf-8 -*-
"""Metin girişi olan pencerelerde Enter tuşu ana düğmeyi çalıştırmalıdır (NVDA kullanıcıları için)."""

import ast
import pathlib
import unittest

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui"

# (dosya, sınıf): Enter ile onaylanması beklenen pencereler.
ONAY_PENCERELERI = (
    ("archive_dialogs.py", "ArsivSecimPenceresi"),
    ("archive_dialogs.py", "YeniKlasorPenceresi"),
    ("archive_dialogs.py", "ArsivYenidenAdlandirPenceresi"),
    ("settings_dialogs.py", "AyarlarPenceresi"),
    ("settings_dialogs.py", "MesajSayisiPenceresi"),
    ("settings_dialogs.py", "BildirimAyarlariPenceresi"),
    ("link_dialog.py", "BaglantiEklePenceresi"),
    ("image_dialog.py", "ResimAciklamasiPenceresi"),
    ("table_dialog.py", "TabloEklePenceresi"),
)


def _sinif(dosya, ad):
    agac = ast.parse((UI / dosya).read_text(encoding="utf-8"))
    return next(d for d in agac.body if isinstance(d, ast.ClassDef) and d.name == ad)


def _varsayilan_dugme_var_mi(sinif):
    for dugum in ast.walk(sinif):
        if isinstance(dugum, ast.Call) and isinstance(dugum.func, ast.Attribute) and dugum.func.attr == "SetDefault":
            return True
        # wx.ID_OK kimlikli düğme wx tarafından otomatik varsayılan olur.
        if isinstance(dugum, ast.Attribute) and dugum.attr == "ID_OK" and isinstance(dugum.value, ast.Name) and dugum.value.id == "wx":
            for ust in ast.walk(sinif):
                if (
                    isinstance(ust, ast.Call)
                    and isinstance(ust.func, ast.Attribute)
                    and ust.func.attr == "Button"
                    and any(isinstance(a, ast.Attribute) and a.attr == "ID_OK" for a in ust.args)
                ):
                    return True
    return False


class TestEnterIleOnay(unittest.TestCase):
    def test_her_onay_penceresinde_varsayilan_dugme_vardir(self):
        eksik = [
            f"{dosya}:{ad}"
            for dosya, ad in ONAY_PENCERELERI
            if not _varsayilan_dugme_var_mi(_sinif(dosya, ad))
        ]
        self.assertEqual([], eksik, "Enter tuşuyla onaylanamayan pencereler: " + ", ".join(eksik))


class TestArsivSilmeUyarisi(unittest.TestCase):
    def test_arsiv_silme_onayi_epostalarin_silinmedigini_soyler(self):
        kaynak = (UI / "archive_dialogs.py").read_text(encoding="utf-8")
        self.assertIn("e-postalar silinmez", kaynak)


if __name__ == "__main__":
    unittest.main()
