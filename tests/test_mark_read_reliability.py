# -*- coding: utf-8 -*-
"""Grup/konuşma okundu işaretleme, klasör sayacı düşürme ve IMAP yeniden deneme testleri."""

from __future__ import annotations

import types
import unittest
from unittest import mock

from support import FakeWx, load_mail_module, module, nvda_module_stubs


class MarkReadReliabilityTests(unittest.TestCase):
    def test_grup_konusma_ekli_satirda_okunmamis_etiketi_ve_is_seen_temizlenir(self):
        fake_wx = FakeWx()
        stubs = {
            **nvda_module_stubs()[0],
            "wx": fake_wx,
            "mail.ui.folder_view": module("mail.ui.folder_view", LISTE_MODU_EPOSTA="eposta"),
        }
        with load_mail_module("ui.virtual_list", stubs=stubs) as vl:
            stubs["mail.ui.virtual_list"] = vl
            with load_mail_module("ui.message_list", stubs=stubs) as ml:
                liste = vl.SanalListe(None)
                mesaj = {
                    "id": "502",
                    "ids": ["502", "501", "500"],
                    "konusma_mi": True,
                    "is_seen": False,
                    "okunmamis_sayisi": 2,
                    "ek_var": True,
                    "kimden": "Eki var. 2 okunmamış, Grup Üyesi, 3 e-posta",
                    "liste_gosterim": "2 okunmamış, Grup Üyesi, 3 e-posta",
                }
                liste.satirlari_ayarla(
                    [("Eki var. 2 okunmamış, Grup Üyesi, 3 e-posta", "Duyuru", "Bugün 12:30", "")]
                )
                liste.refreshed_items.clear()

                pencere = types.SimpleNamespace(
                    liste=liste,
                    mailler=[mesaj],
                    isaretliler=set(),
                    okunmadi_etiketini_kaldir=lambda m: str(m or "").replace("[Okunmadı] ", "", 1),
                    mesaj_liste_gosterimi=lambda m: ml.mesaj_liste_gosterimi(None, m),
                )

                ml.mesaji_listede_okundu_yap(pencere, "501")
                self.assertTrue(mesaj["is_seen"])
                self.assertEqual(0, mesaj["okunmamis_sayisi"])
                self.assertNotIn("okunmamış", mesaj["kimden"])
                self.assertNotIn("okunmamış", mesaj["liste_gosterim"])
                self.assertEqual("Eki var. Grup Üyesi, 3 e-posta", liste.GetItemText(0, 0))
                self.assertEqual([0], liste.refreshed_items)

    def test_okunmamis_sayacini_yerelde_dusur_ve_sifirin_altina_inmez(self):
        fake_wx = FakeWx()
        stubs = {
            **nvda_module_stubs()[0],
            "wx": fake_wx,
            "mail.ui.folder_view": module("mail.ui.folder_view", LISTE_MODU_EPOSTA="eposta"),
        }
        with load_mail_module("ui.virtual_list", stubs=stubs) as vl:
            stubs["mail.ui.virtual_list"] = vl
            with load_mail_module("ui.message_list", stubs=stubs) as ml:
                guncellenen = []
                pencere = types.SimpleNamespace(
                    _klasor_sayisi_cache={
                        "Gelen Kutusu": {"messages": 20, "unseen": 2},
                        "Tüm Postalar": {"messages": 100, "unseen": 5},
                    },
                    klasor_sayilarini_gorunumde_guncelle=lambda kats: guncellenen.extend(kats),
                )

                self.assertTrue(ml.okunmamis_sayacini_yerelde_dusur(pencere, "Gelen Kutusu", 2))
                self.assertEqual(0, pencere._klasor_sayisi_cache["Gelen Kutusu"]["unseen"])
                self.assertEqual(3, pencere._klasor_sayisi_cache["Tüm Postalar"]["unseen"])
                self.assertEqual(["Gelen Kutusu", "Tüm Postalar"], guncellenen)

                # Zaten 0 olan Gelen Kutusu negatif olmaz.
                self.assertTrue(ml.okunmamis_sayacini_yerelde_dusur(pencere, "Gelen Kutusu", 10))
                self.assertEqual(0, pencere._klasor_sayisi_cache["Gelen Kutusu"]["unseen"])
                self.assertEqual(0, pencere._klasor_sayisi_cache["Tüm Postalar"]["unseen"])

    def test_sunucuda_okundu_isaretle_gecici_hatada_yeniden_dener(self):
        denemeler = []

        class FakeImapCtx:
            def __init__(self, _ayarlar):
                pass

            def __enter__(self):
                denemeler.append(1)
                if len(denemeler) == 1:
                    raise OSError("geçici ağ kesintisi")
                return self

            def __exit__(self, *args):
                return False

            def select(self, klasor, readonly=False):
                return ("OK", [b"1"])

            def uid(self, cmd, uids, flags_cmd, flags):
                self.son_uid = (cmd, uids, flags_cmd, flags)
                denemeler.append(uids)
                return ("OK", [b""])

        fake_wx = FakeWx()
        fake_wx.Dialog = object
        stubs = {
            **nvda_module_stubs()[0],
            "wx": fake_wx,
            "mail.ui.folder_view": module("mail.ui.folder_view", LISTE_MODU_EPOSTA="eposta"),
            "mail.ui.message_view": module("mail.ui.message_view", MesajOkumaPenceresi=object),
            "mail.ui.compose_window": module("mail.ui.compose_window", YeniPostaPenceresi=object),
        }
        with load_mail_module("ui.message_actions", stubs=stubs) as ma:
            with mock.patch.object(ma, "ImapBaglantisi", FakeImapCtx), mock.patch.object(ma.time, "sleep", return_value=None):
                ok = ma._sunucuda_okundu_isaretle({}, "INBOX", ["10", "11", "10"], "test hata")
            self.assertTrue(ok)
            self.assertIn("10,11", denemeler)


if __name__ == "__main__":
    unittest.main()
