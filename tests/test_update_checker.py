# -*- coding: utf-8 -*-
"""Manuel güncelleme denetimi, doğrudan indirme ve kurulum diyalogu birim testleri."""

from __future__ import annotations

import ast
import hashlib
import io
import json
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

from support import FakeWx, load_mail_module, nvda_module_stubs


class _SahteYanit:
    def __init__(self, veri, url="", headers=None):
        if isinstance(veri, (bytes, bytearray)):
            self._ham = bytes(veri)
        elif isinstance(veri, (dict, list)):
            self._ham = json.dumps(veri, ensure_ascii=False).encode("utf-8")
        else:
            self._ham = str(veri).encode("utf-8")
        self._akisi = io.BytesIO(self._ham)
        self._url = url
        self.headers = headers or {}

    def read(self, boyut=-1):
        return self._akisi.read(boyut)

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _temel_stublar():
    fake_wx = FakeWx()
    fake_wx.Dialog = object
    fake_wx.OK = 1
    fake_wx.ICON_INFORMATION = 2
    fake_wx.ICON_ERROR = 4
    fake_wx.ID_OK = 5100
    fake_wx.ID_CANCEL = 5101
    fake_wx.ID_YES = 5103
    fake_wx.ID_NO = 5104
    fake_wx.MessageBox = mock.Mock()
    stubs = {
        **nvda_module_stubs()[0],
        "wx": fake_wx,
    }
    return fake_wx, stubs


