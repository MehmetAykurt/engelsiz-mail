# -*- coding: utf-8 -*-
"""Aşama 1: Konuşma görünümü güvenlik düzeltmeleri ve taslak otomatik kayıt yarış durumu testleri."""

from __future__ import annotations

import email.message
import html
import os
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "tests"))

import support  # noqa: E402


class Asama1GuvenlikVeOnarimTestleri(unittest.TestCase):
    def _nvda_stubs(self):
        stubs, sink, _ = support.nvda_module_stubs()
        return stubs, sink

    def test_hata1_otokayit_sururken_iptal_ve_esc_kapatmayi_engeller(self):
        """Hata 1: _sunucu_otokayit_yapiliyor True iken iptal_tiklandi pencereyi kapatmaz; bittiğinde taslağı silip kapatır."""
        stubs, sink = self._nvda_stubs()
        with support.load_mail_module("ui.compose_window", stubs=stubs) as compose_window:
            silinen_taslaklar = []
            pencere = type(
                "FakeComposeWindow",
                (),
                {
                    "_gonderiliyor": False,
                    "_taslak_kaydediliyor": False,
                    "_sunucu_otokayit_yapiliyor": True,
                    "_baslangic_taslak_kimligi": {},
                    "_sunucu_taslak_kimligi": {},
                    "kapandi_mi": False,
                    "taslak_icerigi_var_mi": lambda self: False,
                    "_otokayit_taslagini_sunucudan_sil": lambda self: silinen_taslaklar.append(
                        dict(self._sunucu_taslak_kimligi)
                    ),
                    "_taslak_otokayit_sonrasi_yenile": lambda self: None,
                    "EndModal": lambda self, _ret: setattr(self, "kapandi_mi", True),
                    "iptal_tiklandi": compose_window.YeniPostaPenceresi.iptal_tiklandi,
                },
            )()

            sink.spoken_messages.clear()
            pencere.iptal_tiklandi(pencere)

            # 1) Otokayıt sürerken pencere kapanmamalı ve kullanıcıya bilgi verilmelidir
            self.assertFalse(pencere.kapandi_mi)
            self.assertEqual(silinen_taslaklar, [])
            self.assertTrue(
                any(
                    "kaydediliyor" in str(msg).lower()
                    for msg in sink.spoken_messages
                ),
                f"Beklenen uyarı duyurulmadı. Alınan: {sink.spoken_messages}",
            )

            # 2) Otokayıt tamamlanıp kimlik yazıldıktan sonra iptal edildiğinde sunucu taslağı silinmeli ve pencere kapanmalıdır
            pencere._sunucu_otokayit_yapiliyor = False
            pencere._sunucu_taslak_kimligi = {"uid": "555", "uidvalidity": 1}
            pencere.iptal_tiklandi(pencere)
            self.assertTrue(pencere.kapandi_mi)
            self.assertEqual(silinen_taslaklar, [{"uid": "555", "uidvalidity": 1}])

    def test_hata2_ve_hata3_konusma_html_kacisi_bilgi_ve_groups_io_temizligi(self):
        """Hata 2 ve 3: HTML kaçışı, Bilgi (CC) görünümü ve Groups.io yönlendirme temizliği."""
        stubs, _ = self._nvda_stubs()
        with support.load_mail_module("ui.message_actions", stubs=stubs) as message_actions:
            sahte_satirlar = [
                {
                    "uid": "201",
                    "message_id": 1,
                    "parser_version": 999,
                    "subject": "Grup Tartışması <Önemli>",
                    "sender": '"Ahmet Yılmaz <Yetkili>" <ahmet=ornek.com@groups.io>',
                    "recipients_to": "Mehmet Aykurt <m.aykurt38@gmail.com>",
                    "recipients_cc": "Asya Aykurt <asya@ornek.com>",
                    "reply_to": "",
                    "date_header": "Thu, 12 Nov 2026 10:00:00 +0300",
                    "plain_text": "Merhaba Mehmet, <https://ornek.com> bağlantısına ve a < b > c formülüne bakın.",
                    "html_text": "",
                    "has_attachments": 0,
                    "rfc_message_id": "<msg1@ornek.com>",
                    "references_header": "",
                }
            ]
            message_actions.ayarlari_yukle = lambda: {
                "eposta": "m.aykurt38@gmail.com",
                "gorunen_ad": "Mehmet Aykurt",
            }
            message_actions.konusma_mesajlarini_listele = (
                lambda eposta, klasor, tid: sahte_satirlar
            )
            message_actions.mesaji_yerelde_okundu_yap = lambda *a, **k: None
            message_actions.guvenli_call_after = lambda _self, fn, *a, **k: fn(*a, **k)

            acilan_veriler = []
            dummy_self = type(
                "DummyWindow",
                (),
                {
                    "mesaji_listede_okundu_yap": lambda _s, uid: None,
                    "okuma_penceresini_ac": lambda _s, veri: acilan_veriler.append(veri),
                    "ekleri_indirmeyi_baslat": message_actions.ekleri_indirmeyi_baslat,
                },
            )()

            message_actions.sunucudan_konusma_icerigi_indir(
                dummy_self, "thread-123", ["201"], "INBOX"
            )
            self.assertEqual(len(acilan_veriler), 1)
            veri = acilan_veriler[0]

            html_icerik = veri["html_icerik"]
            duz_icerik = veri["icerik"]

            # Hata 2 Doğrulaması: Bilgi (CC) hem düz hem HTML metinde olmalı
            self.assertIn("Bilgi:", duz_icerik)
            self.assertIn("Bilgi:", html_icerik)
            self.assertIn("Asya", html_icerik)

            # Hata 2 Doğrulaması: HTML kaçışı uygulanmış olmalı, ham etiketler korunmalı
            self.assertIn("&lt;Yetkili&gt;", html_icerik)
            self.assertIn("&lt;https://ornek.com&gt;", html_icerik)
            self.assertIn("a &lt; b &gt; c", html_icerik)
            self.assertNotIn("<Yetkili>", html_icerik)
            self.assertNotIn("<https://ornek.com>", html_icerik)

            # Hata 3 Doğrulaması: groups.io e-posta adresi ve yanıt adresi temizlenmeli
            self.assertEqual(veri["kimden_adres"], "ahmet@ornek.com")
            self.assertEqual(veri["yanit_adresi"], "ahmet@ornek.com")

            # Ek indirici işlev ve öznitelikler tanımlı olmalı
            self.assertEqual(veri["ekleri_indirici"].__func__, message_actions.ekleri_indirmeyi_baslat)

    def test_hata4_konusma_butun_iletilerdeki_ekleri_indirir(self):
        """Hata 4: Konuşmada ilk ileti ekli son ileti eksiz olsa bile tüm ekler indirilir."""
        stubs, sink = self._nvda_stubs()
        with support.load_mail_module("ui.message_actions", stubs=stubs) as message_actions:
            # uid=100 ekli ileti, uid=101 eksiz yanıt iletisi
            msg_100 = email.message.EmailMessage()
            msg_100["Subject"] = "Belgeler"
            msg_100.set_content("Rapor dosyası ektedir.")
            msg_100.add_attachment(
                b"%PDF-1.4 TEST-DATA",
                maintype="application",
                subtype="pdf",
                filename="faaliyet_raporu.pdf",
            )
            raw_100 = msg_100.as_bytes()

            msg_101 = email.message.EmailMessage()
            msg_101["Subject"] = "Re: Belgeler"
            msg_101.set_content("Teşekkürler, aldım.")
            raw_101 = msg_101.as_bytes()

            sunucu_iletileri = {"100": raw_100, "101": raw_101}
            cekilen_uidler = []

            class SahteImapBaglantisi:
                def __init__(self, _ayarlar):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def select(self, klasor, readonly=True):
                    return "OK", [b"2"]

                def uid(self, komut, hedef_uid, *args):
                    if komut == "FETCH":
                        istek = " ".join(str(a) for a in args)
                        uid_str = str(hedef_uid)
                        cekilen_uidler.append(uid_str)
                        raw = sunucu_iletileri[uid_str]
                        if "RFC822.SIZE" in istek:
                            return "OK", [(b"1 (RFC822.SIZE " + str(len(raw)).encode() + b")", b"")]
                        return "OK", [(b"1 (BODY[] {" + str(len(raw)).encode() + b"}", raw)]
                    return "OK", []

            message_actions.ayarlari_yukle = lambda: {"eposta": "m.aykurt38@gmail.com"}
            message_actions.ImapBaglantisi = SahteImapBaglantisi
            message_actions.guvenli_call_after = lambda _self, fn, *a, **k: fn(*a, **k)

            konusma_verisi = {
                "id": "101",
                "ids": ["101", "100"],
                "konusma_mi": True,
                "klasor": "INBOX",
                "ekler": [],
                "ekler_eksik": True,
                "ekler_eksik_uidler": ["100"],
            }

            with tempfile.TemporaryDirectory() as tmpdir:
                sink.spoken_messages.clear()
                message_actions._ekleri_sunucudan_indir_ve_kaydet(
                    object(), konusma_verisi, tmpdir
                )
                kaydedilen_dosyalar = [p.name for p in Path(tmpdir).iterdir()]
                son_mesaj = sink.spoken_messages[-1] if sink.spoken_messages else ""

                # 100 numaralı ekli iletinin sunucudan çekilip faaliyet_raporu.pdf olarak kaydedildiği doğrulanır
                self.assertIn("100", cekilen_uidler)
                self.assertIn("faaliyet_raporu.pdf", kaydedilen_dosyalar)
                self.assertTrue(
                    any("kaydedildi" in str(msg) for msg in sink.spoken_messages),
                    f"Başarı mesajı bulunamadı. Alınan: {sink.spoken_messages}",
                )


if __name__ == "__main__":
    unittest.main()
