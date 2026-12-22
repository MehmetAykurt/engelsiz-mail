# -*- coding: utf-8 -*-
"""Aşama 1, Madde 1.1: E-posta görünümü ayar tanımları testleri."""

import importlib.util
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock

MAIL_KOKU = pathlib.Path(__file__).resolve().parents[1] / "addon" / "globalPlugins" / "mail"


def _modul(ad, **uyeler):
    sonuc = types.ModuleType(ad)
    for uye_adi, deger in uyeler.items():
        setattr(sonuc, uye_adi, deger)
    return sonuc


def config_modulu_yukle(ham_ayarlar=None):
    if ham_ayarlar is None:
        ham_ayarlar = {}
    depo = dict(ham_ayarlar)

    paket = _modul("mail")
    paket.__path__ = [str(MAIL_KOKU)]
    wx = _modul(
        "wx",
        FONTSTYLE_NORMAL=0,
        FONTSTYLE_ITALIC=1,
        FONTWEIGHT_NORMAL=0,
        FONTWEIGHT_BOLD=1,
    )

    def sahte_json_guncelle(dosya, varsayilan, guncelleyici):
        yeni = guncelleyici(dict(depo))
        depo.clear()
        depo.update(yeni)
        return True

    sahteler = {
        "wx": wx,
        "mail": paket,
        "mail.errors": _modul("mail.errors", MailHatasi=RuntimeError),
        "mail.logger": _modul("mail.logger", hata_kaydet=Mock()),
        "mail.paths": _modul("mail.paths", AYARLAR_DOSYASI="ayarlar.json"),
        "mail.security": _modul(
            "mail.security",
            uygulama_sifresini_sifrele=Mock(return_value="sifreli"),
            uygulama_sifresini_coz=Mock(return_value="cozulmus"),
        ),
        "mail.storage": _modul(
            "mail.storage",
            guvenli_json_oku=lambda dosya, varsayilan: dict(depo),
            guvenli_json_guncelle=sahte_json_guncelle,
        ),
        "mail.validators": _modul(
            "mail.validators",
            bildirim_ses_dosyasi_duzenle=lambda yol: str(yol or "").strip(),
        ),
    }

    eski_moduller = {k: sys.modules.get(k) for k in sahteler}
    sys.modules.update(sahteler)
    try:
        dosya_yolu = MAIL_KOKU / "config.py"
        spec = importlib.util.spec_from_file_location("mail.config", dosya_yolu)
        modul = importlib.util.module_from_spec(spec)
        sys.modules["mail.config"] = modul
        spec.loader.exec_module(modul)
        return modul, depo
    finally:
        for k, v in eski_moduller.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


class TestEpostaGorunumuAyari(unittest.TestCase):
    def test_eposta_gorunumu_duzenle_varsayilan_ve_gecerli_degerler(self):
        cfg, _ = config_modulu_yukle()
        self.assertEqual(cfg.eposta_gorunumu_duzenle("metin"), "metin")
        self.assertEqual(cfg.eposta_gorunumu_duzenle("html"), "html")
        self.assertEqual(cfg.eposta_gorunumu_duzenle("HTML"), "html")
        self.assertEqual(cfg.eposta_gorunumu_duzenle("  html  "), "html")
        self.assertEqual(cfg.eposta_gorunumu_duzenle("  METIN  "), "metin")
        self.assertEqual(cfg.eposta_gorunumu_duzenle("gecersiz"), "metin")
        self.assertEqual(cfg.eposta_gorunumu_duzenle(None), "metin")
        self.assertEqual(cfg.eposta_gorunumu_duzenle(""), "metin")

    def test_eposta_gorunumu_yukle_varsayilan_metindir(self):
        cfg, _ = config_modulu_yukle({})
        self.assertEqual(cfg.eposta_gorunumu_yukle(), "metin")

    def test_eposta_gorunumu_yukle_kayitli_html_degerini_okur(self):
        cfg, _ = config_modulu_yukle({"eposta_gorunumu": "html"})
        self.assertEqual(cfg.eposta_gorunumu_yukle(), "html")

    def test_eposta_gorunumu_kaydet_ayari_gunceller(self):
        cfg, depo = config_modulu_yukle({})
        self.assertEqual(cfg.eposta_gorunumu_yukle(), "metin")

        cfg.eposta_gorunumu_kaydet("html")
        self.assertEqual(depo.get("eposta_gorunumu"), "html")
        self.assertEqual(cfg.eposta_gorunumu_yukle(), "html")

        cfg.eposta_gorunumu_kaydet("metin")
        self.assertEqual(depo.get("eposta_gorunumu"), "metin")
        self.assertEqual(cfg.eposta_gorunumu_yukle(), "metin")

    def test_gorunum_ayarlari_sifirla_eposta_gorunumunu_temizler(self):
        cfg, depo = config_modulu_yukle({"eposta_gorunumu": "html"})
        self.assertEqual(cfg.eposta_gorunumu_yukle(), "html")

        cfg.gorunum_ayarlari_sifirla()
        self.assertNotIn("eposta_gorunumu", depo)
        self.assertEqual(cfg.eposta_gorunumu_yukle(), "metin")


if __name__ == "__main__":
    unittest.main()
