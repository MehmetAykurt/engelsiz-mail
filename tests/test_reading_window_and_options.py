# -*- coding: utf-8 -*-
"""Köprü bölünmesi, içeriği olduğu gibi gösterme seçeneği, tembel WebView ve sessiz kapanış."""

import ast
import json
import os
import pathlib
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support.module_loader import load_mail_module, module  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui"
MESSAGE_VIEW_PY = UI / "message_view.py"
MAIN_WINDOW_PY = UI / "main_window.py"
LOGGER = module("mail.logger", hata_kaydet=mock.Mock(), uyari_kaydet=mock.Mock())


# ---------------------------------------------------------------- köprü bölünmesi
class SahteTextAttr:
    def __init__(self):
        self.kalin = False
        self.italik = False
        self.alti_cizili = False
        self.url = ""

    def GetFontWeight(self):
        return 700 if self.kalin else 400

    def GetFontStyle(self):
        return 93 if self.italik else 90

    def GetFontUnderlined(self):
        return self.alti_cizili

    def GetURL(self):
        return self.url

    def GetAlignment(self):
        return 0


SAHTE_WX = module(
    "wx",
    TextAttr=SahteTextAttr,
    FONTWEIGHT_BOLD=700,
    FONTSTYLE_ITALIC=93,
    TEXT_ALIGNMENT_CENTRE=2,
    TEXT_ALIGNMENT_RIGHT=3,
)


class SahteKontrol:
    """RICH2'nin karakter başına GetStyle davranışını taklit eder."""

    def __init__(self, metin, stiller):
        self.metin = metin
        self.stiller = stiller  # indeks -> {"alti_cizili": .., "url": .., "kalin": ..}

    def GetValue(self):
        return self.metin

    def GetStyle(self, indeks, attr):
        for ad, deger in self.stiller.get(indeks, {}).items():
            setattr(attr, ad, deger)
        return True


class TestKopruTekParcaOlur(unittest.TestCase):
    def setUp(self):
        cm = load_mail_module("html_composer")
        self.hc = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        yama = mock.patch.dict(sys.modules, {"wx": SAHTE_WX})
        yama.start()
        self.addCleanup(yama.stop)

    def _donustur(self, stiller):
        url = "https://example.com/x"
        kontrol = SahteKontrol("Mehmet Aykurt", stiller)
        html = self.hc.zengin_metinden_htmle_donustur(kontrol, baglantilar={(7, 13): url})
        return html, url

    def test_ilk_harfin_stili_farkliysa_bile_tek_baglanti_uretilir(self):
        # RICH2 bazen bir stil aralığının ilk karakterini komşusunun stiliyle bildirir.
        stiller = {i: {"alti_cizili": True} for i in range(8, 13)}
        html, url = self._donustur(stiller)
        self.assertEqual(1, len(re.findall(r"<a\b", html)), html)
        self.assertIn(f'<a href="{url}">', html)
        govde = re.search(r'<a href="[^"]*">(.*?)</a>', html, re.S).group(1)
        self.assertEqual("Aykurt", re.sub(r"<[^>]+>", "", govde))

    def test_baglanti_icinde_kalin_parca_baglantiyi_bolmez(self):
        stiller = {7: {"kalin": True}}
        html, _url = self._donustur(stiller)
        self.assertEqual(1, len(re.findall(r"<a\b", html)), html)
        self.assertIn("<b>A</b>", html)

    def test_farkli_adresli_iki_baglanti_ayri_kalir(self):
        kontrol = SahteKontrol("ab cd", {})
        html = self.hc.zengin_metinden_htmle_donustur(
            kontrol, baglantilar={(0, 2): "https://a.example", (3, 5): "https://b.example"}
        )
        self.assertEqual(2, len(re.findall(r"<a\b", html)))

    def test_baglantisiz_metin_degismez(self):
        kontrol = SahteKontrol("Merhaba dünya", {})
        html = self.hc.zengin_metinden_htmle_donustur(kontrol)
        self.assertNotIn("<a ", html)
        self.assertIn("Merhaba dünya", html)


