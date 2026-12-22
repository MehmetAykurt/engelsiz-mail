# -*- coding: utf-8 -*-
"""Aşama 4, Ek Özellik: Panodan resim yapıştırma ve CID inline resim testleri."""

import io
import pathlib
import sys
import types
import unittest
from email.message import EmailMessage
from unittest.mock import Mock, patch

TESTS_DIR = pathlib.Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import load_mail_module, module, nvda_module_stubs


class TestResimYapistirma(unittest.TestCase):
    def setUp(self):
        stubs, _, _ = nvda_module_stubs(".")
        stubs["mail.logger"] = module(
            "mail.logger",
            hata_kaydet=lambda *a, **k: None,
            uyari_kaydet=lambda *a, **k: None,
        )
        with load_mail_module("html_composer", stubs=stubs) as composer:
            self.composer = composer
        with load_mail_module("smtp_client", stubs=stubs) as smtp_client:
            self.smtp_client = smtp_client

    def test_zengin_metinden_htmle_resim_etiketi_yerlestirir(self):
        txt_icerik = Mock()
        txt_icerik.GetValue.return_value = "Merhaba Mehmet Bey\n\n[Resim: Okul Bahçesi]\n\nİyi çalışmalar."
        txt_icerik.GetStyle = Mock(return_value=False)

        ekli_resimler = {
            "resim_1": {
                "bayt": b"\x89PNG\r\n\x1a\nfakebytes",
                "uzanti": "png",
                "alt": "Okul Bahçesi",
                "etiket": "[Resim: Okul Bahçesi]",
            }
        }

        html = self.composer.zengin_metinden_htmle_donustur(
            txt_icerik,
            imza="",
            baglantilar={},
            ekli_resimler=ekli_resimler,
        )

        self.assertIn('<img src="cid:resim_1" alt="Okul Bahçesi"', html)
        self.assertNotIn("[Resim: Okul Bahçesi]", html)

    def test_eposta_mesaji_olustur_ekli_resim_ve_cid_multipart_related(self):
        duz = "Merhaba [Resim: Okul Bahçesi]"
        html = '<!DOCTYPE html><html><body><p>Merhaba <img src="cid:resim_1" alt="Okul Bahçesi"></p></body></html>'
        ekli_resimler = {
            "resim_1": {
                "bayt": b"\x89PNG\r\n\x1a\nfakebytes",
                "uzanti": "png",
                "alt": "Okul Bahçesi",
                "etiket": "[Resim: Okul Bahçesi]",
            }
        }

        mesaj = self.smtp_client.eposta_mesaji_olustur(
            gonderen="gonderen@test.com",
            kime_basligi="alici@test.com",
            konu="Resimli E-posta",
            icerik=duz,
            ek_kayitlari=[],
            html_icerik=html,
            ekli_resimler=ekli_resimler,
        )

        self.assertTrue(mesaj.is_multipart())
        self.assertEqual(mesaj.get_content_type(), "multipart/alternative")

        # multipart/related gövdesini ve resim parçasını kontrol et
        parcalar = list(mesaj.walk())
        tipler = [p.get_content_type() for p in parcalar]
        self.assertIn("multipart/related", tipler)
        self.assertIn("image/png", tipler)

        # CID başlığını doğrula
        resim_parcasi = next(p for p in parcalar if p.get_content_type() == "image/png")
        self.assertEqual(resim_parcasi.get("Content-ID"), "<resim_1>")
        self.assertEqual(resim_parcasi.get_payload(decode=True), b"\x89PNG\r\n\x1a\nfakebytes")

    def test_panodan_resim_yapistir_akisi(self):
        import ast
        COMPOSE_WINDOW_PY = pathlib.Path(__file__).resolve().parents[1] / "addon" / "globalPlugins" / "mail" / "ui" / "compose_window.py"
        agac = ast.parse(COMPOSE_WINDOW_PY.read_text(encoding="utf-8"))
        sinif = next(d for d in agac.body if isinstance(d, ast.ClassDef) and d.name == "YeniPostaPenceresi")
        metot = next(d for d in sinif.body if isinstance(d, ast.FunctionDef) and d.name == "panodan_resim_yapistir")
        modul_agaci = ast.Module(body=[metot], type_ignores=[])
        ast.fix_missing_locations(modul_agaci)

        soylenenler = []
        def sahte_mesaj_soyle(mesaj, callback, ad=""):
            soylenenler.append(mesaj)
            if callable(callback):
                callback()

        sahte_dialog = Mock()
        sahte_dialog.ShowModal.return_value = 5100  # ID_OK
        sahte_dialog.sonuc_aciklama = "Logo"

        alan = {
            "_": lambda m: m,
            "wx": types.SimpleNamespace(ID_OK=5100),
            "panodan_resim_al": Mock(return_value=(b"png_bytes", "png", "Logo")),
            "ResimAciklamasiPenceresi": Mock(return_value=sahte_dialog),
            "mesaj_soyle_ve_sonra_calistir": sahte_mesaj_soyle,
            "hata_kaydet": Mock(),
        }
        exec(compile(modul_agaci, str(COMPOSE_WINDOW_PY), "exec"), alan)
        panodan_resim_yapistir = alan["panodan_resim_yapistir"]

        txt_icerik = Mock()
        txt_icerik.GetSelection.return_value = (0, 0)
        txt_icerik.GetInsertionPoint.return_value = 10

        pencere = types.SimpleNamespace(
            txt_icerik=txt_icerik,
            _ekli_resimler={},
            FindFocus=Mock(return_value=txt_icerik),
        )

        sonuc = panodan_resim_yapistir(pencere)
        self.assertTrue(sonuc)
        txt_icerik.WriteText.assert_called_once_with("[Resim: Logo]")
        self.assertIn("resim_1", pencere._ekli_resimler)
        self.assertEqual(pencere._ekli_resimler["resim_1"]["alt"], "Logo")
        self.assertIn("Resim eklendi: Logo", soylenenler[0])


if __name__ == "__main__":
    unittest.main()
