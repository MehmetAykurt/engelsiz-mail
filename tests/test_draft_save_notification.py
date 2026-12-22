# -*- coding: utf-8 -*-
"""Taslak kaydetme sonrası bildirimin pencere kapanmadan okunmasını doğrular."""

from __future__ import annotations

import unittest

from support import load_mail_module, module


class DraftSaveNotificationTests(unittest.TestCase):
    @staticmethod
    def _compose_stubs(message_center, window_usable=None):
        class Dialog:
            pass

        usable_fn = window_usable or (lambda *_a, **_k: True)
        return {
            "wx": module("wx", Dialog=Dialog, ID_OK=5100),
            "gui": module("gui"),
            "ui": module("ui", message=lambda _metin: None),
            "mail.config": module(
                "mail.config",
                ayarlari_yukle=lambda: {},
                adres_otomatik_kaydet_ayari_yukle=lambda: False,
            ),
            "mail.contacts": module(
                "mail.contacts",
                adres_anahtari=lambda adres: str(adres or "").casefold(),
                kisileri_yukle=lambda: [],
                rehbere_ekle=lambda _adres: None,
                rehberi_yukle=lambda: [],
            ),
            "mail.errors": module("mail.errors", MailHatasi=Exception),
            "mail.folders": module(
                "mail.folders",
                taslak_klasor_adaylarini_temizle=lambda _deger: [],
            ),
            "mail.draft_service": module(
                "mail.draft_service",
                taslagi_sunucuya_kaydet=lambda *a, **k: None,
            ),
            "mail.logger": module("mail.logger", hata_kaydet=lambda *a, **k: None),
            "mail.message_center": module(
                "mail.message_center",
                mesaj_soyle_ve_sonra_calistir=message_center,
            ),
            "mail.message_parser": module(
                "mail.message_parser",
                adres_basligini_duzenle=lambda deger: str(deger or ""),
            ),
            "mail.smtp_client": module(
                "mail.smtp_client",
                eposta_mesaji_olustur=lambda *a, **k: None,
                smtp_ssl_ile_gonder=lambda *a, **k: None,
            ),
            "mail.text_utils": module(
                "mail.text_utils",
                guvenli_coz=lambda deger: str(deger or ""),
            ),
            "mail.ui_helpers": module(
                "mail.ui_helpers",
                arka_plan_gorev_jetonu_olustur=lambda *a, **k: None,
                arka_plan_gorevlerini_gecersiz_kil=lambda *a, **k: None,
                arka_planda_calistir=lambda *a, **k: None,
                gorev_icin_guvenli_call_after=lambda *a, **k: None,
                gorunum_denetimlerine_uygula=lambda *a, **k: None,
                pencere_kullanilabilir_mi=usable_fn,
            ),
            "mail.validators": module(
                "mail.validators",
                alici_basligini_cozumle=lambda _deger: ([], []),
            ),
            "mail.ui.contacts_window": module(
                "mail.ui.contacts_window",
                KisiSecPenceresi=object,
            ),
        }

    def test_draft_save_success_speaks_before_callback_and_close(self):
        events = []
        pending_callbacks = []

        def message_center(text, callback, **kwargs):
            events.append(("message", text, kwargs.get("ad")))
            pending_callbacks.append(callback)

        stubs = self._compose_stubs(message_center)
        with load_mail_module("ui.compose_window", stubs=stubs) as compose_window:
            window = compose_window.YeniPostaPenceresi.__new__(
                compose_window.YeniPostaPenceresi
            )
            window.taslak_durumu_al = lambda: ("a", "b")
            window.taslak_kaydet_callback = lambda: events.append(("post_save",))
            window.EndModal = lambda code: events.append(("close", code))

            window.taslak_kaydetme_basarili(
                {
                    "kimlik": {"uid": "42"},
                    "klasor": "[Gmail]/Taslaklar",
                    "eski_taslak_silindi": True,
                }
            )

            self.assertEqual(
                [
                    (
                        "message",
                        "Taslak Gmail'in Taslaklar klasörüne kaydedildi.",
                        "Taslak kaydetme sonucu",
                    )
                ],
                events,
            )
            self.assertEqual(1, len(pending_callbacks))
            self.assertFalse(window._sunucu_otokayit_yeni_taslak_var)

            pending_callbacks[0]()
            self.assertEqual(
                [
                    (
                        "message",
                        "Taslak Gmail'in Taslaklar klasörüne kaydedildi.",
                        "Taslak kaydetme sonucu",
                    ),
                    ("post_save",),
                    ("close", 5100),
                ],
                events,
            )

    def test_draft_save_warning_included_when_old_draft_remains(self):
        spoken = []
        pending_callbacks = []

        def message_center(text, callback, **kwargs):
            spoken.append(text)
            pending_callbacks.append(callback)

        stubs = self._compose_stubs(message_center)
        with load_mail_module("ui.compose_window", stubs=stubs) as compose_window:
            window = compose_window.YeniPostaPenceresi.__new__(
                compose_window.YeniPostaPenceresi
            )
            window.taslak_durumu_al = lambda: ("a", "b")
            window.taslak_kaydet_callback = None
            closed = []
            window.EndModal = lambda code: closed.append(code)

            window.taslak_kaydetme_basarili({"eski_taslak_silindi": False})

            self.assertEqual(
                [
                    "Taslak Gmail'in Taslaklar klasörüne kaydedildi. "
                    "Önceki taslak da kaldı. Taslaklar klasörünü denetleyin."
                ],
                spoken,
            )
            self.assertEqual([], closed)
            pending_callbacks[0]()
            self.assertEqual([5100], closed)


if __name__ == "__main__":
    unittest.main()
