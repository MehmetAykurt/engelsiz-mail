# -*- coding: utf-8 -*-
"""Aşama 1, Madde 1.2 ve 1.3: Görünüm menüsü ve NVDA duyurusu testleri."""

import ast
import pathlib
import types
import unittest
from unittest.mock import Mock

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
MAIN_WINDOW_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "main_window.py"


def _metot_olustur(metot_adi, global_alan):
    agac = ast.parse(MAIN_WINDOW_PY.read_text(encoding="utf-8"))
    sinif = next(
        dugum for dugum in agac.body
        if isinstance(dugum, ast.ClassDef) and dugum.name == "GelenKutusuPenceresi"
    )
    metot = next(
        dugum for dugum in sinif.body
        if isinstance(dugum, ast.FunctionDef) and dugum.name == metot_adi
    )
    modul_agaci = ast.Module(body=[metot], type_ignores=[])
    ast.fix_missing_locations(modul_agaci)
    alan = dict(global_alan)
    exec(compile(modul_agaci, str(MAIN_WINDOW_PY), "exec"), alan)
    return alan[metot_adi]


class TestEpostaGorunumuMenusu(unittest.TestCase):
    def setUp(self):
        self.kaynak = MAIN_WINDOW_PY.read_text(encoding="utf-8")

    def test_eposta_gorunumu_menu_idleri_ve_baglantilari_mevcut(self):
        self.assertIn("self.id_eposta_gorunumu_metin = self._yeni_wx_id()", self.kaynak)
        self.assertIn("self.id_eposta_gorunumu_html = self._yeni_wx_id()", self.kaynak)
        self.assertIn(
            "self.Bind(wx.EVT_MENU, self.eposta_gorunumu_metin_sec, id=self.id_eposta_gorunumu_metin)",
            self.kaynak,
        )
        self.assertIn(
            "self.Bind(wx.EVT_MENU, self.eposta_gorunumu_html_sec, id=self.id_eposta_gorunumu_html)",
            self.kaynak,
        )

    def test_gorunum_menusu_altinda_eposta_gorunumu_alt_menusu_olusturuluyor(self):
        self.assertIn("eposta_gorunumu_menu = wx.Menu()", self.kaynak)
        self.assertIn("eposta_gorunumu_menu.AppendRadioItem(", self.kaynak)
        self.assertIn('_("&Metin Görünümü")', self.kaynak)
        self.assertIn('_("&HTML Görünümü")', self.kaynak)
        self.assertIn('gorunum_menu.AppendSubMenu(eposta_gorunumu_menu, _("&E-posta görünümü"))', self.kaynak)

    def test_eposta_gorunumu_metin_sec_mesaj_merkezi_uzerinden_calisir(self):
        kaydedilen = []
        soylenen_mesajlar = []
        calistirilan_callbackler = []

        def sahte_mesaj_soyle(mesaj, callback, ad=""):
            soylenen_mesajlar.append((mesaj, ad))
            if callable(callback):
                calistirilan_callbackler.append(callback)
                callback()

        global_alan = {
            "_": lambda m: m,
            "EPOSTA_GORUNUMU_METIN": "metin",
            "eposta_gorunumu_kaydet": lambda v: (kaydedilen.append(v), True)[1],
            "mesaj_soyle_ve_sonra_calistir": sahte_mesaj_soyle,
            "hata_kaydet": Mock(),
        }
        metot = _metot_olustur("eposta_gorunumu_metin_sec", global_alan)

        sahte_pencere = types.SimpleNamespace(
            eposta_gorunumu_metin_item=Mock(),
            liste=Mock(),
        )
        metot(sahte_pencere)

        self.assertIn("metin", kaydedilen)
        sahte_pencere.eposta_gorunumu_metin_item.Check.assert_called_with(True)
        self.assertTrue(any("Metin olarak ayarlandı" in m[0] for m in soylenen_mesajlar))
        sahte_pencere.liste.SetFocus.assert_called_once()

    def test_eposta_gorunumu_html_sec_mesaj_merkezi_uzerinden_calisir(self):
        kaydedilen = []
        soylenen_mesajlar = []
        calistirilan_callbackler = []

        def sahte_mesaj_soyle(mesaj, callback, ad=""):
            soylenen_mesajlar.append((mesaj, ad))
            if callable(callback):
                calistirilan_callbackler.append(callback)
                callback()

        global_alan = {
            "_": lambda m: m,
            "EPOSTA_GORUNUMU_HTML": "html",
            "eposta_gorunumu_kaydet": lambda v: (kaydedilen.append(v), True)[1],
            "mesaj_soyle_ve_sonra_calistir": sahte_mesaj_soyle,
            "hata_kaydet": Mock(),
        }
        metot = _metot_olustur("eposta_gorunumu_html_sec", global_alan)

        sahte_pencere = types.SimpleNamespace(
            eposta_gorunumu_html_item=Mock(),
            liste=Mock(),
        )
        metot(sahte_pencere)

        self.assertIn("html", kaydedilen)
        sahte_pencere.eposta_gorunumu_html_item.Check.assert_called_with(True)
        self.assertTrue(any("HTML olarak ayarlandı" in m[0] for m in soylenen_mesajlar))
        sahte_pencere.liste.SetFocus.assert_called_once()

    def test_gorunumu_varsayilana_dondur_metin_itemini_isaretler(self):
        global_alan = {
            "_": lambda m: m,
            "gorunum_ayarlari_sifirla": Mock(return_value=True),
            "ui": types.SimpleNamespace(message=Mock()),
            "wx": types.SimpleNamespace(CallAfter=Mock()),
        }
        metot = _metot_olustur("gorunumu_varsayilana_dondur", global_alan)

        sahte_pencere = types.SimpleNamespace(
            eposta_gorunumu_metin_item=Mock(),
            gorunum_uygula=Mock(),
            liste=Mock(),
        )
        metot(sahte_pencere)

        sahte_pencere.gorunum_uygula.assert_called_once()
        sahte_pencere.eposta_gorunumu_metin_item.Check.assert_called_with(True)


if __name__ == "__main__":
    unittest.main()
