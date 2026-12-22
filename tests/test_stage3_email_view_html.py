# -*- coding: utf-8 -*-
"""Aşama 3: E-posta okuma penceresinde HTML desteği ve F7 geçiş testleri."""

import ast
import pathlib
import types
import unittest
from unittest.mock import Mock, patch

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
MESSAGE_VIEW_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "message_view.py"
MESSAGE_ACTIONS_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "message_actions.py"


def _metot_cikar(dosya_yolu, sinif_adi, metot_adi, global_alan):
    agac = ast.parse(dosya_yolu.read_text(encoding="utf-8"))
    sinif = next(
        dugum for dugum in agac.body
        if isinstance(dugum, ast.ClassDef) and dugum.name == sinif_adi
    )
    metot = next(
        dugum for dugum in sinif.body
        if isinstance(dugum, ast.FunctionDef) and dugum.name == metot_adi
    )
    modul_agaci = ast.Module(body=[metot], type_ignores=[])
    ast.fix_missing_locations(modul_agaci)
    alan = dict(global_alan)
    exec(compile(modul_agaci, str(dosya_yolu), "exec"), alan)
    return alan[metot_adi]


class TestMessageActionsHtmlAktarimi(unittest.TestCase):
    """message_actions.py dosyasının MesajOkumaPenceresi'ne html_icerik iletip iletmediğini test eder."""

    def setUp(self):
        self.kaynak = MESSAGE_ACTIONS_PY.read_text(encoding="utf-8")

    def test_onbellekten_okumada_html_icerik_aktariliyor(self):
        self.assertIn('"html_icerik": str(onbellek.get("html_text", "") or "")', self.kaynak)

    def test_konusma_okumada_html_icerik_birlestiriliyor(self):
        self.assertIn('"html_icerik":', self.kaynak)
        self.assertIn(".join(html_bolumler) if html_bolumler else", self.kaynak)


class TestMessageViewKaynakKodYapisi(unittest.TestCase):
    """message_view.py dosyasındaki HTML entegrasyonu kaynak kod denetimleri."""

    def setUp(self):
        self.kaynak = MESSAGE_VIEW_PY.read_text(encoding="utf-8")

    def test_wx_html2_ve_bayrak_tanimli(self):
        self.assertIn("import wx.html2", self.kaynak)
        self.assertIn("HTML_DESTEKLENIYOR = True", self.kaynak)

    def test_html_icerik_parametreleri_alani(self):
        self.assertIn('self.html_icerik = html_guvenli_hale_getir(mesaj_verisi.get("html_icerik"), uzak_icerik=self._icerigi_oldugu_gibi).strip()', self.kaynak)
        self.assertIn("self.html_var = bool(self.html_icerik)", self.kaynak)

    def test_tam_html_yapisi_standart_ve_erisebilir(self):
        self.assertIn('<!DOCTYPE html>', self.kaynak)
        self.assertIn('<meta charset="utf-8">', self.kaynak)
        self.assertIn('role="region" aria-label="{_(\'E-posta üst bilgileri\')}"', self.kaynak)
        self.assertIn('role="region" aria-label="{_(\'E-posta içeriği\')}"', self.kaynak)

    def test_webview_guvenli_olusturma(self):
        self.assertIn("wx.html2.WebView.IsBackendAvailable(wx.html2.WebViewBackendDefault)", self.kaynak)
        self.assertIn("self.web_gorunum = wx.html2.WebView.New(self)", self.kaynak)
        self.assertIn("self.web_gorunum.SetPage(self.tam_html, \"\")", self.kaynak)

    def test_gecis_butonu_ve_f7_kisayolu(self):
        self.assertIn('_("&Metin Görünümüne Geç (F7)")', self.kaynak)
        self.assertIn('_("&HTML Görünümüne Geç (F7)")', self.kaynak)
        self.assertIn('getattr(wx, "WXK_F7", 346)', self.kaynak)
        self.assertIn("self.gorunumu_degistir()", self.kaynak)


