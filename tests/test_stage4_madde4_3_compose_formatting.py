# -*- coding: utf-8 -*-
"""Aşama 4, Madde 4.3: YeniPostaPenceresi zengin metin biçimlendirme ve kısayol testleri."""

import ast
import pathlib
import types
import unittest
from unittest.mock import Mock, patch

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPOSE_WINDOW_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "compose_window.py"


def _metot_cikar(sinif_adi, metot_adi, global_alan):
    agac = ast.parse(COMPOSE_WINDOW_PY.read_text(encoding="utf-8"))
    sinif = next(
        dugum for dugum in agac.body
        if isinstance(dugum, ast.ClassDef) and dugum.name == sinif_adi
    )
    metot = next(
        dugum for dugum in sinif.body
        if isinstance(dugum, ast.FunctionDef) and dugum.name == metot_adi
    )
    modul_agaci = ast.Module(body=[metot], type_ignores=[])
    ast.fix_missing_locations(modul_agaci)
    alan = dict(global_alan)
    exec(compile(modul_agaci, str(COMPOSE_WINDOW_PY), "exec"), alan)
    return alan[metot_adi]


class SahteTextAttr:
    def __init__(self):
        self._weight = 400
        self._style = 90
        self._underlined = False
        self._url = ""
        self._colour = None

    def SetFontWeight(self, w):
        self._weight = w

    def GetFontWeight(self):
        return self._weight

    def SetFontStyle(self, s):
        self._style = s

    def GetFontStyle(self):
        return self._style

    def SetFontUnderlined(self, u):
        self._underlined = bool(u)

    def GetFontUnderlined(self):
        return self._underlined

    def SetURL(self, url):
        self._url = str(url or "")

    def GetURL(self):
        return self._url

    def SetTextColour(self, col):
        self._colour = col

    def GetTextColour(self):
        return self._colour