# ---------------------------------------------------- olduğu gibi göster: temizleyici
class TestUzakIcerikTemizleyici(unittest.TestCase):
    def setUp(self):
        cm = load_mail_module("text_utils")
        self.tu = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def temiz(self, ham, uzak=True):
        return self.tu.html_guvenli_hale_getir(ham, uzak_icerik=uzak)

    def test_varsayilan_resmi_gizler_uzak_modda_gosterir(self):
        ham = '<p>x</p><img src="https://izleyici.example/a.png" alt="Logo" width="10">'
        self.assertNotIn("<img", self.temiz(ham, uzak=False))
        sonuc = self.temiz(ham, uzak=True)
        self.assertIn('<img src="https://izleyici.example/a.png"', sonuc)
        self.assertIn('alt="Logo"', sonuc)

    def test_uzak_modda_bile_betik_ve_cerceve_atilir(self):
        ham = (
            "<script>alert(1)</script><iframe src='https://x'></iframe><object data='x'></object>"
            "<embed src='x'><form action='https://x'><input name=a></form>"
            "<meta http-equiv='refresh' content='0;url=https://x'><svg onload='x()'></svg><p>Metin</p>"
        )
        sonuc = self.temiz(ham).lower()
        for yasak in ("<script", "<iframe", "<object", "<embed", "<form", "<input", "<meta", "<svg", "alert"):
            self.assertNotIn(yasak, sonuc)
        self.assertIn("metin", sonuc)

    def test_uzak_modda_olay_oznitelikleri_ve_tehlikeli_adresler_atilir(self):
        ham = (
            '<p onclick="x()" onmouseover="y()">a</p>'
            '<img src="javascript:alert(1)" onerror="z()">'
            '<img src="file:///C:/x.png">'
            '<a href="javascript:alert(1)">b</a><a href="file:///C:/x.exe">c</a>'
        )
        sonuc = self.temiz(ham).lower()
        self.assertNotIn("onclick", sonuc)
        self.assertNotIn("onerror", sonuc)
        self.assertNotIn("onmouseover", sonuc)
        self.assertNotIn("javascript:", sonuc)
        self.assertNotIn("file:", sonuc)
        self.assertNotIn("<img", sonuc)

    def test_uzak_modda_biçim_oznitelikleri_ve_stil_korunur(self):
        ham = '<table width="100%" bgcolor="#eee"><tr><td style="color:red;padding:4px" align="center">x</td></tr></table>'
        sonuc = self.temiz(ham)
        self.assertIn('style="color:red;padding:4px"', sonuc)
        self.assertIn('align="center"', sonuc)
        self.assertIn('width="100%"', sonuc)

    def test_tehlikeli_css_atilir(self):
        for css in (
            "width:expression(alert(1))", "background:url(javascript:alert(1))",
            "behavior:url(x.htc)", "-moz-binding:url(x)", "background:url(vbscript:x)",
        ):
            with self.subTest(css=css):
                sonuc = self.temiz(f'<p style="{css}">x</p>').lower()
                self.assertNotIn("expression", sonuc)
                self.assertNotIn("javascript", sonuc)
                self.assertNotIn("behavior", sonuc)
                self.assertNotIn("binding", sonuc)
                self.assertNotIn("vbscript", sonuc)
                self.assertIn(">x<", sonuc)

    def test_style_blogu_uzak_modda_korunur_ama_temizlenir(self):
        iyi = self.temiz("<style>p{color:blue}</style><p>x</p>")
        self.assertIn("<style>p{color:blue}</style>", iyi)
        kotu = self.temiz("<style>p{width:expression(alert(1))}</style><p>x</p>").lower()
        self.assertNotIn("expression", kotu)
        self.assertNotIn("alert", kotu)
        self.assertIn(">x<", kotu)

    def test_style_blogu_varsayilan_modda_yine_atilir(self):
        self.assertNotIn("<style", self.temiz("<style>p{color:blue}</style><p>x</p>", uzak=False).lower())

    def test_metin_kacisi_uzak_modda_da_korunur(self):
        sonuc = self.temiz("<p>1 &lt; 2 &amp; <b>kalin</b></p>")
        self.assertIn("1 &lt; 2 &amp;", sonuc)
        self.assertIn("<b>kalin</b>", sonuc)

    def test_data_resim_kabul_digeri_degil(self):
        iyi = self.temiz('<img src="data:image/png;base64,AAAA" alt="a">')
        self.assertIn("data:image/png;base64,AAAA", iyi)
        self.assertNotIn("<img", self.temiz('<img src="data:text/html;base64,AAAA">'))