class TestMessageViewGorunumDegistir(unittest.TestCase):
    """gorunumu_degistir ve tus_yakalandi çalışma mantığı testleri."""

    def setUp(self):
        self.soylenen_mesajlar = []
        self.calistirilan_callbackler = []

        def sahte_mesaj_soyle(mesaj, callback, ad=""):
            self.soylenen_mesajlar.append((mesaj, ad))
            if callable(callback):
                self.calistirilan_callbackler.append(callback)
                callback()

        self.global_alan = {
            "_": lambda m: m,
            "mesaj_soyle_ve_sonra_calistir": sahte_mesaj_soyle,
            "hata_kaydet": Mock(),
            "wx": types.SimpleNamespace(
                WXK_ESCAPE=27,
                WXK_F7=346,
                ID_OK=5100,
            ),
        }
        self.metot_gorunumu_degistir = _metot_cikar(
            MESSAGE_VIEW_PY, "MesajOkumaPenceresi", "gorunumu_degistir", self.global_alan
        )
        self.metot_tus_yakalandi = _metot_cikar(
            MESSAGE_VIEW_PY, "MesajOkumaPenceresi", "tus_yakalandi", self.global_alan
        )

    def test_html_yoksa_uyari_verir_ve_metin_odaklar(self):
        pencere = types.SimpleNamespace(
            html_var=False,
            web_gorunum=None,
            txt_icerik=Mock(),
        )
        self.metot_gorunumu_degistir(pencere)

        self.assertEqual(len(self.soylenen_mesajlar), 1)
        self.assertEqual(self.soylenen_mesajlar[0][0], "Bu e-postada HTML görünümü bulunmuyor.")
        pencere.txt_icerik.SetFocus.assert_called_once()

    def test_metinden_htmle_gecis_gorunumleri_ve_duyuruyu_gunceller(self):
        pencere = types.SimpleNamespace(
            html_var=True,
            web_gorunum=Mock(),
            txt_icerik=Mock(),
            gecis_btn=Mock(),
            aktif_gorunum="metin",
            Layout=Mock(),
        )
        self.metot_gorunumu_degistir(pencere)

        self.assertEqual(pencere.aktif_gorunum, "html")
        pencere.txt_icerik.Hide.assert_called_once()
        pencere.web_gorunum.Show.assert_called_once()
        pencere.gecis_btn.SetLabel.assert_called_once_with("&Metin Görünümüne Geç (F7)")
        pencere.Layout.assert_called_once()
        self.assertEqual(self.soylenen_mesajlar[-1][0], "HTML görünümüne geçildi.")
        pencere.web_gorunum.SetFocus.assert_called_once()

    def test_htmlden_metine_gecis_gorunumleri_ve_duyuruyu_gunceller(self):
        pencere = types.SimpleNamespace(
            html_var=True,
            web_gorunum=Mock(),
            txt_icerik=Mock(),
            gecis_btn=Mock(),
            aktif_gorunum="html",
            Layout=Mock(),
            icerik_baslangicina_odaklan=Mock(),
        )
        self.metot_gorunumu_degistir(pencere)

        self.assertEqual(pencere.aktif_gorunum, "metin")
        pencere.web_gorunum.Hide.assert_called_once()
        pencere.txt_icerik.Show.assert_called_once()
        pencere.gecis_btn.SetLabel.assert_called_once_with("&HTML Görünümüne Geç (F7)")
        pencere.Layout.assert_called_once()
        self.assertEqual(self.soylenen_mesajlar[-1][0], "Metin görünümüne geçildi.")
        pencere.icerik_baslangicina_odaklan.assert_called_once()

    def test_f7_tusu_gorunumu_degistir_metodunu_cagirir(self):
        pencere = types.SimpleNamespace(
            gorunumu_degistir=Mock(),
            EndModal=Mock(),
            FindFocus=Mock(return_value=None),
            txt_icerik=Mock(),
        )
        sahte_olay = Mock()
        sahte_olay.GetKeyCode.return_value = 346  # WXK_F7

        self.metot_tus_yakalandi(pencere, sahte_olay)

        pencere.gorunumu_degistir.assert_called_once()
        pencere.EndModal.assert_not_called()

    def test_escape_tusu_pencereyi_kapatir(self):
        pencere = types.SimpleNamespace(
            gorunumu_degistir=Mock(),
            EndModal=Mock(),
            FindFocus=Mock(return_value=None),
            txt_icerik=Mock(),
        )
        sahte_olay = Mock()
        sahte_olay.GetKeyCode.return_value = 27  # WXK_ESCAPE

        self.metot_tus_yakalandi(pencere, sahte_olay)

        pencere.EndModal.assert_called_once_with(5100)  # ID_OK
        pencere.gorunumu_degistir.assert_not_called()


