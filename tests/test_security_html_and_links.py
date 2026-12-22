# -*- coding: utf-8 -*-
"""Güvenlik: HTML e-posta temizleme ve bağlantı şeması denetimi testleri."""

import ast
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support.module_loader import load_mail_module  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
MESSAGE_VIEW_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "message_view.py"


class TestHtmlGuvenliHaleGetir(unittest.TestCase):
    def setUp(self):
        cm = load_mail_module("text_utils")
        self.tu = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def temizle(self, ham):
        return self.tu.html_guvenli_hale_getir(ham)

    def test_script_ve_icerigi_atilir(self):
        sonuc = self.temizle("<p>Merhaba</p><script>alert(1)</script>")
        self.assertNotIn("script", sonuc.lower())
        self.assertNotIn("alert", sonuc)
        self.assertIn("Merhaba", sonuc)

    def test_style_iframe_object_form_atilir(self):
        ham = (
            "<style>body{background:url(http://x/y)}</style>"
            "<iframe src='http://x'></iframe><object data='x'></object>"
            "<embed src='x'><form action='http://x'><input name=a></form><p>Metin</p>"
        )
        sonuc = self.temizle(ham).lower()
        for yasak in ("<style", "<iframe", "<object", "<embed", "<form", "<input", "http://x"):
            self.assertNotIn(yasak, sonuc)
        self.assertIn("metin", sonuc)

    def test_meta_refresh_ve_link_atilir(self):
        sonuc = self.temizle(
            "<head><meta http-equiv='refresh' content='0;url=http://x'>"
            "<link rel=stylesheet href='http://x/a.css'></head><body><p>x</p></body>"
        ).lower()
        self.assertNotIn("<meta", sonuc)
        self.assertNotIn("<link", sonuc)
        self.assertNotIn("refresh", sonuc)

    def test_olay_oznitelikleri_ve_style_oznitelikleri_atilir(self):
        sonuc = self.temizle('<p onclick="x()" style="background:url(http://x)">a</p>').lower()
        self.assertNotIn("onclick", sonuc)
        self.assertNotIn("style", sonuc)
        self.assertNotIn("http://x", sonuc)

    def test_uzak_resim_yuklenmez_alt_metni_korunur(self):
        sonuc = self.temizle('<img src="http://izleyici.example/p.gif" alt="Logo">')
        self.assertNotIn("<img", sonuc.lower())
        self.assertNotIn("izleyici.example", sonuc)
        self.assertIn("Logo", sonuc)

    def test_altsiz_resim_hic_resim_etiketi_birakmaz(self):
        sonuc = self.temizle('<p>a<img src="http://izleyici.example/p.gif">b</p>')
        self.assertNotIn("<img", sonuc.lower())
        self.assertNotIn("izleyici.example", sonuc)

    def test_tehlikeli_baglanti_semalari_hrefi_dusurur(self):
        for adres in (
            "javascript:alert(1)",
            " JaVaScRiPt:alert(1)",
            "java\tscript:alert(1)",
            "file:///C:/Windows/System32/calc.exe",
            "ms-msdt:/id PCWDiagnostic",
            "data:text/html,<script>x</script>",
            "vbscript:x",
        ):
            with self.subTest(adres=adres):
                sonuc = self.temizle(f'<a href="{adres}">tıkla</a>').lower()
                self.assertNotIn("href", sonuc)
                self.assertIn("tıkla", sonuc)

    def test_guvenli_baglantilar_korunur(self):
        sonuc = self.temizle('<a href="https://example.com/a?b=1&amp;c=2">x</a>')
        self.assertIn('href="https://example.com/a?b=1&amp;c=2"', sonuc)
        sonuc = self.temizle('<a href="mailto:ali@example.com">x</a>')
        self.assertIn('href="mailto:ali@example.com"', sonuc)

    def test_metin_kacisi_korunur_etiket_enjekte_edilmez(self):
        sonuc = self.temizle("<p>1 &lt; 2 &amp; <b>kalin</b></p>")
        self.assertIn("1 &lt; 2 &amp;", sonuc)
        self.assertIn("<b>kalin</b>", sonuc)

    def test_bicim_etiketleri_ve_tablo_korunur(self):
        sonuc = self.temizle("<table><tr><td colspan='2'>A</td></tr></table><ul><li>x</li></ul>")
        for beklenen in ("<table>", "<td colspan=\"2\">", "<ul>", "<li>"):
            self.assertIn(beklenen, sonuc)

    def test_bos_veya_none(self):
        self.assertEqual(self.temizle(None), "")
        self.assertEqual(self.temizle(""), "")

    def test_kapanmamis_etiketler_kapatilir(self):
        sonuc = self.temizle("<div><b>x")
        self.assertTrue(sonuc.endswith("</b></div>"))


