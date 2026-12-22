# -*- coding: utf-8 -*-
"""Bazı iletilerin ekleri alınamazsa kullanıcıya eksik kalındığı söylenmelidir."""

import ast
import pathlib
import tempfile
import types
import unittest
from unittest import mock

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
MESSAGE_ACTIONS_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "message_actions.py"


class MailHatasi(Exception):
    pass


def _cikar(alan):
    agac = ast.parse(MESSAGE_ACTIONS_PY.read_text(encoding="utf-8"))
    fonk = next(
        d for d in agac.body
        if isinstance(d, ast.FunctionDef) and d.name == "_ekleri_sunucudan_indir_ve_kaydet"
    )
    modul = ast.Module(body=[fonk], type_ignores=[])
    ast.fix_missing_locations(modul)
    ortam = dict(alan)
    exec(compile(modul, str(MESSAGE_ACTIONS_PY), "exec"), ortam)
    return ortam["_ekleri_sunucudan_indir_ve_kaydet"]


class TestKismiEkHatasi(unittest.TestCase):
    def _calistir(self, hatali_uidler):
        mesajlar = []

        class Imap:
            def select(self, klasor, readonly=True):
                return "OK", [b"1"]

            def uid(self, komut, uid, ayrinti):
                if uid in hatali_uidler:
                    raise OSError("bağlantı kesildi")
                return "OK", [(b"x", uid.encode())]

        class Baglanti:
            def __init__(self, ayarlar):
                pass

            def __enter__(self):
                return Imap()

            def __exit__(self, *a):
                return False

        ortam = {
            "_": lambda m: m,
            "os": __import__("os"),
            "ayarlari_yukle": lambda: {},
            "MailHatasi": MailHatasi,
            "ImapBaglantisi": Baglanti,
            "imap_ok_mu": lambda *a: None,
            "imap_eposta_boyutunu_denetle": lambda *a: None,
            "AZAMI_EPOSTA_ISLEME_BOYUTU": 10**6,
            "ham_mesaj_verisi_al": lambda veri: veri[0][1],
            "ham_eposta_boyutunu_denetle": lambda *a: None,
            "email": types.SimpleNamespace(message_from_bytes=lambda ham, policy=None: ham),
            "email_policy": types.SimpleNamespace(default=None),
            "mesaj_metni_ve_ekleri_cikar": lambda mesaj, ayrintili=False: ("", [("ek%s.txt" % mesaj.decode(), b"veri")], 0),
            "guvenli_dosya_adi": lambda ad, varsayilan="ek": ad,
            "benzersiz_yol": lambda klasor, ad: str(pathlib.Path(klasor) / ad),
            "hata_kaydet": mock.Mock(),
            "ui": types.SimpleNamespace(message=mesajlar.append),
            "guvenli_call_after": lambda pencere, fonk, *a: fonk(*a),
        }
        klasor = tempfile.mkdtemp()
        _cikar(ortam)(
            object(),
            {"id": "1", "klasor": "INBOX", "konusma_mi": True, "ids": ["1", "2", "3"]},
            klasor,
        )
        return mesajlar

    def test_hepsi_basariliysa_eski_mesaj_verilir(self):
        mesajlar = self._calistir(set())
        self.assertEqual(1, len(mesajlar))
        self.assertNotIn("alınamadı", mesajlar[0])
        self.assertIn("3 ek dosya kaydedildi", mesajlar[0])

    def test_bazi_iletiler_basarisizsa_kullanici_uyarilir(self):
        mesajlar = self._calistir({"2"})
        self.assertEqual(1, len(mesajlar))
        self.assertIn("2 ek dosya kaydedildi", mesajlar[0])
        self.assertIn("1 e-postanın ekleri alınamadı", mesajlar[0])


if __name__ == "__main__":
    unittest.main()
