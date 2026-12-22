# -*- coding: utf-8 -*-
"""Kalan iyileştirmeler: SMTP kimlik hatası, ayrılmış dosya adları, readonly seçim."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from support import FakeSMTPFactory, load_mail_module, module  # noqa: E402

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]

LOGGER = module(
    "mail.logger",
    hata_kaydet=lambda *a, **k: None,
    uyari_kaydet=lambda *a, **k: None,
)


class TestSmtpKimlikHatasi(unittest.TestCase):
    def _yukle(self, factory):
        smtplib_mod = factory.as_module()
        return load_mail_module(
            "smtp_client",
            stubs={
                "mail.logger": LOGGER,
                "mail.vendor": module("mail.vendor", smtplib=smtplib_mod),
                "mail.vendor.smtplib": smtplib_mod,
            },
        )

    def test_yanlis_sifrede_587_ikinci_giris_denenmez(self):
        factory = FakeSMTPFactory()
        smtplib_mod = factory.as_module()
        from support import FakeSMTPSession

        oturum = FakeSMTPSession()
        oturum.script("login", smtplib_mod.SMTPAuthenticationError(535, b"hatali sifre"))
        factory.ssl_constructor_results.append(oturum)
        with self._yukle(factory) as smtp:
            with self.assertRaises(smtp.MailHatasi) as yakalanan:
                smtp.smtp_baglanti_denetle("g@example.com", "yanlis")
        self.assertEqual(0, len(factory.starttls_sessions), "587 üzerinden ikinci giriş denenmemeli.")
        self.assertIn("uygulama şifresi", str(yakalanan.exception).lower())

    def test_baglanti_hatasinda_587_yine_denenir(self):
        factory = FakeSMTPFactory()
        factory.ssl_constructor_results.append(OSError("465 kapalı"))
        with self._yukle(factory) as smtp:
            self.assertEqual("587 STARTTLS", smtp.smtp_baglanti_denetle("g@example.com", "s"))


class TestAyrilmisDosyaAdlari(unittest.TestCase):
    def setUp(self):
        cm = load_mail_module("text_utils")
        self.tu = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def test_windows_aygit_adlari_degistirilir(self):
        for ad in ("CON", "con.txt", "NUL", "aux.pdf", "COM1", "LPT9.doc", "PRN"):
            with self.subTest(ad=ad):
                sonuc = self.tu.guvenli_dosya_adi(ad)
                govde = sonuc.split(".")[0].upper()
                self.assertNotIn(govde, {"CON", "NUL", "AUX", "PRN", "COM1", "LPT9"})
                if "." in ad:
                    self.assertTrue(sonuc.endswith("." + ad.split(".", 1)[1]))

    def test_benzer_ama_gecerli_adlar_degismez(self):
        for ad in ("console.txt", "nulled.pdf", "com10.txt", "auxiliary"):
            with self.subTest(ad=ad):
                self.assertEqual(ad, self.tu.guvenli_dosya_adi(ad))


class TestKaynakDenetimleri(unittest.TestCase):
    def test_klasor_listesi_klasoru_salt_okunur_acar(self):
        kaynak = (PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "mailbox_loader.py").read_text(encoding="utf-8")
        self.assertIn("imap.select(aktif_klasor, readonly=True)", kaynak)

    def test_geri_bildirim_penceresi_hesap_adresinin_gonderildigini_soyler(self):
        kaynak = (PROJECT_ROOT / "addon" / "globalPlugins" / "mail" / "ui" / "feedback_dialog.py").read_text(encoding="utf-8")
        self.assertIn("Gmail adresiniz", kaynak)


if __name__ == "__main__":
    unittest.main()