def _fonksiyon_cikar(dosya_yolu, fonk_adi, global_alan):
    agac = ast.parse(dosya_yolu.read_text(encoding="utf-8"))
    fonk = next(
        dugum for dugum in agac.body
        if isinstance(dugum, ast.FunctionDef) and dugum.name == fonk_adi
    )
    modul_agaci = ast.Module(body=[fonk], type_ignores=[])
    ast.fix_missing_locations(modul_agaci)
    alan = dict(global_alan)
    exec(compile(modul_agaci, str(dosya_yolu), "exec"), alan)
    return alan[fonk_adi]


class TestBaglantiVeHtmlDonusturucu(unittest.TestCase):
    """Düz metindeki bağlantıların köprüleşmesi ve dış tarayıcıda açılma testleri."""

    def test_duz_metni_htmle_donusturucu_urlleri_ve_paragraflari_isler(self):
        import html
        import re
        fonk = _fonksiyon_cikar(
            MESSAGE_VIEW_PY,
            "duz_metni_htmle_donustur",
            {
                "html": html,
                "URL_DESENI": re.compile(r'(https?://[^\s<>"]+)'),
            },
        )
        metin = "Merhaba Mehmet Bey,\n\nLütfen https://example.com/onay adresini ziyaret edin.\n\nİyi günler."
        html_sonuc = fonk(metin)

        self.assertIn('<a href="https://example.com/onay">https://example.com/onay</a>', html_sonuc)
        self.assertIn("<p>", html_sonuc)
        self.assertIn("</p>", html_sonuc)

    def test_web_baglanti_tiklandiginda_tarayicida_acilir(self):
        metot_baglanti = _metot_cikar(
            MESSAGE_VIEW_PY,
            "MesajOkumaPenceresi",
            "_web_baglanti_tiklandi",
            {
                "webbrowser": types.SimpleNamespace(open=Mock()),
                "hata_kaydet": Mock(),
                "guvenli_baglanti_mi": lambda adres: str(adres).startswith(("http://", "https://")),
            },
        )
        pencere = types.SimpleNamespace()
        sahte_olay = Mock()
        sahte_olay.GetURL.return_value = "https://mehmetaykurt.com.tr"

        metot_baglanti(pencere, sahte_olay)
        sahte_olay.Veto.assert_called_once()

    def test_alternative_bodystructure_hem_duz_hem_html_dondurur(self):
        BODY_SYNC_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "body_sync.py"
        fonk = _fonksiyon_cikar(
            BODY_SYNC_PY,
            "_metin_parcalarini_bul",
            {
                "_bodystructure_ek_mi": lambda _: False,
            },
        )
        # multipart/alternative: [[text/plain], [text/html], "ALTERNATIVE"]
        yapi = [
            [["TEXT", "PLAIN"], ["TEXT", "HTML"], "ALTERNATIVE"]
        ]
        parcalar = fonk(yapi)
        alt_turler = [p[1] for p in parcalar]
        self.assertIn("PLAIN", alt_turler)
        self.assertIn("HTML", alt_turler)


if __name__ == "__main__":
    unittest.main()
