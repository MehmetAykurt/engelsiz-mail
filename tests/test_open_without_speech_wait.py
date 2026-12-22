# -*- coding: utf-8 -*-
"""E-posta açma ve yanıt hazırlama, NVDA konuşmasının bitmesini beklememelidir.

Konuşma, kullanıcı bir tuşa bastığında iptal edilir ve bitiş geri çağrısı hiç gelmez;
iş o zaman yalnızca güvence zamanlayıcısı dolunca başlardı (eskiden 10 saniye).
"""

import ast
import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support.module_loader import load_mail_module, module  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui"
LOGGER = module("mail.logger", hata_kaydet=mock.Mock(), uyari_kaydet=mock.Mock())


def _fonksiyon(dosya, ad, ortam):
    agac = ast.parse((UI / dosya).read_text(encoding="utf-8"))
    fonk = next(d for d in agac.body if isinstance(d, ast.FunctionDef) and d.name == ad)
    modul = ast.Module(body=[fonk], type_ignores=[])
    ast.fix_missing_locations(modul)
    alan = dict(ortam)
    exec(compile(modul, str(UI / dosya), "exec"), alan)
    return alan[ad]


def _ortam():
    ortam = types.SimpleNamespace(
        calisanlar=[],
        duyurular=[],
        bekleyen_geri_cagrilar=[],
    )
    sozluk = {
        "_": lambda m: m,
        "LISTE_MODU_EPOSTA": "eposta",
        "arka_planda_calistir": lambda fonk, *a: ortam.calisanlar.append((fonk, a)),
        # Konuşma iptal edildi: geri çağrı hiç çalıştırılmaz.
        "mesaj_soyle_ve_sonra_calistir": lambda m, cb, **k: ortam.bekleyen_geri_cagrilar.append((m, cb)),
        "ui": types.SimpleNamespace(message=ortam.duyurular.append),
    }
    return ortam, sozluk


class TestMesajAcmaKonusmayiBeklemez(unittest.TestCase):
    def _pencere(self, taslak=False):
        return types.SimpleNamespace(
            liste_modu="eposta",
            mailler=[{"id": "7", "ids": ["7"], "thread_id": ""}],
            aktif_klasor=lambda: "INBOX",
            taslak_klasoru_mu=lambda k: taslak,
            sunucudan_icerik_indir=mock.Mock(name="indir"),
            sunucudan_konusma_icerigi_indir=mock.Mock(),
        )

    def test_eposta_acma_hemen_baslar_konusma_iptal_edilse_bile(self):
        ortam, sozluk = _ortam()
        mesaj_oku = _fonksiyon("message_actions.py", "mesaj_oku", sozluk)
        pencere = self._pencere()
        mesaj_oku(pencere, types.SimpleNamespace(GetIndex=lambda: 0))
        self.assertEqual(1, len(ortam.calisanlar), "Yükleme konuşmayı beklemeden başlamalı.")
        self.assertEqual(("7", "INBOX"), ortam.calisanlar[0][1])
        # Enter'a basınca e-posta açılır; ayrıca "açılıyor" diye duyurulmaz.
        self.assertEqual([], ortam.duyurular)
        self.assertEqual([], ortam.bekleyen_geri_cagrilar)

    def test_taslak_acma_da_hemen_baslar(self):
        ortam, sozluk = _ortam()
        mesaj_oku = _fonksiyon("message_actions.py", "mesaj_oku", sozluk)
        mesaj_oku(self._pencere(taslak=True), types.SimpleNamespace(GetIndex=lambda: 0))
        self.assertEqual(1, len(ortam.calisanlar))
        self.assertEqual([], ortam.duyurular)

    def test_yanit_hazirlama_hemen_baslar(self):
        ortam, sozluk = _ortam()
        fonk = _fonksiyon("message_actions.py", "secili_mesaji_yanitla_veya_ilet", sozluk)
        pencere = types.SimpleNamespace(
            yukleniyor=False,
            liste=types.SimpleNamespace(GetFocusedItem=lambda: 0),
            mailler=[{"id": "7"}],
            aktif_klasor=lambda: "INBOX",
            sunucudan_yanit_veya_ilet_hazirla=mock.Mock(),
        )
        fonk(pencere, "yanitla")
        self.assertEqual(1, len(ortam.calisanlar))
        self.assertEqual(["Yanıt hazırlanıyor."], ortam.duyurular)
        self.assertEqual([], ortam.bekleyen_geri_cagrilar)


class TestKonusmaGuvenceSuresi(unittest.TestCase):
    def _yukle(self):
        wx = module("wx", CallAfter=lambda f, *a: f(*a), CallLater=mock.Mock())
        stubs = {
            "wx": wx,
            "speech": module("speech", speak=mock.Mock(), Spri=types.SimpleNamespace(NOW=1)),
            "speech.commands": module("speech.commands", CallbackCommand=mock.Mock()),
            "mail.logger": LOGGER,
        }
        cm = load_mail_module("message_center", stubs=stubs)
        mc = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        return mc, wx

    def test_kisa_mesajda_guvence_suresi_kisadir(self):
        mc, _wx = self._yukle()
        sure = mc._guvence_suresi_ms("E-posta görüntüleniyor.")
        self.assertGreaterEqual(sure, 1500)
        self.assertLessEqual(sure, 4000)

    def test_uzun_mesajda_sure_artar_ama_ust_siniri_vardir(self):
        mc, _wx = self._yukle()
        kisa = mc._guvence_suresi_ms("Tamam.")
        uzun = mc._guvence_suresi_ms("x" * 80)
        cok_uzun = mc._guvence_suresi_ms("x" * 5000)
        self.assertLess(kisa, uzun)
        self.assertLessEqual(cok_uzun, 6000)

    def test_varsayilan_guvence_10_saniye_degildir(self):
        mc, wx = self._yukle()
        mc.mesaj_soyle_ve_sonra_calistir("E-posta görüntüleniyor.", lambda: None)
        sureler = [c.args[0] for c in wx.CallLater.call_args_list]
        self.assertTrue(sureler)
        self.assertTrue(all(s < 10000 for s in sureler), sureler)

    def test_acik_verilen_sure_korunur(self):
        mc, wx = self._yukle()
        mc.mesaj_soyle_ve_sonra_calistir("x", lambda: None, guvence_bekleme_ms=7777)
        self.assertIn(7777, [c.args[0] for c in wx.CallLater.call_args_list])


if __name__ == "__main__":
    unittest.main()