# --------------------------------------------------------------- ayar seçeneği
class TestOlduguGibiAyari(unittest.TestCase):
    def _config(self):
        klasor = tempfile.mkdtemp()
        stubs = {
            "wx": module(
                "wx", FONTSTYLE_NORMAL=90, FONTSTYLE_ITALIC=93, FONTWEIGHT_NORMAL=400, FONTWEIGHT_BOLD=700,
            ),
            "mail.logger": LOGGER,
            "mail.paths": module("mail.paths", AYARLAR_DOSYASI=os.path.join(klasor, "ayarlar.json")),
            "logHandler": module("logHandler", log=mock.Mock()),
        }
        cm = load_mail_module("config", stubs=stubs)
        config = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        return config, stubs["mail.paths"].AYARLAR_DOSYASI

    def test_varsayilan_kapali(self):
        config, _yol = self._config()
        self.assertFalse(config.eposta_icerigi_oldugu_gibi_yukle())

    def test_kaydet_ve_yukle(self):
        config, yol = self._config()
        self.assertTrue(config.eposta_icerigi_oldugu_gibi_kaydet(True))
        self.assertTrue(config.eposta_icerigi_oldugu_gibi_yukle())
        with open(yol, encoding="utf-8") as f:
            self.assertTrue(json.load(f)["eposta_icerigi_oldugu_gibi"])
        self.assertTrue(config.eposta_icerigi_oldugu_gibi_kaydet(False))
        self.assertFalse(config.eposta_icerigi_oldugu_gibi_yukle())

    def test_diger_ayarlari_bozmaz(self):
        config, yol = self._config()
        with open(yol, "w", encoding="utf-8") as f:
            json.dump({"eposta": "a@b.co", "sifre_dpapi": "X"}, f)
        config.eposta_icerigi_oldugu_gibi_kaydet(True)
        with open(yol, encoding="utf-8") as f:
            veri = json.load(f)
        self.assertEqual("X", veri["sifre_dpapi"])
        self.assertEqual("a@b.co", veri["eposta"])

    def test_menu_ve_isleyici_baglidir(self):
        kaynak = MAIN_WINDOW_PY.read_text(encoding="utf-8")
        for parca in (
            "id_icerik_oldugu_gibi", "icerik_oldugu_gibi_ayari_degistir",
            "eposta_icerigi_oldugu_gibi_yukle", "eposta_icerigi_oldugu_gibi_kaydet",
        ):
            self.assertIn(parca, kaynak)

    def test_okuma_penceresi_secenegi_kullanir(self):
        kaynak = MESSAGE_VIEW_PY.read_text(encoding="utf-8")
        self.assertIn("eposta_icerigi_oldugu_gibi_yukle()", kaynak)
        self.assertIn("uzak_icerik=", kaynak)


# ----------------------------------------------------------------- tembel WebView
def _metot(sinif_adi, ad, ortam):
    agac = ast.parse(MESSAGE_VIEW_PY.read_text(encoding="utf-8"))
    sinif = next(d for d in agac.body if isinstance(d, ast.ClassDef) and d.name == sinif_adi)
    metot = next(d for d in sinif.body if isinstance(d, ast.FunctionDef) and d.name == ad)
    modul = ast.Module(body=[metot], type_ignores=[])
    ast.fix_missing_locations(modul)
    alan = dict(ortam)
    exec(compile(modul, str(MESSAGE_VIEW_PY), "exec"), alan)
    return alan[ad]


