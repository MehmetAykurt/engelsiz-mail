# -*- coding: utf-8 -*-
"""Spam klasöründen 'Spam değil' ile Gelen Kutusuna taşıma testleri."""

from __future__ import annotations

import unittest

from support import load_mail_module, module


class SpamNotSpamTests(unittest.TestCase):
    def _load_gmail_actions(self, store_calls, expunge_calls):
        def fake_store(imap, uidler, islem, etiket, hata_mesaji):
            store_calls.append((uidler, islem, etiket))
            return True

        def fake_expunge(imap, uidler, hata_mesaji=""):
            expunge_calls.append(uidler)
            return True

        stubs = {
            "mail.folders": module(
                "mail.folders",
                VARSAYILAN_KLASOR_HARITASI={
                    "Gelen Kutusu": "INBOX",
                    "Spam": "[Gmail]/Spam",
                    "Çöp Kutusu": "[Gmail]/Trash",
                    "Tüm Postalar": "[Gmail]/All Mail",
                    "Taslaklar": "[Gmail]/Drafts",
                },
                imap_klasor_adi_hazirla=lambda ad: f'"{ad}"',
            ),
            "mail.imap_client": module(
                "mail.imap_client",
                imap_gmail_etiket_store=fake_store,
                imap_uidleri_kaynak_klasorden_cikar=fake_expunge,
            ),
        }
        return load_mail_module("gmail_actions", stubs=stubs)

    def test_spam_not_spam_adds_inbox_and_removes_spam_without_expunge(self):
        store_calls = []
        expunge_calls = []
        with self._load_gmail_actions(store_calls, expunge_calls) as ga:
            ok = ga.gmail_spamdan_cikar_ve_gelen_kutusuna_al(object(), "10,11")
            self.assertTrue(ok)
            self.assertEqual(
                [("10,11", "+", "\\Inbox"), ("10,11", "-", "\\Spam")],
                store_calls,
            )
            self.assertEqual([], expunge_calls)

    def test_move_from_spam_also_removes_spam_label_safely(self):
        store_calls = []
        expunge_calls = []
        harita = {
            "Gelen Kutusu": "INBOX",
            "Spam": "[Gmail]/Spam",
            "Çöp Kutusu": "[Gmail]/Trash",
            "Tüm Postalar": "[Gmail]/All Mail",
            "Taslaklar": "[Gmail]/Drafts",
        }
        with self._load_gmail_actions(store_calls, expunge_calls) as ga:
            self.assertFalse(
                ga.kaynak_etiketi_kaldirilabilir_mi("[Gmail]/Spam", harita, [], "Spam", "Spam")
            )
            ga.gmail_etiket_ekle_ve_kaynak_kaldir(
                object(),
                "25",
                "\\Inbox",
                "[Gmail]/Spam",
                "h1",
                "h2",
                harita,
                [],
                "Spam",
            )
            self.assertEqual(
                [("25", "+", "\\Inbox"), ("25", "-", "\\Spam")],
                store_calls,
            )
            self.assertEqual([], expunge_calls)


if __name__ == "__main__":
    unittest.main()