class TestGuvenliBaglantiMi(unittest.TestCase):
    def setUp(self):
        cm = load_mail_module("text_utils")
        self.tu = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def test_izinli(self):
        for adres in ("https://example.com", "http://example.com/x", "mailto:a@b.co"):
            self.assertTrue(self.tu.guvenli_baglanti_mi(adres), adres)

    def test_yasakli(self):
        for adres in (
            "", None, "file:///C:/x.exe", "javascript:x", "ms-msdt:/id x",
            "search-ms:query=x", "\\\\sunucu\\paylasim\\x.exe", "C:\\x.exe",
            "http://", "https:///x", "java\tscript:x",
        ):
            self.assertFalse(self.tu.guvenli_baglanti_mi(adres), repr(adres))


def _metot_cikar(sinif_adi, metot_adi, global_alan):
    agac = ast.parse(MESSAGE_VIEW_PY.read_text(encoding="utf-8"))
    sinif = next(d for d in agac.body if isinstance(d, ast.ClassDef) and d.name == sinif_adi)
    metot = next(d for d in sinif.body if isinstance(d, ast.FunctionDef) and d.name == metot_adi)
    modul = ast.Module(body=[metot], type_ignores=[])
    ast.fix_missing_locations(modul)
    alan = dict(global_alan)
    exec(compile(modul, str(MESSAGE_VIEW_PY), "exec"), alan)
    return alan[metot_adi]


class TestMesajPenceresiBaglantiDavranisi(unittest.TestCase):
    def setUp(self):
        cm = load_mail_module("text_utils")
        tu = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.os_mock = types.SimpleNamespace(startfile=Mock())
        self.web_mock = types.SimpleNamespace(open=Mock(return_value=True))
        self.ui_mock = types.SimpleNamespace(message=Mock())
        self.ortam = {
            "_": lambda m: m,
            "os": self.os_mock,
            "webbrowser": self.web_mock,
            "ui": self.ui_mock,
            "hata_kaydet": Mock(),
            "guvenli_baglanti_mi": tu.guvenli_baglanti_mi,
            "wx": types.SimpleNamespace(CallAfter=lambda f, *a: f(*a)),
        }
        self.acici = _metot_cikar(
            "MesajOkumaPenceresi", "_baglantiyi_varsayilan_tarayıcıda_ac", self.ortam
        )
        self.tiklandi = _metot_cikar(
            "MesajOkumaPenceresi", "_web_baglanti_tiklandi", self.ortam
        )

    def _olay(self, url):
        olay = Mock()
        olay.GetURL.return_value = url
        return olay

    def test_acici_tehlikeli_semayi_hic_baslatmaz(self):
        pencere = types.SimpleNamespace()
        self.acici(pencere, "file:///C:/Windows/System32/calc.exe")
        self.os_mock.startfile.assert_not_called()
        self.web_mock.open.assert_not_called()

    def test_acici_https_adresi_acar(self):
        pencere = types.SimpleNamespace()
        self.acici(pencere, "https://example.com")
        self.assertTrue(self.os_mock.startfile.called or self.web_mock.open.called)

    def test_tiklama_tehlikeli_semayi_veto_eder_ve_baslatmaz(self):
        pencere = types.SimpleNamespace()
        olay = self._olay("ms-msdt:/id PCWDiagnostic")
        self.tiklandi(pencere, olay)
        olay.Veto.assert_called_once()
        self.os_mock.startfile.assert_not_called()
        self.web_mock.open.assert_not_called()

    def test_tiklama_pencere_aciciya_yonlendirmeden_de_startfile_kullanmaz(self):
        pencere = types.SimpleNamespace()
        olay = self._olay("file:///C:/x.exe")
        self.tiklandi(pencere, olay)
        self.os_mock.startfile.assert_not_called()
        self.web_mock.open.assert_not_called()


class TestMesajPenceresiKaynakDenetimi(unittest.TestCase):
    def setUp(self):
        self.kaynak = MESSAGE_VIEW_PY.read_text(encoding="utf-8")

    def test_html_webviewe_verilmeden_temizlenir(self):
        self.assertIn("html_guvenli_hale_getir(", self.kaynak)

    def test_csp_meta_etiketi_var(self):
        self.assertIn("Content-Security-Policy", self.kaynak)


