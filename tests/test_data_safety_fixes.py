# -*- coding: utf-8 -*-
"""Veri güvenliği düzeltmeleri: ayar dosyası, kalıcı silme onayı, ek dosya adı."""

import ast
import builtins
import json
import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support.module_loader import load_mail_module, module  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
DELETE_ACTIONS_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "delete_actions.py"


class TestAyarDosyasiGeciciHata(unittest.TestCase):
    def _yukle(self):
        cm = load_mail_module("storage", stubs={"logHandler": module("logHandler", log=mock.Mock())})
        st = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        return st

    def test_gecici_okuma_hatasi_dosyayi_tasimaz(self):
        st = self._yukle()
        klasor = tempfile.mkdtemp()
        yol = os.path.join(klasor, "ayarlar.json")
        with open(yol, "w", encoding="utf-8") as f:
            json.dump({"eposta": "a@b.co"}, f)
        gercek_open = builtins.open

        def kilitli_open(p, *a, **k):
            if os.path.abspath(str(p)) == os.path.abspath(yol):
                raise PermissionError(13, "Sharing violation")
            return gercek_open(p, *a, **k)

        with mock.patch("builtins.open", kilitli_open):
            sonuc = st.guvenli_json_oku(yol, {})
        self.assertEqual({}, sonuc)
        self.assertTrue(os.path.exists(yol), "Geçici hata ayar dosyasını kenara taşımamalı.")
        self.assertEqual([], [x for x in os.listdir(klasor) if "bozuk" in x])
        # Kilit kalkınca ayarlar yeniden okunabilmeli.
        self.assertEqual({"eposta": "a@b.co"}, st.guvenli_json_oku(yol, {}))

    def test_gercekten_bozuk_json_yine_yedeklenir(self):
        st = self._yukle()
        klasor = tempfile.mkdtemp()
        yol = os.path.join(klasor, "ayarlar.json")
        with open(yol, "w", encoding="utf-8") as f:
            f.write("{bozuk")
        self.assertEqual({}, st.guvenli_json_oku(yol, {}))
        self.assertTrue(os.path.exists(yol + ".bozuk"))

    def _kilitli_open(self, yol):
        gercek_open = builtins.open

        def kilitli_open(p, *a, **k):
            if os.path.abspath(str(p)) == os.path.abspath(yol) and "r" in (a[0] if a else k.get("mode", "r")):
                raise PermissionError(13, "Sharing violation")
            return gercek_open(p, *a, **k)

        return kilitli_open

    def test_gecici_hata_sonrasi_guncelleme_dosyayi_ezmez(self):
        st = self._yukle()
        klasor = tempfile.mkdtemp()
        yol = os.path.join(klasor, "ayarlar.json")
        orijinal = {"eposta": "a@b.co", "sifre_dpapi": "GIZLI", "imza": "x"}
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(orijinal, f)

        # Okuma kilitliyken yapılan oku-değiştir-yaz işlemi boş veriyle
        # dosyanın üzerine yazmamalı; işlem başarısız sayılmalıdır.
        with mock.patch("builtins.open", self._kilitli_open(yol)):
            sonuc = st.guvenli_json_guncelle(yol, {}, lambda m: {**m, "mesaj_sayisi": 10})
        self.assertFalse(sonuc)
        with open(yol, encoding="utf-8") as f:
            self.assertEqual(orijinal, json.load(f))

    def test_kilit_kalkinca_guncelleme_calisir(self):
        st = self._yukle()
        klasor = tempfile.mkdtemp()
        yol = os.path.join(klasor, "ayarlar.json")
        with open(yol, "w", encoding="utf-8") as f:
            json.dump({"eposta": "a@b.co"}, f)
        self.assertTrue(st.guvenli_json_guncelle(yol, {}, lambda m: {**m, "mesaj_sayisi": 10}))
        with open(yol, encoding="utf-8") as f:
            self.assertEqual({"eposta": "a@b.co", "mesaj_sayisi": 10}, json.load(f))

    def test_dosya_yoksa_guncelleme_yeni_dosya_olusturur(self):
        st = self._yukle()
        yol = os.path.join(tempfile.mkdtemp(), "yeni.json")
        self.assertTrue(st.guvenli_json_guncelle(yol, {}, lambda m: {"a": 1}))
        with open(yol, encoding="utf-8") as f:
            self.assertEqual({"a": 1}, json.load(f))

    def test_yedekleyerek_yazma_kilitliyse_dosyayi_ezmez(self):
        st = self._yukle()
        klasor = tempfile.mkdtemp()
        yol = os.path.join(klasor, "ayarlar.json")
        orijinal = {"eposta": "a@b.co", "sifre_dpapi": "GIZLI"}
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(orijinal, f)
        with mock.patch("builtins.open", self._kilitli_open(yol)):
            sonuc = st.guvenli_json_yedekleyerek_yaz(yol, {"yeni": 1}, yol + ".yedek")
        self.assertFalse(sonuc)
        with open(yol, encoding="utf-8") as f:
            self.assertEqual(orijinal, json.load(f))


