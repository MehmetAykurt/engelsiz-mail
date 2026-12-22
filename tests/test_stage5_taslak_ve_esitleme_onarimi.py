# -*- coding: utf-8 -*-
"""Taslak iptalinde sunucudaki otokaydın temizlenmesi ve HTML/salt görsel e-posta gövde eşitlemesi testleri."""

import ast
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPOSE_WINDOW_PY = PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "compose_window.py"
MAIL_KOKU = PROJECT_ROOT / "addon" / "globalPlugins" / "mail"


def _metot_cikar(sinif_adi, metot_adi, global_alan):
    agac = ast.parse(COMPOSE_WINDOW_PY.read_text(encoding="utf-8"))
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
    exec(compile(modul_agaci, str(COMPOSE_WINDOW_PY), "exec"), alan)
    return alan[metot_adi]


class TaslakVeEsitlemeOnarimiTesti(unittest.TestCase):
    def test_yeni_posta_iptalinde_hayir_denirse_otokayit_silinir(self):
        """Yeni e-posta yazılırken arka planda otokaydedilen taslak, kullanıcı Hayır dediğinde sunucudan silinmelidir."""
        silinenler = []

        class SahteWx:
            NO = 2
            YES = 1
            CANCEL = 3
            YES_NO = 4
            ICON_QUESTION = 8
            ID_CANCEL = 5101

        class SahteGui:
            @staticmethod
            def messageBox(msg, title, style, parent):
                return SahteWx.NO

        alan = {
            "wx": SahteWx,
            "gui": SahteGui,
            "ui": Mock(),
            "hata_kaydet": Mock(),
            "_": lambda s: s,
        }

        otokayit_sil_fn = _metot_cikar("YeniPostaPenceresi", "_otokayit_taslagini_sunucudan_sil", alan)
        iptal_tiklandi_fn = _metot_cikar("YeniPostaPenceresi", "iptal_tiklandi", alan)

        class SahtePencere:
            def __init__(self):
                self._gonderiliyor = False
                self._taslak_kaydediliyor = False
                self._baslangic_taslak_kimligi = {}
                self._sunucu_taslak_kimligi = {"uid": 999, "folder": "INBOX.Drafts"}
                self.taslak_otokayit_sil_callback = lambda t, k=None: silinenler.append(dict(t))
                self.taslak_icerigi_var_mi = lambda: True
                self.EndModal = Mock()
                self._taslak_otokayit_sonrasi_yenile = Mock()
                self._sunucu_otokayit_timer = None

            def _otokayit_taslagini_sunucudan_sil(self):
                return otokayit_sil_fn(self)

        pencere = SahtePencere()
        sahte_olay = type("Event", (), {"Skip": lambda self: None})()

        iptal_tiklandi_fn(pencere, sahte_olay)

        self.assertEqual(len(silinenler), 1)
        self.assertEqual(silinenler[0]["uid"], 999)
        self.assertEqual(pencere._sunucu_taslak_kimligi, {})
        pencere.EndModal.assert_called_once_with(SahteWx.ID_CANCEL)

    def test_yeni_posta_icerik_silinip_kapatilirsa_otokayit_silinir(self):
        """Kullanıcı metin yazıp sildiyse (içerik boşaldıysa), kapatırken otokaydedilmiş taslak sunucudan silinmelidir."""
        silinenler = []

        class SahteWx:
            ID_CANCEL = 5101

        alan = {
            "wx": SahteWx,
            "gui": Mock(),
            "ui": Mock(),
            "hata_kaydet": Mock(),
            "_": lambda s: s,
        }

        otokayit_sil_fn = _metot_cikar("YeniPostaPenceresi", "_otokayit_taslagini_sunucudan_sil", alan)
        iptal_tiklandi_fn = _metot_cikar("YeniPostaPenceresi", "iptal_tiklandi", alan)

        class SahtePencere:
            def __init__(self):
                self._gonderiliyor = False
                self._taslak_kaydediliyor = False
                self._baslangic_taslak_kimligi = {}
                self._sunucu_taslak_kimligi = {"uid": 888, "folder": "INBOX.Drafts"}
                self.taslak_otokayit_sil_callback = lambda t, k=None: silinenler.append(dict(t))
                self.taslak_icerigi_var_mi = lambda: False
                self.EndModal = Mock()
                self._taslak_otokayit_sonrasi_yenile = Mock()
                self._sunucu_otokayit_timer = None

            def _otokayit_taslagini_sunucudan_sil(self):
                return otokayit_sil_fn(self)

        pencere = SahtePencere()
        sahte_olay = type("Event", (), {"Skip": lambda self: None})()

        iptal_tiklandi_fn(pencere, sahte_olay)

        self.assertEqual(len(silinenler), 1)
        self.assertEqual(silinenler[0]["uid"], 888)
        self.assertEqual(pencere._sunucu_taslak_kimligi, {})
        pencere.EndModal.assert_called_once_with(SahteWx.ID_CANCEL)

    def test_salt_html_posta_govdesi_hata_vermeden_kaydedilir(self):
        """Düz metin içermeyen salt HTML iletiler hata fırlatmamalı ve önbelleğe kaydedilmelidir."""
        import importlib.util

        class MailHatasi(Exception):
            pass

        class OnbellekSiniriHatasi(MailHatasi):
            pass

        kaydedilenler = []

        def sahte_kaydet(eposta, imap_klasoru, uid, metin, ek_sayisi, tarih="", html_metin=""):
            kaydedilenler.append({
                "eposta": eposta,
                "klasor": imap_klasoru,
                "uid": uid,
                "metin": metin,
                "html_metin": html_metin,
            })
            return True

        sahte_imap = Mock()
        def sahte_uid(komut, uid, arg):
            if "BODYSTRUCTURE" in arg:
                return ("OK", [b'1 (BODYSTRUCTURE ("TEXT" "HTML" ("CHARSET" "UTF-8") NIL NIL "7BIT" 200 10 NIL NIL NIL NIL))'])
            elif "HEADER" in arg or ".MIME" in arg:
                return ("OK", [(b'1 (BODY.PEEK[HEADER] {40}', b'Content-Type: text/html\r\nSubject: Test\r\n\r\n')])
            else:
                return ("OK", [(b'1 (BODY.PEEK[TEXT] {30}', b'<p>Sadece <b>HTML</b> var</p>')])

        sahte_imap.uid.side_effect = sahte_uid

        def _modul(ad, **uyeler):
            sonuc = types.ModuleType(ad)
            for uye_adi, deger in uyeler.items():
                setattr(sonuc, uye_adi, deger)
            return sonuc

        paket = _modul("mail")
        paket.__path__ = [str(MAIL_KOKU)]
        sahteler = {
            "logHandler": _modul("logHandler", log=Mock()),
            "mail": paket,
            "mail.attachments": _modul(
                "mail.attachments",
                AZAMI_EPOSTA_ISLEME_BOYUTU=30 * 1024 * 1024,
                mesaj_metni_ve_ekleri_cikar=lambda msg, ayrintili=True, html_dahil=True: ("", [], [], "<p>Sadece <b>HTML</b> var</p>"),
            ),
            "mail.cache_limits": _modul(
                "mail.cache_limits",
                OnbellekSiniriHatasi=OnbellekSiniriHatasi,
                onbellek_kotasi_denetle=Mock(),
            ),
            "mail.errors": _modul("mail.errors", MailHatasi=MailHatasi),
            "mail.mail_store": _modul(
                "mail.mail_store",
                govdesi_eksik_uidleri_al=Mock(),
                mesaj_govdesini_kaydet=sahte_kaydet,
            ),
            "mail.message_parser": _modul(
                "mail.message_parser",
                ham_mesaj_verisi_al=lambda v: v[0][1] if isinstance(v, list) and v and isinstance(v[0], tuple) else b"",
            ),
            "mail.text_utils": _modul(
                "mail.text_utils",
                html_temizle=lambda h: "Sadece HTML var",
                duz_metni_ekran_okuyucu_icin_temizle=lambda s: s,
            ),
        }

        eskiler = {ad: sys.modules.get(ad) for ad in sahteler}
        sys.modules.update(sahteler)
        try:
            sys.modules.pop("mail.body_sync", None)
            spec = importlib.util.spec_from_file_location("mail.body_sync", MAIL_KOKU / "body_sync.py")
            modul = importlib.util.module_from_spec(spec)
            sys.modules["mail.body_sync"] = modul
            spec.loader.exec_module(modul)

            # Çağrı
            sonuc = modul.yeni_ileti_govdesini_ek_indirmeden_kaydet(sahte_imap, "test@ornek.com", 1234, "INBOX")
            self.assertTrue(sonuc)
            self.assertEqual(len(kaydedilenler), 1)
            self.assertEqual(kaydedilenler[0]["uid"], 1234)
            self.assertIn("HTML", kaydedilenler[0]["metin"])
            self.assertEqual(kaydedilenler[0]["html_metin"], "<p>Sadece <b>HTML</b> var</p>")
        finally:
            for ad, eski in eskiler.items():
                if eski is None:
                    sys.modules.pop(ad, None)
                else:
                    sys.modules[ad] = eski

    def test_klasor_sayilarini_gorunumde_guncelle_liste_sayisi_azken_hata_vermez(self):
        """Liste öğe sayısı kategorilerden azken veya boşken wxAssertionError fırlatılmamalıdır."""
        import importlib.util

        def _modul(ad, **uyeler):
            sonuc = types.ModuleType(ad)
            for uye_adi, deger in uyeler.items():
                setattr(sonuc, uye_adi, deger)
            return sonuc

        paket = _modul("mail")
        paket.__path__ = [str(MAIL_KOKU)]
        ui_paket = _modul("mail.ui")
        ui_paket.__path__ = [str(MAIL_KOKU / "ui")]
        sahteler = {
            "wx": _modul("wx"),
            "logHandler": _modul("logHandler", log=Mock()),
            "mail": paket,
            "mail.ui": ui_paket,
            "mail.logger": _modul("mail.logger", hata_kaydet=Mock()),
            "mail.folder_counts": _modul("mail.folder_counts", klasor_secimi_sayisi_mesaji=lambda k, b: "2 ileti"),
            "mail.folders": _modul("mail.folders", klasor_gorunen_adi=lambda k: k),
            "mail.ui_helpers": _modul("mail.ui_helpers", pencere_kullanilabilir_mi=lambda p: True),
        }
        eskiler = {ad: sys.modules.get(ad) for ad in sahteler}
        sys.modules.update(sahteler)
        try:
            sys.modules.pop("mail.ui.folder_view", None)
            spec = importlib.util.spec_from_file_location("mail.ui.folder_view", MAIL_KOKU / "ui" / "folder_view.py")
            fv_modul = importlib.util.module_from_spec(spec)
            sys.modules["mail.ui.folder_view"] = fv_modul
            spec.loader.exec_module(fv_modul)

            class SahteListe:
                def __init__(self, count=0):
                    self._count = count
                def GetItemCount(self):
                    return self._count
                def GetColumnCount(self):
                    return 2
                def GetItemText(self, idx, col=0):
                    if idx >= self._count:
                        raise Exception("Geçersiz indeks")
                    return "Gelen Kutusu"
                def SetItem(self, idx, col, text):
                    if idx >= self._count:
                        raise Exception("C++ assertion failed: invalid item index in SetItem")

            class SahtePencere:
                def __init__(self):
                    self.liste = SahteListe(count=1)
                    self.liste_modu = "klasor"
                    self._klasor_sayisi_cache = {"Taslaklar": {"toplam": 2, "okunmamis": 0}}
                    self.kategori_isimleri = ["Gelen Kutusu", "Gönderilmiş", "Taslaklar"]
                    self.ozel_klasorler = []
                def _bekleyen_toplu_islem_sayilarini_uygula(self, c):
                    return c
                def klasor_liste_ogeleri(self):
                    return fv_modul.klasor_liste_ogeleri(self)

            p = SahtePencere()
            # Taslaklar indeksi 2'dir ancak listede sadece 1 öğe vardır (_count=1)
            # Güvenli kod bunu sessizce ve hatasız atlamalıdır
            fv_modul.klasor_sayilarini_gorunumde_guncelle(p, ["Taslaklar"])
        finally:
            for ad, eski in eskiler.items():
                if eski is None:
                    sys.modules.pop(ad, None)
                else:
                    sys.modules[ad] = eski


if __name__ == "__main__":
    unittest.main()
