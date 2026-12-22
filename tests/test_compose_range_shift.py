# -*- coding: utf-8 -*-
"""Bağlantı, hizalama ve başlık konumları metin düzenlenince doğru yerde kalmalıdır."""

import ast
import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support.module_loader import load_mail_module  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPOSE_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "compose_window.py"


class Duzenleme(unittest.TestCase):
    def setUp(self):
        cm = load_mail_module("html_composer")
        self.hc = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    # --- değişim bulma ---
    def test_ekleme_bulunur(self):
        self.assertEqual((5, 0, 3), self.hc.metin_degisimini_bul("abcdefgh", "abcdeXYZfgh")[:3])

    def test_silme_bulunur(self):
        self.assertEqual((2, 3, 0), self.hc.metin_degisimini_bul("abcdefgh", "abfgh")[:3])

    def test_degistirme_bulunur(self):
        self.assertEqual((2, 2, 3), self.hc.metin_degisimini_bul("abcdefgh", "abXYZefgh")[:3])

    def test_ayni_metin_degisim_yok(self):
        self.assertIsNone(self.hc.metin_degisimini_bul("abc", "abc"))

    def test_imlec_ipucu_tekrarli_harflerde_dogru_konumu_secer(self):
        # "aaa" -> "aaaa": imleç 4'te ise ekleme sondadır; 1'de ise başta.
        self.assertEqual(3, self.hc.metin_degisimini_bul("aaa", "aaaa", imlec=4)[0])
        self.assertEqual(0, self.hc.metin_degisimini_bul("aaa", "aaaa", imlec=1)[0])

    # --- aralık kaydırma ---
    def test_onune_yazinca_baglanti_saga_kayar(self):
        sonuc = self.hc.aralik_sozlugunu_kaydir({(8, 13): "u"}, 0, 0, 7)
        self.assertEqual({(15, 20): "u"}, sonuc)

    def test_sonrasina_yazinca_baglanti_degismez(self):
        self.assertEqual({(8, 13): "u"}, self.hc.aralik_sozlugunu_kaydir({(8, 13): "u"}, 20, 0, 5))

    def test_tam_bitisine_yazinca_baglanti_uzamaz(self):
        self.assertEqual({(8, 13): "u"}, self.hc.aralik_sozlugunu_kaydir({(8, 13): "u"}, 13, 0, 4))

    def test_tam_basina_yazinca_baglanti_kayar(self):
        self.assertEqual({(10, 15): "u"}, self.hc.aralik_sozlugunu_kaydir({(8, 13): "u"}, 8, 0, 2))

    def test_icine_yazinca_baglanti_uzar(self):
        self.assertEqual({(8, 15): "u"}, self.hc.aralik_sozlugunu_kaydir({(8, 13): "u"}, 10, 0, 2))

    def test_oncesinden_silince_sola_kayar(self):
        self.assertEqual({(5, 10): "u"}, self.hc.aralik_sozlugunu_kaydir({(8, 13): "u"}, 0, 3, 0))

    def test_icinden_silince_kisalir(self):
        self.assertEqual({(8, 11): "u"}, self.hc.aralik_sozlugunu_kaydir({(8, 13): "u"}, 9, 2, 0))

    def test_tamamen_silinen_aralik_dusurulur(self):
        self.assertEqual({}, self.hc.aralik_sozlugunu_kaydir({(8, 13): "u"}, 7, 8, 0))

    def test_baslangic_kismen_silinirse_kalan_bolum_korunur(self):
        # 6..10 silinir; bağlantının 10..13 bölümü kalır ve 6'dan başlar.
        self.assertEqual({(6, 9): "u"}, self.hc.aralik_sozlugunu_kaydir({(8, 13): "u"}, 6, 4, 0))

    def test_birden_cok_aralik_bagimsiz_kayar(self):
        sozluk = {(0, 4): 1, (10, 14): 2, (30, 40): 3}
        sonuc = self.hc.aralik_sozlugunu_kaydir(sozluk, 20, 0, 5)
        self.assertEqual({(0, 4): 1, (10, 14): 2, (35, 45): 3}, sonuc)

    # --- uçtan uca: dönüştürücü ---
    def test_kaydirilan_baglanti_dogru_kelimeye_uygulanir(self):
        class Kontrol:
            def __init__(self, metin):
                self.metin = metin

            def GetValue(self):
                return self.metin

        eski = "Merhaba dünya"
        yeni = "Selam. Merhaba dünya"
        sozluk = {(8, 13): "https://example.com"}  # "dünya"
        # Eski (hatalı) davranış: konumlar kaydırılmadan kullanılır.
        yanlis = self.hc.zengin_metinden_htmle_donustur(Kontrol(yeni), baglantilar=sozluk)
        self.assertNotIn('>dünya</a>', yanlis)
        # Yeni davranış: konumlar metne uyarlanır.
        degisim = self.hc.metin_degisimini_bul(eski, yeni)
        kaydirilmis = self.hc.aralik_sozlugunu_kaydir(sozluk, *degisim[:3])
        dogru = self.hc.zengin_metinden_htmle_donustur(Kontrol(yeni), baglantilar=kaydirilmis)
        self.assertIn('<a href="https://example.com">dünya</a>', dogru)