class TestComposeFormattingShortcuts(unittest.TestCase):
    def setUp(self):
        self.soylenen_mesajlar = []

        def sahte_mesaj_soyle(mesaj, callback, ad=""):
            self.soylenen_mesajlar.append((mesaj, ad))
            if callable(callback):
                callback()

        self.sahte_wx = types.SimpleNamespace(
            WXK_RETURN=13,
            WXK_NUMPAD_ENTER=370,
            WXK_ESCAPE=27,
            ID_OK=5100,
            ID_CANCEL=5101,
            FONTWEIGHT_NORMAL=400,
            FONTWEIGHT_BOLD=700,
            FONTSTYLE_NORMAL=90,
            FONTSTYLE_ITALIC=93,
            TextAttr=SahteTextAttr,
            Colour=lambda r, g, b: (r, g, b),
        )

        self.global_alan = {
            "_": lambda m: m,
            "wx": self.sahte_wx,
            "mesaj_soyle_ve_sonra_calistir": sahte_mesaj_soyle,
            "hata_kaydet": Mock(),
            "BaglantiEklePenceresi": Mock(),
            "RE_BAGLANTI_ETIKETI": None,
        }
        self.metot_tus_yakalandi = _metot_cikar("YeniPostaPenceresi", "tus_yakalandi", self.global_alan)
        self.metot_bicimlendir = _metot_cikar("YeniPostaPenceresi", "bicimlendir", self.global_alan)
        self.metot_baglanti_ekle = _metot_cikar("YeniPostaPenceresi", "baglanti_ekle_diyalogu_ac", self.global_alan)

    def test_metin_odaktayken_ctrl_b_bicimlendirir(self):
        txt_icerik = Mock()
        pencere = types.SimpleNamespace(
            txt_icerik=txt_icerik,
            FindFocus=Mock(return_value=txt_icerik),
            bicimlendir=Mock(),
            baglanti_ekle_diyalogu_ac=Mock(),
            gonder_tiklandi=Mock(),
            iptal_tiklandi=Mock(),
        )
        olay = Mock()
        olay.GetKeyCode.return_value = ord("b")
        olay.ControlDown.return_value = True
        olay.AltDown.return_value = False
        olay.ShiftDown.return_value = False

        self.metot_tus_yakalandi(pencere, olay)

        pencere.bicimlendir.assert_called_once_with("b", "Kalın")
        olay.Skip.assert_not_called()

    def test_metin_odaktayken_ctrl_k_baglanti_penceresi_acar(self):
        txt_icerik = Mock()
        pencere = types.SimpleNamespace(
            txt_icerik=txt_icerik,
            FindFocus=Mock(return_value=txt_icerik),
            bicimlendir=Mock(),
            baglanti_ekle_diyalogu_ac=Mock(),
            gonder_tiklandi=Mock(),
            iptal_tiklandi=Mock(),
        )
        olay = Mock()
        olay.GetKeyCode.return_value = ord("k")
        olay.ControlDown.return_value = True
        olay.AltDown.return_value = False
        olay.ShiftDown.return_value = False

        self.metot_tus_yakalandi(pencere, olay)

        pencere.baglanti_ekle_diyalogu_ac.assert_called_once()
        olay.Skip.assert_not_called()

    def test_metin_odakta_degilken_ctrl_b_gecilir(self):
        txt_icerik = Mock()
        baska_denetim = Mock()
        pencere = types.SimpleNamespace(
            txt_icerik=txt_icerik,
            FindFocus=Mock(return_value=baska_denetim),
            bicimlendir=Mock(),
            baglanti_ekle_diyalogu_ac=Mock(),
            gonder_tiklandi=Mock(),
            iptal_tiklandi=Mock(),
        )
        olay = Mock()
        olay.GetKeyCode.return_value = ord("b")
        olay.ControlDown.return_value = True
        olay.AltDown.return_value = False
        olay.ShiftDown.return_value = False

        self.metot_tus_yakalandi(pencere, olay)

        pencere.bicimlendir.assert_not_called()
        olay.Skip.assert_called_once()

    def test_bicimlendir_secili_metni_kalin_yapar_ve_duyurur(self):
        txt_icerik = Mock()
        txt_icerik.GetSelection.return_value = (8, 14)
        txt_icerik.GetValue.return_value = "Merhaba Mehmet Bey"

        def sahte_get_style(pos, attr):
            attr.SetFontWeight(self.sahte_wx.FONTWEIGHT_NORMAL)
            return True

        txt_icerik.GetStyle = sahte_get_style
        pencere = types.SimpleNamespace(txt_icerik=txt_icerik)

        self.metot_bicimlendir(pencere, "b", "Kalın")

        # Kod etiketi yazılmamalı, doğrudan SetStyle çağrılmalı
        txt_icerik.Replace.assert_not_called()
        txt_icerik.SetStyle.assert_called_once()
        args = txt_icerik.SetStyle.call_args[0]
        self.assertEqual(args[0], 8)
        self.assertEqual(args[1], 14)
        self.assertEqual(args[2].GetFontWeight(), self.sahte_wx.FONTWEIGHT_BOLD)
        txt_icerik.SetSelection.assert_called_once_with(8, 14)
        self.assertEqual(len(self.soylenen_mesajlar), 1)
        self.assertEqual(self.soylenen_mesajlar[0][0], "Kalın yapıldı.")

    def test_bicimlendir_zaten_kalin_metni_normale_dondurur(self):
        txt_icerik = Mock()
        txt_icerik.GetSelection.return_value = (8, 14)

        def sahte_get_style(pos, attr):
            attr.SetFontWeight(self.sahte_wx.FONTWEIGHT_BOLD)
            return True

        txt_icerik.GetStyle = sahte_get_style
        pencere = types.SimpleNamespace(txt_icerik=txt_icerik)

        self.metot_bicimlendir(pencere, "b", "Kalın")

        txt_icerik.Replace.assert_not_called()
        txt_icerik.SetStyle.assert_called_once()
        args = txt_icerik.SetStyle.call_args[0]
        self.assertEqual(args[2].GetFontWeight(), self.sahte_wx.FONTWEIGHT_NORMAL)
        self.assertEqual(len(self.soylenen_mesajlar), 1)
        self.assertEqual(self.soylenen_mesajlar[0][0], "Kalın kaldırıldı.")

    def test_bicimlendir_secim_yoksa_yazma_stilini_acar_ve_duyurur(self):
        txt_icerik = Mock()
        txt_icerik.GetSelection.return_value = (5, 5)
        pencere = types.SimpleNamespace(txt_icerik=txt_icerik, _aktif_yazma_stili={})

        self.metot_bicimlendir(pencere, "b", "Kalın")

        # Etiket yazılmamalı, SetDefaultStyle çağrılmalı
        txt_icerik.WriteText.assert_not_called()
        txt_icerik.SetDefaultStyle.assert_called_once()
        args = txt_icerik.SetDefaultStyle.call_args[0]
        self.assertEqual(args[0].GetFontWeight(), self.sahte_wx.FONTWEIGHT_BOLD)
        self.assertEqual(self.soylenen_mesajlar[0][0], "Kalın açık.")

        # İkinci basışta kapanmalı
        self.metot_bicimlendir(pencere, "b", "Kalın")
        self.assertEqual(self.soylenen_mesajlar[1][0], "Kalın kapalı.")

    def test_baglanti_ekle_gorunen_metne_link_stili_uygular(self):
        txt_icerik = Mock()
        txt_icerik.GetSelection.return_value = (0, 0)
        txt_icerik.GetInsertionPoint.return_value = 10
        txt_icerik.GetValue.return_value = "Merhaba dunya"

        sahte_dialog = Mock()
        sahte_dialog.ShowModal.return_value = self.sahte_wx.ID_OK
        sahte_dialog.sonuc_metin = "Web Sitem"
        sahte_dialog.sonuc_url = "https://mehmetaykurt.com.tr"
        sahte_dialog.baglanti_silindi = False
        self.global_alan["BaglantiEklePenceresi"].return_value = sahte_dialog

        pencere = types.SimpleNamespace(
            txt_icerik=txt_icerik,
            _baglantilar={},
            FindFocus=Mock(return_value=txt_icerik),
        )

        self.metot_baglanti_ekle(pencere)

        # Sadece "Web Sitem" yazılmalı (<a href> etiketi DEĞİL!)
        txt_icerik.WriteText.assert_called_once_with("Web Sitem")
        # 10..19 aralığına stil uygulanmalı
        txt_icerik.SetStyle.assert_called_once()
        args = txt_icerik.SetStyle.call_args[0]
        self.assertEqual(args[0], 10)
        self.assertEqual(args[1], 19)
        self.assertTrue(args[2].GetFontUnderlined())
        self.assertEqual(pencere._baglantilar[(10, 19)], "https://mehmetaykurt.com.tr")
        self.assertEqual(self.soylenen_mesajlar[0][0], "Bağlantı eklendi.")

    def test_baglanti_duzenleme_ve_kaldirma(self):
        txt_icerik = Mock()
        txt_icerik.GetSelection.return_value = (12, 12)
        txt_icerik.GetInsertionPoint.return_value = 12
        txt_icerik.GetValue.return_value = "Web siteme (Web Sitem) beklerim"

        sahte_dialog = Mock()
        sahte_dialog.ShowModal.return_value = self.sahte_wx.ID_OK
        sahte_dialog.baglanti_silindi = True
        self.global_alan["BaglantiEklePenceresi"].return_value = sahte_dialog

        pencere = types.SimpleNamespace(
            txt_icerik=txt_icerik,
            _baglantilar={(10, 19): "https://mehmetaykurt.com.tr"},
            FindFocus=Mock(return_value=txt_icerik),
        )

        self.metot_baglanti_ekle(pencere)

        self.assertNotIn((10, 19), pencere._baglantilar)
        self.assertEqual(self.soylenen_mesajlar[0][0], "Bağlantı kaldırıldı.")


if __name__ == "__main__":
    unittest.main()