class TestTembelWebView(unittest.TestCase):
    def test_kurucu_webviewi_dogrudan_olusturmaz(self):
        agac = ast.parse(MESSAGE_VIEW_PY.read_text(encoding="utf-8"))
        sinif = next(d for d in agac.body if isinstance(d, ast.ClassDef) and d.name == "MesajOkumaPenceresi")
        kurucu = next(d for d in sinif.body if isinstance(d, ast.FunctionDef) and d.name == "__init__")
        kaynak = ast.unparse(kurucu)
        self.assertNotIn("WebView.New", kaynak, "WebView yalnızca gerektiğinde oluşturulmalı.")
        self.assertIn("_web_gorunumu_olustur", kaynak)

    def test_olusturma_metodu_webview_olusturur(self):
        kaynak = MESSAGE_VIEW_PY.read_text(encoding="utf-8")
        self.assertIn("def _web_gorunumu_olustur", kaynak)
        self.assertIn("wx.html2.WebView.New(self)", kaynak)

    def _ortam(self):
        self.mesajlar = []
        return {
            "_": lambda m: m,
            "mesaj_soyle_ve_sonra_calistir": lambda m, cb, ad="": (self.mesajlar.append(m), cb()),
            "hata_kaydet": mock.Mock(),
            "HTML_DESTEKLENIYOR": True,
            "wx": types.SimpleNamespace(),
        }

    def test_f7_ilk_kez_html_gorunumune_gecerken_webview_olusturulur(self):
        gecis = _metot("MesajOkumaPenceresi", "gorunumu_degistir", self._ortam())
        pencere = types.SimpleNamespace(
            html_var=True, web_gorunum=None, txt_icerik=mock.Mock(), gecis_btn=mock.Mock(),
            aktif_gorunum="metin", Layout=mock.Mock(),
        )

        def olustur():
            pencere.web_gorunum = mock.Mock()
            return True

        pencere._web_gorunumu_olustur = mock.Mock(side_effect=olustur)
        gecis(pencere)
        pencere._web_gorunumu_olustur.assert_called_once()
        self.assertEqual("html", pencere.aktif_gorunum)
        pencere.web_gorunum.Show.assert_called_once()

    def test_olusturulamazsa_metin_gorunumunde_kalir_ve_bilgi_verir(self):
        gecis = _metot("MesajOkumaPenceresi", "gorunumu_degistir", self._ortam())
        pencere = types.SimpleNamespace(
            html_var=True, web_gorunum=None, txt_icerik=mock.Mock(), gecis_btn=mock.Mock(),
            aktif_gorunum="metin", Layout=mock.Mock(), _web_gorunumu_olustur=mock.Mock(return_value=False),
        )
        gecis(pencere)
        self.assertEqual("metin", pencere.aktif_gorunum)
        self.assertTrue(any("kullanılam" in m for m in self.mesajlar))


# --------------------------------------------------------------- sessiz kapanış
class TestKapanistaGurultusuzHatalar(unittest.TestCase):
    SILINMIS = RuntimeError("wrapped C/C++ object of type TextCtrl has been deleted")

    def test_mesaj_sonrasi_islem_silinmis_pencerede_hata_gunlugu_yazmaz(self):
        wx = module("wx", CallAfter=lambda f, *a: f(*a), CallLater=lambda ms, f, *a: f(*a))
        speech = module("speech", speak=mock.Mock(), Spri=types.SimpleNamespace(NOW=1))
        stubs = {
            "wx": wx, "speech": speech,
            "speech.commands": module("speech.commands", CallbackCommand=mock.Mock()),
            "mail.logger": LOGGER,
        }
        with load_mail_module("message_center", stubs=stubs) as mc:
            LOGGER.hata_kaydet.reset_mock()
            mc._callback_guvenli_calistir(mock.Mock(side_effect=self.SILINMIS))
            self.assertFalse(LOGGER.hata_kaydet.called, "Silinmiş pencere için hata günlüğü yazılmamalı.")
            # Gerçek hatalar yine günlüğe yazılır.
            mc._callback_guvenli_calistir(mock.Mock(side_effect=ValueError("gerçek hata")))
            self.assertTrue(LOGGER.hata_kaydet.called)

    def test_modal_pencere_zaten_silinmisse_hata_yazilmaz(self):
        wx = module("wx", ID_CANCEL=2, CallAfter=lambda f, *a: None)
        stubs = {"wx": wx, "mail.logger": LOGGER, "mail.config": module("mail.config")}
        for ad in (
            "GORUNUM_YAZI_TIPI_ALANI", "GORUNUM_YAZI_BOYUTU_ALANI", "GORUNUM_YAZI_STILI_ALANI",
            "GORUNUM_METIN_RENGI_ALANI", "GORUNUM_ARKA_PLAN_RENGI_ALANI", "GORUNUM_SISTEM_RENKLERI_ALANI",
            "GORUNUM_YAZI_STILI_SECENEKLERI", "GORUNUM_METIN_RENKLERI", "GORUNUM_ARKA_PLAN_RENKLERI",
        ):
            setattr(stubs["mail.config"], ad, ad)
        stubs["mail.config"].gorunum_ayarlari_yukle = lambda: {}
        with load_mail_module("ui_helpers", stubs=stubs) as uh:
            LOGGER.hata_kaydet.reset_mock()
            pencere = mock.Mock()
            pencere.ShowModal.return_value = 5
            pencere.Destroy.side_effect = RuntimeError(
                "wrapped C/C++ object of type MesajOkumaPenceresi has been deleted"
            )
            self.assertEqual(5, uh.guvenli_modal_goster(pencere))
            self.assertFalse(LOGGER.hata_kaydet.called)


if __name__ == "__main__":
    unittest.main()
