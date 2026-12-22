# -*- coding: utf-8 -*-
"""Taslağa kaydedilen HTML e-postanın satır içi resimleri kaybolmamalıdır."""

import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support import load_mail_module, module  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPOSE_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "compose_window.py"

LOGGER = module(
    "mail.logger",
    hata_kaydet=lambda *a, **k: None,
    uyari_kaydet=lambda *a, **k: None,
)
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 16
HTML = '<p>Merhaba</p><img src="cid:resim1">'
RESIMLER = {"resim1": {"bayt": PNG, "uzanti": "png"}}


class TestTaslakMesajiResimIcerir(unittest.TestCase):
    def test_taslak_mesajinda_cid_resmi_eklenir(self):
        with load_mail_module("smtp_client", stubs={"mail.logger": LOGGER}) as smtp:
            mesaj = smtp.eposta_mesaji_olustur(
                "g@example.com", "a@example.com", "K", "Merhaba", [],
                taslak=True, html_icerik=HTML, ekli_resimler=RESIMLER,
            )
        resimler = [p for p in mesaj.walk() if p.get_content_type() == "image/png"]
        self.assertEqual(1, len(resimler))
        self.assertEqual("<resim1>", resimler[0]["Content-ID"])
        self.assertEqual(PNG, resimler[0].get_payload(decode=True))


class TestTaslakHizmetiResimleriIletir(unittest.TestCase):
    def _yukle(self, olusturucu):
        class SahteImap:
            def append(self, klasor, bayrak, tarih, ham):
                return "OK", [b"ok"]

        class SahteBaglanti:
            def __init__(self, ayarlar):
                pass

            def __enter__(self):
                return SahteImap()

            def __exit__(self, *a):
                return False

        return load_mail_module(
            "draft_service",
            stubs={
                "mail.logger": LOGGER,
                "mail.smtp_client": module("mail.smtp_client", eposta_mesaji_olustur=olusturucu),
                "mail.imap_client": module("mail.imap_client", ImapBaglantisi=SahteBaglanti),
            },
        )

    def test_ekli_resimler_mesaj_olusturucuya_gecer(self):
        from email.message import EmailMessage

        mesaj = EmailMessage()
        mesaj["Message-ID"] = "<x@example.com>"
        mesaj.set_content("x")
        olusturucu = mock.Mock(return_value=mesaj)
        with self._yukle(olusturucu) as ds:
            sonuc = ds.taslagi_sunucuya_kaydet(
                "a@example.com", "", "", "K", "Merhaba", [],
                ayarlar={"eposta": "g@example.com", "sifre": "s"},
                html_icerik=HTML, ekli_resimler=RESIMLER,
            )
        self.assertTrue(sonuc)
        self.assertEqual(RESIMLER, olusturucu.call_args.kwargs.get("ekli_resimler"))


class TestPencereTaslakVerisi(unittest.TestCase):
    def setUp(self):
        self.kaynak = COMPOSE_PY.read_text(encoding="utf-8")

    def test_taslak_verisi_resimleri_icerir(self):
        self.assertIn('"ekli_resimler": dict(ekli_resimler)', self.kaynak)

    def test_iki_kaydetme_yolu_da_resimleri_gecirir(self):
        self.assertEqual(2, self.kaynak.count('ekli_resimler=veri.get("ekli_resimler")'))


if __name__ == "__main__":
    unittest.main()