class TestRehberKilitliOkuma(unittest.TestCase):
    def _yukle(self, klasor):
        stubs = {
            "logHandler": module("logHandler", log=mock.Mock()),
            "globalVars": module("globalVars", appArgs=types.SimpleNamespace(configPath=klasor)),
        }
        cm = load_mail_module("contacts", stubs=stubs)
        contacts = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        return contacts

    def test_kilitli_okumada_kisi_ekleme_listeyi_ezmez(self):
        klasor = tempfile.mkdtemp()
        contacts = self._yukle(klasor)
        os.makedirs(os.path.dirname(contacts.KISILER_DOSYASI), exist_ok=True)
        eski = [{"ad": "Ali", "soyad": "Veli", "eposta": "ali@example.com"}]
        with open(contacts.KISILER_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(eski, f)
        gercek_open = builtins.open

        def kilitli(p, *a, **k):
            if os.path.abspath(str(p)) == os.path.abspath(contacts.KISILER_DOSYASI) and "r" in (a[0] if a else k.get("mode", "r")):
                raise PermissionError(13, "Sharing violation")
            return gercek_open(p, *a, **k)

        with mock.patch("builtins.open", kilitli):
            sonuc = contacts.kisi_ekle_veya_guncelle({"ad": "Ayşe", "soyad": "", "eposta": "ayse@example.com"})
        self.assertFalse(sonuc)
        with open(contacts.KISILER_DOSYASI, encoding="utf-8") as f:
            self.assertEqual(eski, json.load(f))

    def test_kilitli_okumada_kisi_silme_ve_rehbere_ekleme_ezmez(self):
        klasor = tempfile.mkdtemp()
        contacts = self._yukle(klasor)
        os.makedirs(os.path.dirname(contacts.REHBER_DOSYASI), exist_ok=True)
        with open(contacts.REHBER_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(["a@example.com", "b@example.com"], f)
        with open(contacts.KISILER_DOSYASI, "w", encoding="utf-8") as f:
            json.dump([{"ad": "X", "soyad": "", "eposta": "x@example.com"}], f)
        gercek_open = builtins.open

        def kilitli(p, *a, **k):
            if "r" in (a[0] if a else k.get("mode", "r")) and os.path.abspath(str(p)) in (
                os.path.abspath(contacts.REHBER_DOSYASI), os.path.abspath(contacts.KISILER_DOSYASI)
            ):
                raise PermissionError(13, "Sharing violation")
            return gercek_open(p, *a, **k)

        with mock.patch("builtins.open", kilitli):
            self.assertFalse(contacts.rehbere_ekle("yeni@example.com"))
            self.assertFalse(contacts.kisi_sil("x@example.com"))
        with open(contacts.REHBER_DOSYASI, encoding="utf-8") as f:
            self.assertEqual(["a@example.com", "b@example.com"], json.load(f))


def _fonksiyon_cikar(fonk_adi, global_alan):
    agac = ast.parse(DELETE_ACTIONS_PY.read_text(encoding="utf-8"))
    fonk = next(d for d in agac.body if isinstance(d, ast.FunctionDef) and d.name == fonk_adi)
    modul = ast.Module(body=[fonk], type_ignores=[])
    ast.fix_missing_locations(modul)
    alan = dict(global_alan)
    exec(compile(modul, str(DELETE_ACTIONS_PY), "exec"), alan)
    return alan[fonk_adi]


class TestKaliciSilmeOnayi(unittest.TestCase):
    def _hazirla(self, silme_onayi, kalici_onayi, kalici_sonuc=True):
        self.kalici_cagrildi = []

        def sahte_kalici(pencere, adet, klasor, konu=None):
            self.kalici_cagrildi.append((adet, klasor))
            return kalici_sonuc

        ortam = {
            "_": lambda m: m,
            "silme_onayi_ayari_yukle": lambda: silme_onayi,
            "kalici_silme_onayi_al": sahte_kalici,
            "taslak_silme_onayi_al": lambda *a: True,
            "konu_ifadesi": lambda k: k,
            "SilmeOnayiPenceresi": mock.Mock(side_effect=AssertionError("Normal pencere açılmamalı")),
            "wx": types.SimpleNamespace(ID_NO=1, ID_YES=2),
            "hata_kaydet": mock.Mock(),
            "silme_onayi_ayari_kaydet": mock.Mock(),
        }
        return _fonksiyon_cikar("silme_onayi_al", ortam)

    def _pencere(self, cop=False, taslak=False):
        return types.SimpleNamespace(
            taslak_klasoru_mu=lambda k: taslak,
            cop_klasoru_mu=lambda k: cop,
            spam_klasoru_mu=lambda k: False,
            tum_postalar_klasoru_mu=lambda k: False,
            liste=mock.Mock(),
        )

    def test_cop_kutusunda_normal_onay_kapali_olsa_da_kalici_onay_sorulur(self):
        fonk = self._hazirla(silme_onayi=False, kalici_onayi=True, kalici_sonuc=False)
        sonuc = fonk(self._pencere(cop=True), 3, "TRASH", "Konu")
        self.assertFalse(sonuc, "Kalıcı onay reddedilince silme yapılmamalı.")
        self.assertEqual([(3, "TRASH")], self.kalici_cagrildi)

    def test_cop_kutusunda_kalici_onay_verilirse_devam(self):
        fonk = self._hazirla(silme_onayi=False, kalici_onayi=True, kalici_sonuc=True)
        self.assertTrue(fonk(self._pencere(cop=True), 1, "TRASH", "Konu"))
        self.assertEqual(1, len(self.kalici_cagrildi))

    def test_normal_klasorde_onay_kapaliysa_sormaz(self):
        fonk = self._hazirla(silme_onayi=False, kalici_onayi=True)
        self.assertTrue(fonk(self._pencere(cop=False), 2, "INBOX", "Konu"))
        self.assertEqual([], self.kalici_cagrildi)


class TestDosyaAdiUzantisi(unittest.TestCase):
    def setUp(self):
        cm = load_mail_module("text_utils")
        self.tu = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def test_uzun_adda_uzanti_korunur(self):
        ad = ("Taranmis belge " * 8) + "Mehmet Aykurt 2026.pdf"
        sonuc = self.tu.guvenli_dosya_adi(ad)
        self.assertTrue(sonuc.endswith(".pdf"), sonuc)
        self.assertLessEqual(len(sonuc), 90)

    def test_kisa_ad_degismez(self):
        self.assertEqual("rapor.pdf", self.tu.guvenli_dosya_adi("rapor.pdf"))

    def test_uzantisiz_uzun_ad_kesilir(self):
        sonuc = self.tu.guvenli_dosya_adi("a" * 200)
        self.assertEqual(90, len(sonuc))

    def test_asiri_uzun_uzanti_tum_adi_yutmaz(self):
        sonuc = self.tu.guvenli_dosya_adi("ad." + "x" * 200)
        self.assertLessEqual(len(sonuc), 90)
        self.assertTrue(sonuc.startswith("ad"))

    def test_kesme_sonrasi_nokta_ve_bosluk_birakmaz(self):
        sonuc = self.tu.guvenli_dosya_adi(("a" * 85) + " ." + ("b" * 30) + ".txt")
        self.assertTrue(sonuc.endswith(".txt"))
        self.assertFalse(sonuc.split(".txt")[0].endswith((" ", ".")))


if __name__ == "__main__":
    unittest.main()
