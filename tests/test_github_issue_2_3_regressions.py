# -*- coding: utf-8 -*-
"""GitHub #2 (bağlantı denetimi) ve #3 (toplu silme sonrası boş gelen kutusu) regresyonları."""

from __future__ import annotations

import ast
import pathlib
import types
import unittest

from support import FakeIMAP, load_mail_module, module
from support.module_loader import MAIL_ROOT


class _MailHatasi(Exception):
    pass


class CeviriFonksiyonuGolgelemeTaramasi(unittest.TestCase):
    """`_` hem çeviri işlevi hem yerel değişken olursa UnboundLocalError doğar (GitHub #2)."""

    @staticmethod
    def _kapsam_atamalari(fonksiyon):
        """Yalnız bu işlevin kendi kapsamındaki `_` atamalarını bulur."""
        bulunanlar = []
        durdur = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef,
                  ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

        def gez(dugum):
            for cocuk in ast.iter_child_nodes(dugum):
                if isinstance(cocuk, durdur):
                    continue
                if isinstance(cocuk, ast.Name) and cocuk.id == "_" and isinstance(cocuk.ctx, ast.Store):
                    bulunanlar.append(cocuk.lineno)
                gez(cocuk)

        gez(fonksiyon)
        return bulunanlar

    def test_hicbir_islev_alt_cizgiyi_yerel_degisken_olarak_atamaz(self):
        ihlaller = []
        for yol in sorted(MAIL_ROOT.rglob("*.py")):
            agac = ast.parse(yol.read_text(encoding="utf-8"), filename=str(yol))
            for dugum in ast.walk(agac):
                if not isinstance(dugum, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                atamalar = self._kapsam_atamalari(dugum)
                if not atamalar:
                    continue
                ceviri_cagrisi = any(
                    isinstance(alt, ast.Call)
                    and isinstance(alt.func, ast.Name)
                    and alt.func.id == "_"
                    for alt in ast.walk(dugum)
                )
                if ceviri_cagrisi:
                    ihlaller.append(f"{yol.relative_to(MAIL_ROOT)}:{dugum.name} (atama satırları {atamalar})")
        self.assertEqual([], ihlaller, "Çeviri işlevi `_` yerel değişkenle gölgeleniyor.")


class BaglantiDenetimiTestleri(unittest.TestCase):
    def _denetle(self):
        hesap = {
            "eposta": "a@gmail.com", "sifre": "abcdefghijklmnop", "kaynak": "kayitli",
            "ayar_dosyasi_var": True, "notlar": [], "sifre_saklama_turu": "dpapi",
        }
        kayitlar = []

        class Baglanti:
            def __init__(self, *a, **k):
                pass

            def __enter__(self):
                imap = FakeIMAP()
                imap.script("list", ("OK", []))
                return imap

            def __exit__(self, *a):
                return False

        stubs = {
            "mail.config": module("mail.config", ayarlari_denetim_icin_yukle=lambda e=None, s=None: dict(hesap)),
            "mail.errors": module("mail.errors", MailHatasi=_MailHatasi),
            "mail.folders": module(
                "mail.folders", SISTEM_KLASORLERI=[], VARSAYILAN_KLASOR_HARITASI={},
                imap_klasor_haritasi_olustur=lambda veri: ({}, []), klasor_gorunen_adi=lambda ad: ad,
            ),
            "mail.imap_client": module(
                "mail.imap_client", GMAIL_IMAP_SUNUCU="imap.test", GMAIL_IMAP_PORT=993, ImapBaglantisi=Baglanti,
            ),
            "mail.logger": module("mail.logger", hata_kaydet=lambda *a, **k: kayitlar.append(a)),
            "mail.smtp_client": module(
                "mail.smtp_client", BAGLANTI_DENETIM_ZAMAN_ASIMI=1, GMAIL_SMTP_PORT=465,
                GMAIL_SMTP_STARTTLS_PORT=587, GMAIL_SMTP_SUNUCU="smtp.test",
                baglanti_hatasi_kullanici_mesaji=lambda hata: f"{type(hata).__name__}: {hata}",
                smtp_baglanti_denetle=lambda eposta, sifre: "SSL",
            ),
            "mail.validators": module("mail.validators", eposta_adresi_gecerli_mi=lambda e: True),
        }
        with load_mail_module("connection_diagnostics", stubs=stubs) as modul:
            ag_yok = types.SimpleNamespace(
                create_connection=lambda *a, **k: (_ for _ in ()).throw(OSError("test için ağ kapalı"))
            )
            modul.socket = ag_yok
            return modul.baglanti_denetimini_yap(), kayitlar

    def test_kayitli_hesap_bilgisi_okunurken_beklenmeyen_hata_olusmaz(self):
        sonuc, kayitlar = self._denetle()
        self.assertEqual([], kayitlar, "Hesap bilgisi okuma adımı istisna üretmemeli.")
        self.assertNotIn("Başarısız: Kayıtlı hesap bilgisi", sonuc.rapor)
        self.assertIn("Başarılı: Ayar dosyası", sonuc.rapor)
        self.assertIn("Başarılı: Uygulama şifresi", sonuc.rapor)


class TopluSilmeSonrasiListeTestleri(unittest.TestCase):
    """GitHub #3: silme kuyruğu işlenirken eşitleme atlanır; liste yine de dolu kalmalı."""

    @staticmethod
    def _baslik(uid):
        ham = (
            b"From: x@example.com\r\nTo: me@example.com\r\n"
            b"Subject: ileti %d\r\nDate: Thu, 6 Aug 2026 12:00:00 +0300\r\n\r\n" % uid
        )
        meta = b"%d (UID %d FLAGS () BODYSTRUCTURE (\"TEXT\" \"PLAIN\" NIL NIL NIL \"8BIT\" 1 1))" % (uid, uid)
        return [(meta, ham)]

    def _liste(self, sunucudaki_uidler, bekleyen_uidler, mesaj_sayisi):
        imap = FakeIMAP()
        imap.uid_responses["SEARCH"] = (
            "OK", [" ".join(str(u) for u in sunucudaki_uidler).encode("ascii")]
        )
        istenen = {}

        def toplu_fetch(_imap, uidler, _alanlar):
            istenen["uidler"] = list(uidler)
            return {str(u): self._baslik(int(u)) for u in uidler}

        class Baglanti:
            def __init__(self, ayarlar):
                pass

            def __enter__(self):
                return imap

            def __exit__(self, *a):
                return False

        stubs = {
            "mail.errors": module("mail.errors", MailHatasi=_MailHatasi),
            "mail.imap_client": module(
                "mail.imap_client",
                ImapBaglantisi=Baglanti,
                imap_status_sayilarini_ayristir=lambda veri: {},
                imap_toplu_uid_fetch=toplu_fetch,
                uidleri_ayristir=lambda veri: [
                    p for oge in (veri or []) if isinstance(oge, bytes) for p in oge.decode().split()
                ],
            ),
            "mail.logger": module("mail.logger", hata_kaydet=lambda *a, **k: None),
            # Silme kuyruğu POSTA_DURUM_KILIDI'ni tuttuğundan eşitleme atlanır.
            "mail.header_sync": module(
                "mail.header_sync",
                klasor_basliklarini_senkronize_et=lambda *a, **k: {"atlandi": True, "kaydedilen": 0},
            ),
            "mail.mail_store": module(
                "mail.mail_store",
                klasor_basliklarini_listele=lambda *a, **k: [],
                klasor_konusma_basliklarini_listele=lambda *a, **k: [],
                klasor_onizleme_haritasi_al=lambda *a, **k: {},
                klasor_yerel_onbellegi_var_mi=lambda *a, **k: False,
                klasor_bekleyen_silme_uidleri=lambda eposta, klasor: {str(u) for u in bekleyen_uidler},
            ),
            "mail.config": module("mail.config", konusmalari_grupla_ayari_yukle=lambda: False),
            "mail.conversation": module(
                "mail.conversation", epostalari_konusmalara_grupla=lambda mailler, sinir=None: list(mailler)
            ),
        }
        with load_mail_module("mailbox_loader", stubs=stubs) as loader:
            sonuc = loader.eposta_listesi_hazirla(
                {"eposta": "me@example.com", "sifre": "x", "gorunen_ad": ""},
                "Gelen Kutusu", "INBOX",
                lambda _imap: ({"Gelen Kutusu": "INBOX"}, []),
                mesaj_sayisi, False,
            )
        return [m["id"] for m in sonuc["mailler"]]

    def test_en_yeni_uidler_silme_kuyrugundaysa_liste_bir_sonraki_iletilerle_dolar(self):
        ids = self._liste(range(1, 101), range(76, 101), 25)
        self.assertEqual([str(u) for u in range(75, 50, -1)], ids)

    def test_kuyruk_bos_ise_en_yeni_iletiler_degismeden_gelir(self):
        ids = self._liste(range(1, 101), [], 25)
        self.assertEqual([str(u) for u in range(100, 75, -1)], ids)

    def test_tum_iletiler_kuyruktaysa_liste_bos_doner(self):
        ids = self._liste(range(1, 11), range(1, 11), 25)
        self.assertEqual([], ids)


class GithubBildirimiBaglantiTestleri(unittest.TestCase):
    """GitHub bildirim e-postasındaki bağlantılar metin görünümünde L/T tuşlarıyla bulunabilmeli."""

    GITHUB_HTML = (
        "<html><body><p>@kullanici commented on this issue.</p>"
        '<p>Reply to this email directly, <a href="https://github.com/ornek/depo/issues/2'
        '#issuecomment-1?utm_campaign=notification-email&amp;utm_medium=email">view it on GitHub</a>, '
        'or <a href="https://github.com/notifications/unsubscribe-auth/ABC">unsubscribe</a>.</p>'
        "</body></html>"
    )

    def test_html_bildirimindeki_baglantilar_metinde_bulunur(self):
        with load_mail_module("text_utils") as metin_araclari:
            duz_metin = metin_araclari.html_temizle(self.GITHUB_HTML)
            baglantilar = metin_araclari.http_baglantilarini_bul(duz_metin)
        adresler = [adres for _b, _s, adres in baglantilar]
        self.assertEqual(
            [
                "https://github.com/ornek/depo/issues/2#issuecomment-1"
                "?utm_campaign=notification-email&utm_medium=email",
                "https://github.com/notifications/unsubscribe-auth/ABC",
            ],
            adresler,
        )
        for baslangic, bitis, adres in baglantilar:
            self.assertEqual(adres, duz_metin[baslangic:bitis])


if __name__ == "__main__":
    unittest.main()