if __name__ == "__main__":
    unittest.main()


class TestBaglantiIyilestirmeleri202612211(unittest.TestCase):
    def test_html_temizle_url_sorgu_parametrelerini_cift_unescape_ile_bozmaz(self):
        with load_mail_module("text_utils") as tu:
            html_metin = (
                '<p>İncele: <a href="https://example.com/go?id=1&amp;reg=true&amp;copy=2&amp;para=3&amp;sect=4&amp;not=5">'
                'Bağlantı</a></p>'
            )
            duz = tu.html_temizle(html_metin)
            self.assertIn(
                "https://example.com/go?id=1&reg=true&copy=2&para=3&sect=4&not=5",
                duz,
            )
            self.assertNotIn("®", duz)
            self.assertNotIn("©", duz)
            self.assertNotIn("¶", duz)

    def test_emoji_sonrasi_utf16_baglanti_konumlari_kaymaz(self):
        agac = ast.parse(MESSAGE_VIEW_PY.read_text(encoding="utf-8"))
        with load_mail_module("text_utils") as tu:
            alan = {
                "sys": types.SimpleNamespace(platform="win32"),
                "http_baglantilarini_bul": tu.http_baglantilarini_bul,
            }
            for ad in ("_python_indeksinden_denetim_konumuna", "http_baglantilarini_denetim_konumlariyla_bul"):
                fn = next(d for d in agac.body if isinstance(d, ast.FunctionDef) and d.name == ad)
                mod = ast.Module(body=[fn], type_ignores=[])
                ast.fix_missing_locations(mod)
                exec(compile(mod, str(MESSAGE_VIEW_PY), "exec"), alan)

            metin = "📧👉🔥 https://example.com/test"
            konumlar = alan["http_baglantilarini_denetim_konumlariyla_bul"](metin, utf16_kullan=True)
            self.assertEqual(len(konumlar), 1)
            baslangic, bitis, adres = konumlar[0]
            self.assertEqual(adres, "https://example.com/test")
            # 3 astral emoji = +3 UTF-16 birim kayması; 'https' Python indeks 4 -> UTF-16 7
            self.assertEqual(baslangic, 7)
            self.assertEqual(bitis, 7 + len(adres))

    def test_web_tiklama_gorunmez_karakteri_temizler_ve_engelde_uyarir(self):
        with load_mail_module("text_utils") as tu:
            os_mock = types.SimpleNamespace(startfile=Mock())
            web_mock = types.SimpleNamespace(open=Mock(return_value=True))
            ui_mock = types.SimpleNamespace(message=Mock())
            hata_mock = Mock()
            ortam = {
                "_": lambda m: m,
                "os": os_mock,
                "webbrowser": web_mock,
                "ui": ui_mock,
                "hata_kaydet": hata_mock,
                "guvenli_baglanti_mi": tu.guvenli_baglanti_mi,
                "wx": types.SimpleNamespace(CallAfter=lambda f, *a: f(*a)),
            }
            acici = _metot_cikar("MesajOkumaPenceresi", "_baglantiyi_varsayilan_tarayıcıda_ac", ortam)
            tiklandi = _metot_cikar("MesajOkumaPenceresi", "_web_baglanti_tiklandi", ortam)

            pencere = types.SimpleNamespace(_baglantiyi_varsayilan_tarayıcıda_ac=lambda u: acici(pencere, u))
            olay_zw = Mock()
            olay_zw.GetURL.return_value = "https://example.com/ok\u200b"
            tiklandi(pencere, olay_zw)
            os_mock.startfile.assert_called_once_with("https://example.com/ok")

            # Bildir=False olduğunda çift ui.message çağrılmaz
            ui_mock.message.reset_mock()
            acici(pencere, "https://example.com/tek", bildir=False)
            ui_mock.message.assert_not_called()

            # Engellenen şemada kullanıcı uyarılır ve hata nesnesiyle günlüklenir
            ui_mock.message.reset_mock()
            hata_mock.reset_mock()
            olay_bad = Mock()
            olay_bad.GetURL.return_value = "file:///C:/bad.exe"
            tiklandi(pencere, olay_bad)
            ui_mock.message.assert_called_once_with("Bağlantı açılamadı.")
            self.assertEqual(len(hata_mock.call_args[0]), 2)
