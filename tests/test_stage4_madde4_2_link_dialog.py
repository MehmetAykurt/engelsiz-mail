# -*- coding: utf-8 -*-
"""Aşama 4, Madde 4.2: Bağlantı Ekleme Penceresi (BaglantiEklePenceresi) birim testleri."""

import ast
import pathlib
import types
import unittest
from unittest.mock import Mock

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
LINK_DIALOG_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "link_dialog.py"


def _metot_cikar(sinif_adi, metot_adi, global_alan):
    agac = ast.parse(LINK_DIALOG_PY.read_text(encoding="utf-8"))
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
    exec(compile(modul_agaci, str(LINK_DIALOG_PY), "exec"), alan)
    return alan[metot_adi]


class TestBaglantiEklePenceresiYapi(unittest.TestCase):
    def setUp(self):
        self.kaynak = LINK_DIALOG_PY.read_text(encoding="utf-8")

    def test_pencere_basligi_ve_alanlar_tanimli(self):
        self.assertIn('_("Bağlantı Ekle")', self.kaynak)
        self.assertIn('self.txt_metin.SetName(_("Görünen metin"))', self.kaynak)
        self.assertIn('self.txt_url.SetName(_("Web adresi (URL)"))', self.kaynak)
        self.assertIn('self.tamam_btn.SetDefault()', self.kaynak)
        self.assertIn('self.tamam_btn.Bind(wx.EVT_BUTTON, self.onayla)', self.kaynak)


class TestBaglantiEklePenceresiDavranis(unittest.TestCase):
    def setUp(self):
        self.soylenen_mesajlar = []

        def sahte_ui_message(metin):
            self.soylenen_mesajlar.append(str(metin))

        self.global_alan = {
            "_": lambda m: m,
            "ui": types.SimpleNamespace(message=sahte_ui_message),
            "wx": types.SimpleNamespace(ID_OK=5100, ID_CANCEL=5101),
            "baglanti_olustur": lambda m, u: f'<a href="{u}">{m}</a>',
            "url_guvenli_yap": lambda u: ("https://" + u) if not str(u).startswith("http") else str(u),
        }
        self.metot_onayla = _metot_cikar("BaglantiEklePenceresi", "onayla", self.global_alan)

    def test_url_bos_ise_uyari_verir_ve_odaklar(self):
        pencere = types.SimpleNamespace(
            txt_metin=Mock(GetValue=Mock(return_value="Örnek Metin")),
            txt_url=Mock(GetValue=Mock(return_value="")),
            sonuc_etiketi="",
            EndModal=Mock(),
        )
        self.metot_onayla(pencere)

        self.assertEqual(len(self.soylenen_mesajlar), 1)
        self.assertIn("Lütfen bir web adresi yazın.", self.soylenen_mesajlar[0])
        pencere.txt_url.SetFocus.assert_called_once()
        pencere.EndModal.assert_not_called()
        self.assertEqual(pencere.sonuc_etiketi, "")

    def test_gecerli_url_ve_metinle_onay(self):
        pencere = types.SimpleNamespace(
            txt_metin=Mock(GetValue=Mock(return_value="Web Sitem")),
            txt_url=Mock(GetValue=Mock(return_value="https://mehmetaykurt.com.tr")),
            sonuc_etiketi="",
            EndModal=Mock(),
        )
        self.metot_onayla(pencere)

        self.assertEqual(pencere.sonuc_etiketi, '<a href="https://mehmetaykurt.com.tr">Web Sitem</a>')
        pencere.EndModal.assert_called_once_with(5100)

    def test_metin_bos_ise_url_metin_olarak_kullanilir(self):
        pencere = types.SimpleNamespace(
            txt_metin=Mock(GetValue=Mock(return_value="")),
            txt_url=Mock(GetValue=Mock(return_value="https://google.com")),
            sonuc_etiketi="",
            EndModal=Mock(),
        )
        self.metot_onayla(pencere)

        self.assertEqual(pencere.sonuc_etiketi, '<a href="https://google.com">https://google.com</a>')
        pencere.EndModal.assert_called_once_with(5100)


if __name__ == "__main__":
    unittest.main()
