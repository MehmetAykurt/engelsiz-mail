# -*- coding: utf-8 -*-
"""E-posta listesinde tarih-saat biçimlendirme ve 3. sütun testleri."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from support import load_mail_module, module


class ListDateColumnTests(unittest.TestCase):
    def test_liste_tarihi_bicimlendir_ranges(self):
        with load_mail_module("text_utils") as text_utils:
            yerel_tz = datetime.now().astimezone().tzinfo
            # 17 Aralık 2026 Perşembe 18:00 (yerel saat diliminde)
            simdi = datetime(2026, 12, 17, 18, 0, tzinfo=yerel_tz)

            bugun = datetime(2026, 12, 17, 16, 30, tzinfo=yerel_tz)
            self.assertEqual(
                "Bugün 16:30",
                text_utils.liste_tarihi_bicimlendir(bugun, simdi=simdi),
            )

            dun = datetime(2026, 12, 16, 9, 5, tzinfo=yerel_tz)
            self.assertEqual(
                "Dün 09:05",
                text_utils.liste_tarihi_bicimlendir(dun, simdi=simdi),
            )

            # 3 gün önce: 14 Aralık 2026 Pazartesi
            pazartesi = datetime(2026, 12, 14, 16, 30, tzinfo=yerel_tz)
            self.assertEqual(
                "Pazartesi 16:30",
                text_utils.liste_tarihi_bicimlendir(pazartesi, simdi=simdi),
            )

            # 6 gün önce: 11 Aralık 2026 Cuma (hala son 7 gün içinde)
            cuma = datetime(2026, 12, 11, 8, 15, tzinfo=yerel_tz)
            self.assertEqual(
                "Cuma 08:15",
                text_utils.liste_tarihi_bicimlendir(cuma, simdi=simdi),
            )

            # 7 gün önce: 10 Aralık 2026 (aynı yıl, tam gün+ay+saat)
            eski_ayni_yil = datetime(2026, 12, 10, 14, 45, tzinfo=yerel_tz)
            self.assertEqual(
                "10 Aralık 14:45",
                text_utils.liste_tarihi_bicimlendir(eski_ayni_yil, simdi=simdi),
            )

            # Geçmiş yıl: 14 Aralık 2025
            gecmis_yil = datetime(2025, 12, 14, 16, 30, tzinfo=yerel_tz)
            self.assertEqual(
                "14 Aralık 2025 16:30",
                text_utils.liste_tarihi_bicimlendir(gecmis_yil, simdi=simdi),
            )

            # Boş ve geçersiz girişler
            self.assertEqual("", text_utils.liste_tarihi_bicimlendir("", simdi=simdi))
            self.assertEqual("", text_utils.liste_tarihi_bicimlendir(0, simdi=simdi))
            self.assertEqual("", text_utils.liste_tarihi_bicimlendir("gecersiz", simdi=simdi))

    def test_liste_tarihi_bicimlendir_rfc2822_and_timestamp(self):
        with load_mail_module("text_utils") as text_utils:
            yerel_simdi = datetime.now().astimezone()
            ts = int(yerel_simdi.timestamp())
            beklenen_saat = f"{yerel_simdi.hour:02d}:{yerel_simdi.minute:02d}"
            self.assertEqual(
                f"Bugün {beklenen_saat}",
                text_utils.liste_tarihi_bicimlendir(ts, simdi=yerel_simdi),
            )

            rfc = "Mon, 14 Dec 2025 16:30:00 +0300"
            sonuc = text_utils.liste_tarihi_bicimlendir(
                rfc, simdi=datetime(2026, 12, 17, 18, 0, tzinfo=timezone(timedelta(hours=3)))
            )
            self.assertIn("2025", sonuc)
            self.assertIn("Aralık", sonuc)

    def test_mesaj_liste_tarihi_prefers_date_header_and_falls_back_to_internal_date(self):
        class FakeListItem:
            def __init__(self):
                self.text = ""

            def SetText(self, text):
                self.text = text

        stubs = {
            "wx": module("wx", ListItem=FakeListItem),
            "mail.logger": module("mail.logger", hata_kaydet=lambda *a, **k: None),
            "mail.ui.folder_view": module("mail.ui.folder_view", LISTE_MODU_EPOSTA="eposta"),
        }
        with load_mail_module("ui.message_list", stubs=stubs) as ml:
            # Sadece internal_date varsa onu kullanır
            simdi_ts = int(datetime.now().astimezone().timestamp())
            sonuc_ts = ml.mesaj_liste_tarihi(None, {"internal_date": simdi_ts})
            self.assertTrue(sonuc_ts.startswith("Bugün "))

            # date_header varsa onu kullanır
            sonuc_hdr = ml.mesaj_liste_tarihi(
                None,
                {
                    "date_header": "Mon, 14 Dec 2020 12:00:00 +0000",
                    "internal_date": simdi_ts,
                },
            )
            self.assertIn("2020", sonuc_hdr)

            # Boş mesajda boş metin
            self.assertEqual("", ml.mesaj_liste_tarihi(None, {}))

    def test_eposta_modunu_hazirla_sets_three_columns(self):
        class FakeListItem:
            def __init__(self):
                self.text = ""

            def SetText(self, text):
                self.text = text

        class FakeListCtrl:
            def __init__(self):
                self.name = ""
                self.columns = {}
                self.widths = {}

            def SetName(self, name):
                self.name = name

            def SetColumn(self, idx, item):
                self.columns[idx] = item.text

            def SetColumnWidth(self, idx, width):
                self.widths[idx] = width

        stubs = {
            "wx": module("wx", ListItem=FakeListItem),
            "mail.logger": module("mail.logger", hata_kaydet=lambda *a, **k: None),
            "mail.ui.folder_view": module("mail.ui.folder_view", LISTE_MODU_EPOSTA="eposta"),
        }
        with load_mail_module("ui.message_list", stubs=stubs) as ml:
            class DummyWin:
                secili_kategori = "Gelen Kutusu"
                liste = FakeListCtrl()
                birinci_sutun_basligi = ml.birinci_sutun_basligi
                birinci_sutun_basligini_guncelle = ml.birinci_sutun_basligini_guncelle

            win = DummyWin()
            ml.eposta_modunu_hazirla(win)
            self.assertEqual("Kimden", win.liste.columns[0])
            self.assertEqual("Konu", win.liste.columns[1])
            self.assertEqual("Tarih", win.liste.columns[2])
            self.assertGreater(win.liste.widths[2], 0)


if __name__ == "__main__":
    unittest.main()