class TestUpdateChecker(unittest.TestCase):
    def test_surum_parcala_gecerli_ve_gecersiz(self):
        _wx, stubs = _temel_stublar()
        with load_mail_module("update_checker", stubs=stubs) as mod:
            self.assertEqual(mod.surum_parcala("2026.12.20"), (2026, 12, 20))
            self.assertEqual(mod.surum_parcala("v2026.12.21"), (2026, 12, 21))
            self.assertEqual(mod.surum_parcala("  V2026.12.20.1  "), (2026, 12, 20, 1))
            self.assertEqual(mod.surum_parcala(""), ())
            self.assertEqual(mod.surum_parcala("gecersiz"), ())
            self.assertEqual(mod.surum_parcala(None), ())

    def test_yeni_surum_var_mi(self):
        _wx, stubs = _temel_stublar()
        with load_mail_module("update_checker", stubs=stubs) as mod:
            self.assertTrue(mod.yeni_surum_var_mi("2026.12.20", "2026.12.21"))
            self.assertTrue(mod.yeni_surum_var_mi("2026.12.20", "2026.12.20.1"))
            self.assertTrue(mod.yeni_surum_var_mi("2026.12.20", "2027.01.01"))
            self.assertFalse(mod.yeni_surum_var_mi("2026.12.20", "2026.12.20"))
            self.assertFalse(mod.yeni_surum_var_mi("2026.12.20", "2026.12.20.0"))
            self.assertFalse(mod.yeni_surum_var_mi("2026.12.20", "2026.12.19"))
            self.assertFalse(mod.yeni_surum_var_mi("2026.12.20", "gecersiz"))

    def test_guvenli_indirme_baglantisi_mi(self):
        _wx, stubs = _temel_stublar()
        with load_mail_module("update_checker", stubs=stubs) as mod:
            self.assertTrue(
                mod.guvenli_indirme_baglantisi_mi(
                    "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/2026.12.21/engelsiz-mail-2026.12.21.nvda-addon"
                )
            )
            self.assertFalse(mod.guvenli_indirme_baglantisi_mi("http://example.com/a.nvda-addon"))
            self.assertFalse(mod.guvenli_indirme_baglantisi_mi("file:///C:/test.nvda-addon"))
            self.assertFalse(mod.guvenli_indirme_baglantisi_mi("javascript:alert(1)"))
            self.assertFalse(mod.guvenli_indirme_baglantisi_mi(""))
            self.assertFalse(mod.guvenli_indirme_baglantisi_mi("https://"))

    def test_indirme_dosya_adini_al(self):
        _wx, stubs = _temel_stublar()
        with load_mail_module("update_checker", stubs=stubs) as mod:
            self.assertEqual(
                mod.indirme_dosya_adini_al(
                    "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/2026.12.21/engelsiz-mail-2026.12.21.nvda-addon"
                ),
                "engelsiz-mail-2026.12.21.nvda-addon",
            )
            with self.assertRaises(mod.MailHatasi):
                mod.indirme_dosya_adini_al("https://example.com/setup.exe")
            with self.assertRaises(mod.MailHatasi):
                mod.indirme_dosya_adini_al("https://example.com/")

    def test_guncelleme_bilgisini_getir_yeni_surum_var(self):
        _wx, stubs = _temel_stublar()
        veri = {
            "surum": "2026.12.21",
            "link": "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/2026.12.21/engelsiz-mail-2026.12.21.nvda-addon",
            "sha256": "abc123",
            "aciklama": "Hata düzeltmeleri ve yeni özellikler.",
        }
        with load_mail_module("update_checker", stubs=stubs) as mod:
            sonuc = mod.guncelleme_bilgisini_getir(
                mevcut_surum="2026.12.20",
                acici=lambda req, timeout=15: _SahteYanit(veri),
            )
            self.assertTrue(sonuc["guncelleme_var"])
            self.assertEqual(sonuc["mevcut_surum"], "2026.12.20")
            self.assertEqual(sonuc["yeni_surum"], "2026.12.21")
            self.assertEqual(sonuc["link"], veri["link"])
            self.assertEqual(sonuc["aciklama"], veri["aciklama"])

    def test_guncelleme_bilgisini_getir_guncel(self):
        _wx, stubs = _temel_stublar()
        veri = {
            "surum": "2026.12.20",
            "link": "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/v2026.12.20/engelsiz-mail-2026.12.20.nvda-addon",
            "sha256": "abc123",
            "aciklama": "Güncel sürüm.",
        }
        with load_mail_module("update_checker", stubs=stubs) as mod:
            sonuc = mod.guncelleme_bilgisini_getir(
                mevcut_surum="2026.12.20",
                acici=lambda req, timeout=15: _SahteYanit(veri),
            )
            self.assertFalse(sonuc["guncelleme_var"])
            self.assertEqual(sonuc["yeni_surum"], "2026.12.20")

    def test_guncelleme_bilgisini_getir_guvensiz_link_hatasi(self):
        _wx, stubs = _temel_stublar()
        veri = {
            "surum": "2026.12.21",
            "link": "http://example.com/paket.nvda-addon",
            "aciklama": "Yeni sürüm.",
        }
        with load_mail_module("update_checker", stubs=stubs) as mod:
            with self.assertRaises(mod.MailHatasi):
                mod.guncelleme_bilgisini_getir(
                    mevcut_surum="2026.12.20",
                    acici=lambda req, timeout=15: _SahteYanit(veri),
                )

    def test_guncelleme_bilgisini_getir_gecersiz_json_ve_ag_hatasi(self):
        _wx, stubs = _temel_stublar()
        with load_mail_module("update_checker", stubs=stubs) as mod:
            with self.assertRaises(mod.MailHatasi):
                mod.guncelleme_bilgisini_getir(
                    mevcut_surum="2026.12.20",
                    acici=lambda req, timeout=15: _SahteYanit("bu json degil"),
                )

            def _ag_hatasi(req, timeout=15):
                raise urllib.error.URLError("bağlantı yok")

            with self.assertRaises(mod.MailHatasi):
                mod.guncelleme_bilgisini_getir(
                    mevcut_surum="2026.12.20",
                    acici=_ag_hatasi,
                )

    def test_guncelleme_paketini_indir_basarili_ve_sha256_eslesir(self):
        _wx, stubs = _temel_stublar()
        icerik = b"PK\x03\x04sahte-eklenti-paketi-icerigi"
        beklenen_sha = hashlib.sha256(icerik).hexdigest()
        url = "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/2026.12.21/engelsiz-mail-2026.12.21.nvda-addon"

        with tempfile.TemporaryDirectory() as gecici_klasor:
            with load_mail_module("update_checker", stubs=stubs) as mod:
                dosya_yolu = mod.guncelleme_paketini_indir(
                    url,
                    beklenen_sha256=beklenen_sha,
                    hedef_klasor=gecici_klasor,
                    acici=lambda req, timeout=60: _SahteYanit(icerik, url=url),
                )
            self.assertTrue(os.path.isfile(dosya_yolu))
            self.assertEqual(
                os.path.basename(dosya_yolu),
                "engelsiz-mail-2026.12.21.nvda-addon",
            )
            with open(dosya_yolu, "rb") as f:
                self.assertEqual(f.read(), icerik)

    def test_guncelleme_paketini_indir_sha256_uyusmazsa_hata_verir_ve_temizler(self):
        _wx, stubs = _temel_stublar()
        icerik = b"PK\x03\x04bozuk-paket"
        yanlis_sha = "0" * 64
        url = "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/2026.12.21/engelsiz-mail-2026.12.21.nvda-addon"

        with tempfile.TemporaryDirectory() as gecici_klasor:
            with load_mail_module("update_checker", stubs=stubs) as mod:
                with self.assertRaises(mod.MailHatasi):
                    mod.guncelleme_paketini_indir(
                        url,
                        beklenen_sha256=yanlis_sha,
                        hedef_klasor=gecici_klasor,
                        acici=lambda req, timeout=60: _SahteYanit(icerik, url=url),
                    )
            self.assertEqual(os.listdir(gecici_klasor), [])

    def test_guncelleme_paketini_indir_bos_dosya_ve_guvensiz_yonlendirme(self):
        _wx, stubs = _temel_stublar()
        url = "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/2026.12.21/engelsiz-mail-2026.12.21.nvda-addon"
        with tempfile.TemporaryDirectory() as gecici_klasor:
            with load_mail_module("update_checker", stubs=stubs) as mod:
                with self.assertRaises(mod.MailHatasi):
                    mod.guncelleme_paketini_indir(
                        url,
                        hedef_klasor=gecici_klasor,
                        acici=lambda req, timeout=60: _SahteYanit(b"", url=url),
                    )
                with self.assertRaises(mod.MailHatasi):
                    mod.guncelleme_paketini_indir(
                        url,
                        hedef_klasor=gecici_klasor,
                        acici=lambda req, timeout=60: _SahteYanit(
                            b"veri", url="http://insecure.example/a.nvda-addon"
                        ),
                    )
            self.assertEqual(os.listdir(gecici_klasor), [])


