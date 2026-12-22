# -*- coding: utf-8 -*-
"""Panodan eklenen satır içi resimlerin boyutu sınırlandırılmalıdır."""

import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support import load_mail_module, module  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPOSE_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "compose_window.py"
LOGGER = module("mail.logger", hata_kaydet=lambda *a, **k: None, uyari_kaydet=lambda *a, **k: None)


class SahteWx:
    BITMAP_TYPE_PNG = 1

    def __init__(self, dosyalar):
        self.dosyalar = dosyalar
        self.TheClipboard = types.SimpleNamespace(
            Open=lambda: True, Close=lambda: None, GetData=lambda nesne: nesne.veri_var,
        )

        class BitmapDataObject:
            veri_var = False

        class FileDataObject:
            veri_var = True

            def GetFilenames(inner):
                return list(dosyalar)

        self.BitmapDataObject = BitmapDataObject
        self.FileDataObject = FileDataObject


class TestPanoResimSiniri(unittest.TestCase):
    def _yukle(self, dosya_yolu):
        cm = load_mail_module("clipboard_helpers", stubs={"mail.logger": LOGGER})
        ch = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        ch.wx = SahteWx([dosya_yolu])
        return ch

    def _dosya(self, boyut, ad="resim.png"):
        yol = os.path.join(tempfile.mkdtemp(), ad)
        with open(yol, "wb") as f:
            f.write(b"\x00" * boyut)
        return yol

    def test_kucuk_resim_dosyasi_kabul_edilir(self):
        ch = self._yukle(self._dosya(1024))
        baytlar, uzanti, _ad = ch.panodan_resim_al()
        self.assertEqual(1024, len(baytlar))
        self.assertEqual("png", uzanti)

    def test_cok_buyuk_resim_dosyasi_okunmadan_reddedilir(self):
        yol = self._dosya(ch_sinir_ustu := 11 * 1024 * 1024)
        ch = self._yukle(yol)
        gercek_open = open
        okunan = []

        def izleyen_open(p, *a, **k):
            if os.path.abspath(str(p)) == os.path.abspath(yol):
                okunan.append(p)
            return gercek_open(p, *a, **k)

        with mock.patch("builtins.open", izleyen_open):
            with self.assertRaises(ch.ResimCokBuyukHatasi):
                ch.panodan_resim_al()
        self.assertEqual([], okunan, "Sınırı aşan dosya belleğe okunmamalı.")


class TestMimeResimSiniri(unittest.TestCase):
    def test_satir_ici_resimler_toplam_ek_sinirina_dahildir(self):
        with load_mail_module("smtp_client", stubs={"mail.logger": LOGGER}) as smtp:
            buyuk = {"resim_1": {"bayt": b"\x00" * (11 * 1024 * 1024), "uzanti": "png"}}
            with self.assertRaises(smtp.MailHatasi):
                smtp.eposta_mesaji_olustur(
                    "g@example.com", "a@example.com", "K", "x", [],
                    taslak=True, html_icerik="<p>x</p>", ekli_resimler=buyuk,
                )

    def test_kucuk_resim_sorunsuz_eklenir(self):
        with load_mail_module("smtp_client", stubs={"mail.logger": LOGGER}) as smtp:
            kucuk = {"resim_1": {"bayt": b"\x89PNG" + b"\x00" * 100, "uzanti": "png"}}
            mesaj = smtp.eposta_mesaji_olustur(
                "g@example.com", "a@example.com", "K", "x", [],
                taslak=True, html_icerik="<p>x</p>", ekli_resimler=kucuk,
            )
        self.assertEqual(1, sum(1 for p in mesaj.walk() if p.get_content_type() == "image/png"))


class TestArayuzUyarisi(unittest.TestCase):
    def test_pencere_cok_buyuk_resimde_kullaniciyi_bilgilendirir(self):
        kaynak = COMPOSE_PY.read_text(encoding="utf-8")
        self.assertIn("ResimCokBuyukHatasi", kaynak)
        self.assertIn("Resim çok büyük", kaynak)


class TestBelgelerGizlilikNotu(unittest.TestCase):
    def test_iki_dilde_yerel_onbellek_notu_var(self):
        tr = (PROJECT_ROOT / "addon" / "doc" / "tr" / "readme.html").read_text(encoding="utf-8")
        en = (PROJECT_ROOT / "addon" / "doc" / "en" / "readme.html").read_text(encoding="utf-8")
        self.assertIn("şifrelenmez", tr)
        self.assertIn("not encrypted", en)


if __name__ == "__main__":
    unittest.main()