class PencereMetinDegisti(unittest.TestCase):
    def _metot(self):
        agac = ast.parse(COMPOSE_PY.read_text(encoding="utf-8"))
        sinif = next(d for d in agac.body if isinstance(d, ast.ClassDef))
        metot = next(d for d in sinif.body if isinstance(d, ast.FunctionDef) and d.name == "_metin_degisti")
        modul = ast.Module(body=[metot], type_ignores=[])
        ast.fix_missing_locations(modul)
        cm = load_mail_module("html_composer")
        hc = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        alan = {
            "metin_degisimini_bul": hc.metin_degisimini_bul,
            "aralik_sozlugunu_kaydir": hc.aralik_sozlugunu_kaydir,
            "hata_kaydet": mock.Mock(),
        }
        exec(compile(modul, str(COMPOSE_PY), "exec"), alan)
        return alan["_metin_degisti"]

    def test_metin_degisince_uc_sozluk_de_kayar(self):
        metot = self._metot()
        olay = mock.Mock()
        pencere = types.SimpleNamespace(
            _onceki_metin="Merhaba dünya",
            txt_icerik=types.SimpleNamespace(
                GetValue=lambda: "Selam. Merhaba dünya",
                GetInsertionPoint=lambda: 7,
            ),
            _baglantilar={(8, 13): "u"},
            _hizalamalar={(0, 13): "center"},
            _basliklar={(0, 13): 1},
        )
        metot(pencere, olay)
        self.assertEqual({(15, 20): "u"}, pencere._baglantilar)
        self.assertEqual({(0, 20): "center"}, pencere._hizalamalar)
        self.assertEqual({(0, 20): 1}, pencere._basliklar)
        self.assertEqual("Selam. Merhaba dünya", pencere._onceki_metin)
        olay.Skip.assert_called_once()

    def test_metin_ayniysa_hicbir_sey_degismez(self):
        metot = self._metot()
        pencere = types.SimpleNamespace(
            _onceki_metin="abc",
            txt_icerik=types.SimpleNamespace(GetValue=lambda: "abc", GetInsertionPoint=lambda: 0),
            _baglantilar={(0, 3): "u"},
            _hizalamalar={},
            _basliklar={},
        )
        metot(pencere, mock.Mock())
        self.assertEqual({(0, 3): "u"}, pencere._baglantilar)


class KaynakDenetimi(unittest.TestCase):
    def test_metin_olayi_baglidir(self):
        kaynak = COMPOSE_PY.read_text(encoding="utf-8")
        self.assertIn("self.txt_icerik.Bind(wx.EVT_TEXT, self._metin_degisti)", kaynak)


if __name__ == "__main__":
    unittest.main()
