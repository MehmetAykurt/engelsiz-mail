# -*- coding: utf-8 -*-
"""Çeviri servisi, ayarları ve yazım düzenleme özelliği birim testleri."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import types
import unittest
import urllib.error
from unittest import mock

from support import FakeWx, load_mail_module, nvda_module_stubs


class _SahteYanit:
    def __init__(self, veri):
        if isinstance(veri, (dict, list)):
            self._ham = json.dumps(veri).encode("utf-8")
        else:
            self._ham = str(veri).encode("utf-8")

    def read(self):
        return self._ham

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _temel_stublar():
    fake_wx = FakeWx()
    fake_wx.FONTSTYLE_NORMAL = 0
    fake_wx.FONTSTYLE_ITALIC = 1
    fake_wx.FONTWEIGHT_NORMAL = 0
    fake_wx.FONTWEIGHT_BOLD = 1
    fake_wx.Dialog = object
    stubs = {
        **nvda_module_stubs()[0],
        "wx": fake_wx,
    }
    return stubs


class TranslationServiceTests(unittest.TestCase):
    def test_dil_kodunu_duzenle_ve_nvda_dili(self):
        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            self.assertEqual(translation.dil_kodunu_duzenle("tr_TR"), "tr")
            self.assertEqual(translation.dil_kodunu_duzenle("en_US"), "en")
            self.assertEqual(translation.dil_kodunu_duzenle("uk_UA"), "uk")
            self.assertEqual(translation.dil_kodunu_duzenle("zh_CN"), "zh-CN")
            self.assertEqual(translation.dil_kodunu_duzenle("auto", otomatik_izin=True), "auto")
            self.assertEqual(translation.dil_kodunu_duzenle("auto", otomatik_izin=False, varsayilan="tr"), "tr")

            sahte_lh = types.ModuleType("languageHandler")
            sahte_lh.getLanguage = lambda: "uk_UA"
            with mock.patch.dict(sys.modules, {"languageHandler": sahte_lh}):
                self.assertEqual(translation.varsayilan_hedef_dil_kodu(), "uk")

    def test_metni_parcala_karakter_kaybetmez(self):
        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            metin = "\n\n".join(f"Paragraf {i}: " + ("merhaba dünya " * 25) for i in range(10))
            parcalar = translation.metni_parcala(metin, azami_uzunluk=500)
            self.assertGreater(len(parcalar), 1)
            self.assertTrue(all(len(p) <= 500 for p in parcalar))
            self.assertEqual("".join(parcalar), metin)

    def test_google_ile_cevir_basarili(self):
        sahte_yanit = [[["Merhaba dünya", "Hello world", None, None, 10]], None, "en"]
        yakalanan = []

        def sahte_urlopen(istek, timeout=None):
            yakalanan.append((istek.full_url, istek.data.decode("utf-8")))
            return _SahteYanit(sahte_yanit)

        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            with mock.patch("urllib.request.urlopen", side_effect=sahte_urlopen):
                sonuc = translation.google_ile_cevir("Hello world", kaynak_dil="auto", hedef_dil="tr")

        self.assertEqual(sonuc, "Merhaba dünya")
        self.assertEqual(len(yakalanan), 1)
        self.assertIn("sl=auto", yakalanan[0][0])
        self.assertIn("tl=tr", yakalanan[0][0])
        self.assertIn("q=Hello+world", yakalanan[0][1])

    def test_google_ile_cevir_bos_metin_hata_verir(self):
        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            with self.assertRaises(translation.MailHatasi):
                translation.google_ile_cevir("   ")

    def test_google_ile_cevir_429_hatasi(self):
        hata = urllib.error.HTTPError("https://example.com", 429, "Too Many Requests", {}, io.BytesIO(b""))
        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            with mock.patch("urllib.request.urlopen", side_effect=hata):
                with self.assertRaises(translation.MailHatasi) as ctx:
                    translation.google_ile_cevir("Hello", hedef_dil="tr")
            self.assertIn("kısıtlandı", str(ctx.exception))

    def test_gemini_ile_cevir_istem_ve_baslik_guvenligi(self):
        sahte_yanit = {
            "candidates": [
                {"content": {"parts": [{"text": "Hello, how are you?"}]}}
            ]
        }
        yakalanan = []

        def sahte_urlopen(istek, timeout=None):
            yakalanan.append((istek.full_url, dict(istek.header_items()), json.loads(istek.data.decode("utf-8"))))
            return _SahteYanit(sahte_yanit)

        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            with mock.patch("urllib.request.urlopen", side_effect=sahte_urlopen):
                sonuc = translation.gemini_ile_cevir(
                    "meraba naslsin",
                    api_anahtari="AIzaSyTestAnahtar123",
                    kaynak_dil="auto",
                    hedef_dil="en",
                )

        self.assertEqual(sonuc, "Hello, how are you?")
        self.assertEqual(len(yakalanan), 1)
        url, basliklar, govde = yakalanan[0]
        self.assertNotIn("AIzaSyTestAnahtar123", url)
        basliklar_kucuk = {k.lower(): v for k, v in basliklar.items()}
        self.assertEqual(basliklar_kucuk.get("x-goog-api-key"), "AIzaSyTestAnahtar123")
        istem_metni = govde["contents"][0]["parts"][0]["text"]
        self.assertIn("yazım yanlışlarını", istem_metni)
        self.assertIn("noktalama", istem_metni)
        self.assertIn("içeriğe ve anlama müdahale etmeden", istem_metni)

    def test_gemini_404_sonrasi_yedek_modele_gecer(self):
        hata_404 = urllib.error.HTTPError("https://example.com", 404, "Not Found", {}, io.BytesIO(b""))
        sahte_yanit = {
            "candidates": [{"content": {"parts": [{"text": "OK"}]}}]
        }
        cagrilar = []

        def sahte_urlopen(istek, timeout=None):
            cagrilar.append(istek.full_url)
            if len(cagrilar) == 1:
                raise hata_404
            return _SahteYanit(sahte_yanit)

        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            with mock.patch("urllib.request.urlopen", side_effect=sahte_urlopen):
                ok, mesaj = translation.gemini_baglantisini_test_et("AIzaSyTestAnahtar123")

        self.assertTrue(ok)
        self.assertIn("Bağlantı başarılı", mesaj)
        self.assertEqual(len(cagrilar), 2)

    def test_gemini_gecersiz_anahtar_hatasi(self):
        hata_401 = urllib.error.HTTPError("https://example.com", 401, "Unauthorized", {}, io.BytesIO(b"API_KEY_INVALID"))
        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            with mock.patch("urllib.request.urlopen", side_effect=hata_401):
                with self.assertRaises(translation.MailHatasi) as ctx:
                    translation.gemini_ile_cevir("Merhaba", api_anahtari="bozuk", hedef_dil="en")
            self.assertIn("geçersiz", str(ctx.exception).lower())

    def test_gemini_ile_duzenle_mailimi_duzenle(self):
        sahte_yanit = {
            "candidates": [
                {"content": {"parts": [{"text": "Merhaba, yarın saat 10.00'da görüşebilir miyiz?"}]}}
            ]
        }
        yakalanan = []

        def sahte_urlopen(istek, timeout=None):
            yakalanan.append(json.loads(istek.data.decode("utf-8")))
            return _SahteYanit(sahte_yanit)

        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            with mock.patch("urllib.request.urlopen", side_effect=sahte_urlopen):
                sonuc = translation.eposta_metnini_duzenle(
                    "meraba yarin saat 10 da gorusebilirmiyiz",
                    ayarlar={"gemini_api_anahtari": "AIzaSyTestAnahtar123"},
                )

        self.assertEqual(sonuc, "Merhaba, yarın saat 10.00'da görüşebilir miyiz?")
        istem = yakalanan[0]["contents"][0]["parts"][0]["text"]
        self.assertIn("dilini kesinlikle değiştirme", istem)
        self.assertIn("noktalama", istem)

    def test_mailimi_duzenle_anahtar_yoksa_hata_verir(self):
        with load_mail_module("translation", stubs=_temel_stublar()) as translation:
            with self.assertRaises(translation.MailHatasi) as ctx:
                translation.eposta_metnini_duzenle("Merhaba", ayarlar={"gemini_api_anahtari": ""})
            self.assertIn("Gemini API anahtarı", str(ctx.exception))


class TranslationConfigAndBackupTests(unittest.TestCase):
    def test_ceviri_ayarlari_kaydet_yukle_ve_yedekle(self):
        stubs = _temel_stublar()
        with load_mail_module("translation", stubs=stubs) as translation:
            stubs["mail.translation"] = translation
            with load_mail_module("config", stubs=stubs) as config:
                with load_mail_module("settings_backup", stubs=stubs) as settings_backup:
                    with tempfile.TemporaryDirectory() as gecici:
                        ayar_dosyasi = os.path.join(gecici, "ayarlar.json")
                        yedek_zip = os.path.join(gecici, "yedek.zip")
                        with (
                            mock.patch.object(config, "AYARLAR_DOSYASI", ayar_dosyasi),
                            mock.patch.object(settings_backup, "AYARLAR_DOSYASI", ayar_dosyasi),
                            mock.patch.object(config, "uygulama_sifresini_sifrele", side_effect=lambda s: "dpapi-v1:" + s),
                            mock.patch.object(config, "uygulama_sifresini_coz", side_effect=lambda s: s.replace("dpapi-v1:", "")),
                            mock.patch.object(settings_backup, "uygulama_sifresini_sifrele", side_effect=lambda s: "dpapi-v1:" + s),
                            mock.patch.object(settings_backup, "uygulama_sifresini_coz", side_effect=lambda s: s.replace("dpapi-v1:", "")),
                        ):
                            ok = config.ceviri_ayarlari_kaydet(
                                "auto", "en", translation.CEVIRI_TURU_GEMINI, gemini_api_anahtari="AIzaSyGizli123"
                            )
                            self.assertTrue(ok)
                            yuklenen = config.ceviri_ayarlari_yukle()
                            self.assertEqual(yuklenen["kaynak_dil"], "auto")
                            self.assertEqual(yuklenen["hedef_dil"], "en")
                            self.assertEqual(yuklenen["ceviri_turu"], translation.CEVIRI_TURU_GEMINI)
                            self.assertEqual(yuklenen["gemini_api_anahtari"], "AIzaSyGizli123")

                            with open(ayar_dosyasi, encoding="utf-8") as f:
                                ham = json.load(f)
                            self.assertNotIn(config.CEVIRI_GEMINI_API_DUZ_ALANI, ham)
                            self.assertEqual(ham[config.CEVIRI_GEMINI_API_DPAPI_ALANI], "dpapi-v1:AIzaSyGizli123")

                            settings_backup.ayarlari_disa_aktar(yedek_zip)
                            os.remove(ayar_dosyasi)
                            settings_backup.ayarlari_ice_aktar(yedek_zip)
                            geri_yuklenen = config.ceviri_ayarlari_yukle()
                            self.assertEqual(geri_yuklenen["gemini_api_anahtari"], "AIzaSyGizli123")
                            self.assertEqual(geri_yuklenen["hedef_dil"], "en")


    def test_translation_dialogs_gercek_bagimliliklarla_yuklenir(self):
        stubs = _temel_stublar()
        with (
            load_mail_module("translation", stubs=stubs) as tr_mod,
            load_mail_module("config", stubs=stubs) as cfg_mod,
            load_mail_module("ui_helpers", stubs=stubs) as uh_mod,
        ):
            stubs["mail.translation"] = tr_mod
            stubs["mail.config"] = cfg_mod
            stubs["mail.ui_helpers"] = uh_mod
            with load_mail_module("ui.translation_dialogs", stubs=stubs) as td_mod:
                self.assertTrue(hasattr(td_mod, "CeviriAyarlariDiyalogu"))
                self.assertTrue(hasattr(td_mod, "HedefDilSecimDiyalogu"))
                self.assertTrue(hasattr(td_mod, "CeviriSonucDiyalogu"))
                self.assertTrue(callable(td_mod.arka_planda_ceviri_baslat))
                self.assertTrue(callable(td_mod.arka_planda_duzenleme_baslat))


    def test_message_view_cevir_yontemleri_tanimli_ve_calisir(self):
        cagrilar = []
        stubs = _temel_stublar()
        stubs["mail.ui.translation_dialogs"] = types.SimpleNamespace(
            arka_planda_ceviri_baslat=lambda pencere, metin, **kw: cagrilar.append((metin, kw)),
        )
        stubs["mail.ui.compose_window"] = types.SimpleNamespace(YeniPostaPenceresi=object)
        with (
            load_mail_module("config", stubs=stubs) as cfg_mod,
            load_mail_module("ui_helpers", stubs=stubs) as uh_mod,
        ):
            stubs["mail.config"] = cfg_mod
            stubs["mail.ui_helpers"] = uh_mod
            with load_mail_module("ui.message_view", stubs=stubs) as mv_mod:
                sahte_pencere = types.SimpleNamespace(
                    web_gorunum=None,
                    _ham_icerik_metni="Hello from email body",
                    _ham_konu_metni="Test Subject",
                    txt_icerik=types.SimpleNamespace(
                        GetStringSelection=lambda: "Hello selected",
                        GetValue=lambda: "Hello from email body",
                    ),
                )
                sahte_pencere._aktif_icerik_denetimi = lambda: sahte_pencere.txt_icerik
                sahte_pencere._secili_metni_al = lambda: mv_mod.MesajOkumaPenceresi._secili_metni_al(sahte_pencere)

                mv_mod.MesajOkumaPenceresi.secili_metni_cevir(sahte_pencere)
                mv_mod.MesajOkumaPenceresi.epostanin_tamamini_cevir(sahte_pencere)

        self.assertEqual(len(cagrilar), 2)
        self.assertEqual(cagrilar[0][0], "Hello selected")
        self.assertIn("Test Subject", cagrilar[1][0])
        self.assertIn("Hello from email body", cagrilar[1][0])

    def test_compose_window_cevir_ve_mailimi_duzenle_calisir(self):
        ceviri_cagrilar = []
        duzenle_cagrilar = []
        stubs = _temel_stublar()
        stubs["mail.ui.translation_dialogs"] = types.SimpleNamespace(
            HedefDilSecimDiyalogu=object,
            arka_planda_ceviri_baslat=lambda pencere, metin, **kw: ceviri_cagrilar.append((metin, kw)),
            arka_planda_duzenleme_baslat=lambda pencere, metin, **kw: duzenle_cagrilar.append((metin, kw)),
        )
        stubs["mail.ui.contacts_window"] = types.SimpleNamespace(KisiSecPenceresi=object)
        stubs["mail.ui.link_dialog"] = types.SimpleNamespace(BaglantiEklePenceresi=object)
        stubs["mail.ui.image_dialog"] = types.SimpleNamespace(ResimAciklamasiPenceresi=object)
        stubs["mail.ui.table_dialog"] = types.SimpleNamespace(TabloEklePenceresi=object)
        with (
            load_mail_module("config", stubs=stubs) as cfg_mod,
            load_mail_module("ui_helpers", stubs=stubs) as uh_mod,
        ):
            stubs["mail.config"] = cfg_mod
            stubs["mail.ui_helpers"] = uh_mod
            with load_mail_module("ui.compose_window", stubs=stubs) as cw_mod:
                sahte_pencere = types.SimpleNamespace(
                    txt_icerik=types.SimpleNamespace(
                        GetSelection=lambda: (0, 6),
                        GetStringSelection=lambda: "meraba",
                        GetValue=lambda: "meraba dunya",
                        Replace=lambda a, b, s: None,
                        SetValue=lambda s: None,
                        SetInsertionPoint=lambda p: None,
                        SetFocus=lambda: None,
                    ),
                    _giden_hedef_dil_sec=lambda: "en",
                )
                cw_mod.YeniPostaPenceresi.secili_metni_cevir(sahte_pencere)
                cw_mod.YeniPostaPenceresi.tum_metni_cevir(sahte_pencere)
                cw_mod.YeniPostaPenceresi.mailimi_duzenle(sahte_pencere)

        self.assertEqual([c[0] for c in ceviri_cagrilar], ["meraba", "meraba dunya"])
        self.assertEqual([d[0] for d in duzenle_cagrilar], ["meraba"])


    def test_ceviri_ve_duzenleme_bildirimleri_mesaj_merkezinden_gecer(self):
        mc_cagrilar = []
        calistirilan_gorevler = []
        stubs = _temel_stublar()
        stubs["mail.message_center"] = types.SimpleNamespace(
            mesaj_soyle_ve_sonra_calistir=lambda mesaj, cb, **kw: (
                mc_cagrilar.append((mesaj, kw.get("ad"))),
                cb(),
            )
        )
        with (
            load_mail_module("translation", stubs=stubs) as tr_mod,
            load_mail_module("config", stubs=stubs) as cfg_mod,
            load_mail_module("ui_helpers", stubs=stubs) as uh_mod,
        ):
            stubs["mail.translation"] = tr_mod
            stubs["mail.config"] = cfg_mod
            stubs["mail.ui_helpers"] = uh_mod
            with load_mail_module("ui.translation_dialogs", stubs=stubs) as td_mod:
                with mock.patch.object(td_mod, "arka_planda_calistir", side_effect=lambda fn, *a: calistirilan_gorevler.append(fn)):
                    sahte_pencere = types.SimpleNamespace()
                    td_mod.arka_planda_ceviri_baslat(sahte_pencere, "Hello world")
                    td_mod.arka_planda_duzenleme_baslat(sahte_pencere, "meraba dunya")

        self.assertEqual(len(mc_cagrilar), 2)
        self.assertEqual(mc_cagrilar[0][0], "Çeviri hizmeti başlatılıyor, lütfen bekleyiniz.")
        self.assertEqual(mc_cagrilar[1][0], "Yazım ve noktalama düzenlemesi başlatılıyor, lütfen bekleyiniz.")
        self.assertEqual(len(calistirilan_gorevler), 2)

    def test_ceviri_ayarlari_kaydedildi_mesaj_merkezinden_sonra_kapanir(self):
        olaylar = []
        bekleyen_cb = []
        stubs = _temel_stublar()
        stubs["mail.message_center"] = types.SimpleNamespace(
            mesaj_soyle_ve_sonra_calistir=lambda mesaj, cb, **kw: (
                olaylar.append(("mesaj", mesaj)),
                bekleyen_cb.append(cb),
            )
        )
        with (
            load_mail_module("translation", stubs=stubs) as tr_mod,
            load_mail_module("config", stubs=stubs) as cfg_mod,
            load_mail_module("ui_helpers", stubs=stubs) as uh_mod,
        ):
            stubs["mail.translation"] = tr_mod
            stubs["mail.config"] = cfg_mod
            stubs["mail.ui_helpers"] = uh_mod
            with load_mail_module("ui.translation_dialogs", stubs=stubs) as td_mod:
                with mock.patch.object(td_mod, "ceviri_ayarlari_kaydet", return_value=True):
                    sahte_dlg = types.SimpleNamespace(
                        _kaynak_kodlari=["auto"],
                        _hedef_kodlari=["tr"],
                        _tur_kodlari=["google", "gemini"],
                        chc_kaynak=types.SimpleNamespace(GetSelection=lambda: 0),
                        chc_hedef=types.SimpleNamespace(GetSelection=lambda: 0),
                        chc_tur=types.SimpleNamespace(GetSelection=lambda: 0),
                        txt_api=types.SimpleNamespace(GetValue=lambda: ""),
                        btn_tamam=types.SimpleNamespace(Enable=lambda v: None),
                        btn_iptal=types.SimpleNamespace(Enable=lambda v: None),
                        EndModal=lambda kod: olaylar.append(("kapat", kod)),
                    )
                    sahte_dlg._secili_tur = lambda: "google"
                    td_mod.CeviriAyarlariDiyalogu._tamam_tiklandi(sahte_dlg)

        self.assertEqual(olaylar, [("mesaj", "Çeviri ayarları kaydedildi.")])
        self.assertEqual(len(bekleyen_cb), 1)
        bekleyen_cb[0]()
        self.assertEqual(olaylar[-1][0], "kapat")


if __name__ == "__main__":
    unittest.main()