class TestUpdateDialogVeAkis(unittest.TestCase):
    def test_guncelleme_ozet_metni_olustur(self):
        _wx, stubs = _temel_stublar()
        with load_mail_module("ui.update_dialog", stubs=stubs) as mod:
            metin = mod.guncelleme_ozet_metni_olustur(
                {
                    "mevcut_surum": "2026.12.20",
                    "yeni_surum": "2026.12.21",
                    "aciklama": "Çeviri iyileştirmesi.",
                }
            )
            self.assertIn("2026.12.20", metin)
            self.assertIn("2026.12.21", metin)
            self.assertIn("Çeviri iyileştirmesi.", metin)

    def _indir_senaryosu_calistir(self, secim):
        fake_wx, stubs = _temel_stublar()
        mesajlar = []
        indirme_yolu = r"C:\Users\Test\Downloads\engelsiz-mail-2026.12.21.nvda-addon"

        def _sahte_mesaj_soyle_ve_calistir(mesaj, fonksiyon, ad=""):
            mesajlar.append(mesaj)
            fonksiyon()

        class _SahteTamamlandiDiyalogu:
            def __init__(self, parent, dosya_yolu):
                self.dosya_yolu = dosya_yolu
                self.secim = secim

        with load_mail_module("ui.update_dialog", stubs=stubs) as mod:
            ornek = object.__new__(mod.GuncellemeSonucDiyalogu)
            ornek._link = "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/2026.12.21/engelsiz-mail-2026.12.21.nvda-addon"
            ornek._sha256 = "a" * 64
            ornek._indirme_suruyor = False
            ornek.btn_indir = mock.Mock()
            ornek.EndModal = mock.Mock()

            with mock.patch.object(mod, "mesaj_soyle_ve_sonra_calistir", side_effect=_sahte_mesaj_soyle_ve_calistir), \
                 mock.patch.object(mod, "arka_planda_calistir", side_effect=lambda fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "arka_plan_gorev_jetonu_olustur", return_value="jeton"), \
                 mock.patch.object(mod, "gorev_icin_guvenli_call_after", side_effect=lambda j, fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "guncelleme_paketini_indir", return_value=indirme_yolu) as indir_mock, \
                 mock.patch.object(mod, "GuncellemeIndirmeTamamlandiDiyalogu", _SahteTamamlandiDiyalogu), \
                 mock.patch.object(mod, "guvenli_modal_goster"), \
                 mock.patch.object(mod, "indirilen_eklentiyi_kur") as kur_mock, \
                 mock.patch.object(mod, "indirilen_dosyayi_klasorde_goster") as klasor_mock:
                ornek._indir_tiklandi()

        return fake_wx, mesajlar, indir_mock, kur_mock, klasor_mock, ornek, indirme_yolu

    def test_indir_tiklandi_evet_kurulumu_baslatir_ve_tarayici_demez(self):
        fake_wx, mesajlar, indir_mock, kur_mock, klasor_mock, ornek, yol = (
            self._indir_senaryosu_calistir("kur")
        )
        self.assertEqual(mesajlar, ["Eklenti indiriliyor."])
        self.assertNotIn("tarayıcı", mesajlar[0].lower())
        indir_mock.assert_called_once()
        kur_mock.assert_called_once_with(yol)
        klasor_mock.assert_not_called()
        ornek.EndModal.assert_called_once_with(fake_wx.ID_OK)

    def test_indir_tiklandi_klasoru_ac_secenegi_klasoru_acar(self):
        fake_wx, mesajlar, _indir, kur_mock, klasor_mock, ornek, yol = (
            self._indir_senaryosu_calistir("klasor")
        )
        self.assertEqual(mesajlar, ["Eklenti indiriliyor."])
        kur_mock.assert_not_called()
        klasor_mock.assert_called_once_with(yol)
        ornek.EndModal.assert_called_once_with(fake_wx.ID_OK)

    def test_indir_tiklandi_hayir_pencereyi_kapatir(self):
        fake_wx, mesajlar, _indir, kur_mock, klasor_mock, ornek, _yol = (
            self._indir_senaryosu_calistir("kapat")
        )
        self.assertEqual(mesajlar, ["Eklenti indiriliyor."])
        kur_mock.assert_not_called()
        klasor_mock.assert_not_called()
        ornek.EndModal.assert_called_once_with(fake_wx.ID_CANCEL)

    def test_indir_tiklandi_hata_durumunda_dugmeyi_acar_ve_uyarir(self):
        fake_wx, stubs = _temel_stublar()
        with load_mail_module("ui.update_dialog", stubs=stubs) as mod:
            ornek = object.__new__(mod.GuncellemeSonucDiyalogu)
            ornek._link = "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/2026.12.21/engelsiz-mail-2026.12.21.nvda-addon"
            ornek._sha256 = ""
            ornek._indirme_suruyor = False
            ornek.btn_indir = mock.Mock()
            ornek.EndModal = mock.Mock()

            with mock.patch.object(mod, "mesaj_soyle_ve_sonra_calistir", side_effect=lambda m, fn, ad="": fn()), \
                 mock.patch.object(mod, "arka_planda_calistir", side_effect=lambda fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "arka_plan_gorev_jetonu_olustur", return_value="jeton"), \
                 mock.patch.object(mod, "gorev_icin_guvenli_call_after", side_effect=lambda j, fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "guncelleme_paketini_indir", side_effect=mod.MailHatasi("İndirme başarısız")):
                ornek._indir_tiklandi()

        ornek.btn_indir.Disable.assert_called_once()
        ornek.btn_indir.Enable.assert_called_once()
        self.assertFalse(ornek._indirme_suruyor)
        fake_wx.MessageBox.assert_called_once()

    def test_arka_planda_guncelleme_denetle_mesaj_merkezinden_gecer_ve_diyalog_acar(self):
        _wx, stubs = _temel_stublar()
        pencere = object()
        mesajlar = []
        diyalog_cagrildi = []

        def _sahte_mesaj_soyle_ve_calistir(mesaj, fonksiyon, ad=""):
            mesajlar.append(mesaj)
            fonksiyon()

        sonuc_verisi = {
            "guncelleme_var": True,
            "mevcut_surum": "2026.12.20",
            "yeni_surum": "2026.12.21",
            "link": "https://github.com/MehmetAykurt/engelsiz-mail/releases/download/2026.12.21/engelsiz-mail-2026.12.21.nvda-addon",
            "aciklama": "Yeni özellik.",
        }

        with load_mail_module("ui.update_dialog", stubs=stubs) as mod:
            with mock.patch.object(mod, "mesaj_soyle_ve_sonra_calistir", side_effect=_sahte_mesaj_soyle_ve_calistir), \
                 mock.patch.object(mod, "arka_planda_calistir", side_effect=lambda fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "arka_plan_gorev_jetonu_olustur", return_value="jeton"), \
                 mock.patch.object(mod, "gorev_icin_guvenli_call_after", side_effect=lambda j, fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "guncelleme_bilgisini_getir", return_value=sonuc_verisi), \
                 mock.patch.object(mod, "GuncellemeSonucDiyalogu", side_effect=lambda p, s: diyalog_cagrildi.append(s) or "diyalog"), \
                 mock.patch.object(mod, "guvenli_modal_goster") as modal_mock:
                mod.arka_planda_guncelleme_denetle(pencere)

        self.assertEqual(len(mesajlar), 1)
        self.assertIn("Güncelleme kontrolü yapılıyor", mesajlar[0])
        self.assertEqual(diyalog_cagrildi, [sonuc_verisi])
        modal_mock.assert_called_once()

    def test_arka_planda_guncelleme_denetle_guncel_durumu(self):
        fake_wx, stubs = _temel_stublar()
        pencere = object()
        sonuc_verisi = {
            "guncelleme_var": False,
            "mevcut_surum": "2026.12.20",
            "yeni_surum": "2026.12.20",
            "link": "",
            "aciklama": "",
        }
        with load_mail_module("ui.update_dialog", stubs=stubs) as mod:
            with mock.patch.object(mod, "mesaj_soyle_ve_sonra_calistir", side_effect=lambda m, fn, ad="": fn()), \
                 mock.patch.object(mod, "arka_planda_calistir", side_effect=lambda fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "arka_plan_gorev_jetonu_olustur", return_value="jeton"), \
                 mock.patch.object(mod, "gorev_icin_guvenli_call_after", side_effect=lambda j, fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "guncelleme_bilgisini_getir", return_value=sonuc_verisi), \
                 mock.patch.object(mod.ui, "message") as mesaj_mock:
                mod.arka_planda_guncelleme_denetle(pencere)

        mesaj_mock.assert_called_once()
        fake_wx.MessageBox.assert_called_once()

    def test_arka_planda_guncelleme_denetle_hata_durumu(self):
        fake_wx, stubs = _temel_stublar()
        pencere = object()
        with load_mail_module("ui.update_dialog", stubs=stubs) as mod:
            with mock.patch.object(mod, "mesaj_soyle_ve_sonra_calistir", side_effect=lambda m, fn, ad="": fn()), \
                 mock.patch.object(mod, "arka_planda_calistir", side_effect=lambda fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "arka_plan_gorev_jetonu_olustur", return_value="jeton"), \
                 mock.patch.object(mod, "gorev_icin_guvenli_call_after", side_effect=lambda j, fn, *a, **kw: fn(*a, **kw)), \
                 mock.patch.object(mod, "guncelleme_bilgisini_getir", side_effect=mod.MailHatasi("Bağlantı yok")):
                mod.arka_planda_guncelleme_denetle(pencere)

        fake_wx.MessageBox.assert_called_once()


class TestMainWindowYardimMenusuEntegrasyonu(unittest.TestCase):
    def test_yardim_menusunde_guncelleme_denetimi_bagli(self):
        yol = os.path.join(
            os.path.dirname(__file__),
            "..",
            "addon",
            "globalPlugins",
            "mail",
            "ui",
            "main_window.py",
        )
        with open(yol, "r", encoding="utf-8") as f:
            kaynak = f.read()
        ast.parse(kaynak)
        self.assertIn("arka_planda_guncelleme_denetle", kaynak)
        self.assertIn("id_guncelleme_denetle", kaynak)
        self.assertIn("def guncellemeleri_denetle", kaynak)


if __name__ == "__main__":
    unittest.main()
