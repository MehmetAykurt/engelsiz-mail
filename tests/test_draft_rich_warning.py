# -*- coding: utf-8 -*-
"""Eklentinin geri yükleyemediği biçimi içeren taslak açılırken kullanıcı uyarılmalıdır."""

import ast
import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support.module_loader import load_mail_module  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
DRAFT_ACTIONS_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "draft_actions.py"
MESSAGE_ACTIONS_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "message_actions.py"


class TestZenginBicimAlgilama(unittest.TestCase):
    def setUp(self):
        cm = load_mail_module("html_composer")
        self.hc = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def test_biçimli_ogeler_algilanir(self):
        for html in (
            '<p>x <a href="https://e.com">bağlantı</a></p>',
            "<p><b>kalın</b></p>", "<p><strong>k</strong></p>", "<p><i>i</i></p>",
            "<p><em>i</em></p>", "<p><u>a</u></p>", "<h2>Başlık</h2>",
            '<span><img src="cid:resim_1"></span>', "<table><tr><td>a</td></tr></table>",
            '<p style="text-align: center;">orta</p>',
        ):
            with self.subTest(html=html):
                self.assertTrue(self.hc.html_zengin_bicim_iceriyor_mu(html))

    def test_duz_taslak_algilanmaz(self):
        duz = (
            "<!DOCTYPE html><html><head><style>a { color: #06c; } h1, h2 { margin: 0 }</style></head>"
            "<body><p>Merhaba<br>\nDünya</p><ul><li>bir</li></ul><p style=\"text-align: left;\">x</p></body></html>"
        )
        self.assertFalse(self.hc.html_zengin_bicim_iceriyor_mu(duz))
        self.assertFalse(self.hc.html_zengin_bicim_iceriyor_mu(""))
        self.assertFalse(self.hc.html_zengin_bicim_iceriyor_mu(None))


def _fonksiyon(yol, ad, alan):
    agac = ast.parse(yol.read_text(encoding="utf-8"))
    fonk = next(d for d in agac.body if isinstance(d, ast.FunctionDef) and d.name == ad)
    modul = ast.Module(body=[fonk], type_ignores=[])
    ast.fix_missing_locations(modul)
    ortam = dict(alan)
    exec(compile(modul, str(yol), "exec"), ortam)
    return ortam[ad]


class TestTaslakAcilisUyarisi(unittest.TestCase):
    def _hazirla(self, cevap):
        self.acilan = []
        self.sorular = []
        wx = types.SimpleNamespace(YES=1, NO=2, YES_NO=8, NO_DEFAULT=64, ICON_WARNING=128, CallLater=lambda *a: None)
        gui = types.SimpleNamespace(messageBox=lambda *a, **k: self.sorular.append(a) or cevap)

        class Pencere:
            def __init__(self, *a, **k):
                self.acilan = True

        ortam = {
            "_": lambda m: m,
            "wx": wx,
            "gui": gui,
            "pencere_kullanilabilir_mi": lambda p: True,
            "YeniPostaPenceresi": lambda *a, **k: self.acilan.append(k) or types.SimpleNamespace(),
            "guvenli_modal_goster": lambda *a, **k: None,
        }
        return _fonksiyon(DRAFT_ACTIONS_PY, "taslak_penceresini_ac", ortam), wx

    def _pencere(self):
        return types.SimpleNamespace(
            taslak_klasor_adaylari=lambda k=None: [],
            liste=mock.Mock(),
            taslak_kaydedildi=mock.Mock(),
        )

    def test_zengin_taslakta_uyari_sorulur_ve_hayirda_acilmaz(self):
        fonk, wx = self._hazirla(cevap=2)
        fonk(self._pencere(), {"id": "5", "klasor": "D", "icerik": "x", "zengin_icerik_var": True})
        self.assertEqual(1, len(self.sorular))
        self.assertEqual([], self.acilan, "Hayır denince taslak düzenleme penceresi açılmamalı.")

    def test_zengin_taslakta_evet_denirse_acilir(self):
        fonk, wx = self._hazirla(cevap=1)
        fonk(self._pencere(), {"id": "5", "klasor": "D", "icerik": "x", "zengin_icerik_var": True})
        self.assertEqual(1, len(self.acilan))

    def test_duz_taslakta_soru_sorulmaz(self):
        fonk, wx = self._hazirla(cevap=2)
        fonk(self._pencere(), {"id": "5", "klasor": "D", "icerik": "x"})
        self.assertEqual([], self.sorular)
        self.assertEqual(1, len(self.acilan))


class TestKaynak(unittest.TestCase):
    def test_taslak_verisi_zengin_alani_uretir(self):
        kaynak = MESSAGE_ACTIONS_PY.read_text(encoding="utf-8")
        self.assertIn('"zengin_icerik_var"', kaynak)


if __name__ == "__main__":
    unittest.main()
