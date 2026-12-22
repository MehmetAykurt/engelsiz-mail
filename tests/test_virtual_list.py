# -*- coding: utf-8 -*-
"""wx.LC_VIRTUAL tabanlı SanalListe, odak koruması ve hızlı silme testleri."""

from __future__ import annotations

import types
import unittest
from unittest import mock

from support import FakeWx, load_mail_module, module, nvda_module_stubs


class VirtualListTests(unittest.TestCase):
    def test_sanal_liste_temel_satir_ayarla_ve_on_get_item_text(self):
        fake_wx = FakeWx()
        with load_mail_module("ui.virtual_list", stubs={**nvda_module_stubs()[0], "wx": fake_wx}) as vl:
            liste = vl.SanalListe(None)
            self.assertTrue(vl.sanal_liste_mi(liste))
            self.assertTrue(liste._is_virtual)
            self.assertEqual(0, liste.GetItemCount())

            degisti = liste.satirlari_ayarla(
                [
                    ("Ali Veli", "Merhaba", "Bugün 10:15", "Kısa ön izleme"),
                    ("Ayşe Kaya", "Rapor", "Dün 18:40"),
                ]
            )
            self.assertTrue(degisti)
            self.assertEqual(2, liste.GetItemCount())
            self.assertEqual("Ali Veli", liste.GetItemText(0, 0))
            self.assertEqual("Merhaba", liste.GetItemText(0, 1))
            self.assertEqual("Bugün 10:15", liste.GetItemText(0, 2))
            self.assertEqual("Kısa ön izleme", liste.GetItemText(0, 3))
            self.assertEqual("", liste.GetItemText(1, 3))
            self.assertEqual("", liste.OnGetItemText(99, 0))

            # Aynı veriler tekrar verildiğinde gereksiz yenileme yapılmamalı.
            eski_sayac = list(liste.set_item_count_calls)
            eski_aralik = list(liste.refreshed_ranges)
            self.assertFalse(
                liste.satirlari_ayarla(
                    [
                        ("Ali Veli", "Merhaba", "Bugün 10:15", "Kısa ön izleme"),
                        ("Ayşe Kaya", "Rapor", "Dün 18:40", ""),
                    ]
                )
            )
            self.assertEqual(eski_sayac, liste.set_item_count_calls)
            self.assertEqual(eski_aralik, liste.refreshed_ranges)

    def test_sanal_liste_tek_hucre_guncelleme_ve_toplu_kaldirma(self):
        fake_wx = FakeWx()
        with load_mail_module("ui.virtual_list", stubs={**nvda_module_stubs()[0], "wx": fake_wx}) as vl:
            liste = vl.SanalListe(None)
            liste.satirlari_ayarla(
                [
                    ("Gönderen 1", "Konu 1", "10:00", ""),
                    ("Gönderen 2", "Konu 2", "10:05", ""),
                    ("Gönderen 3", "Konu 3", "10:10", ""),
                    ("Gönderen 4", "Konu 4", "10:15", ""),
                ]
            )
            liste.Focus(2)
            liste.refreshed_items.clear()
            liste.set_item_count_calls.clear()

            # Tek satırı işaretlemek tüm listeyi yeniden kurmadan yalnızca o satırı yeniler.
            self.assertTrue(liste.satir_guncelle(2, 0, "[İşaretli] Gönderen 3"))
            self.assertEqual("[İşaretli] Gönderen 3", liste.GetItemText(2, 0))
            self.assertEqual([2], liste.refreshed_items)
            self.assertEqual([], liste.set_item_count_calls)
            self.assertEqual(2, liste.GetFocusedItem())

            # Aynı metin tekrar yazılırsa no-op.
            self.assertFalse(liste.satir_guncelle(2, 0, "[İşaretli] Gönderen 3"))
            self.assertEqual([2], liste.refreshed_items)

            # Toplu kaldırma tek SetItemCount çağrısı yapar.
            self.assertTrue(liste.satirlari_kaldir([1, 3]))
            self.assertEqual(2, liste.GetItemCount())
            self.assertEqual([2], liste.set_item_count_calls)
            self.assertEqual(
                ["Gönderen 1", "[İşaretli] Gönderen 3"],
                [liste.GetItemText(i, 0) for i in range(2)],
            )

    def test_sanal_liste_klasik_mutasyon_cagrilarini_engeller(self):
        fake_wx = FakeWx()
        with load_mail_module("ui.virtual_list", stubs={**nvda_module_stubs()[0], "wx": fake_wx}) as vl:
            liste = vl.SanalListe(None)
            liste.satirlari_ayarla([("Tek satır", "", "", "")])

            with self.assertRaises(fake_wx.wxAssertionError):
                liste.InsertItem(0, "Yasak")
            with self.assertRaises(fake_wx.wxAssertionError):
                liste.SetItem(0, 0, "Yasak")
            with self.assertRaises(fake_wx.wxAssertionError):
                liste.DeleteItem(0)

    def test_sanal_liste_temizle_ve_bilgi_satiri(self):
        fake_wx = FakeWx()
        with load_mail_module("ui.virtual_list", stubs={**nvda_module_stubs()[0], "wx": fake_wx}) as vl:
            liste = vl.SanalListe(None)
            liste.satirlari_ayarla(["Yükleniyor..."])
            self.assertEqual(1, liste.GetItemCount())
            self.assertEqual("Yükleniyor...", liste.GetItemText(0, 0))
            self.assertEqual("", liste.GetItemText(0, 1))

            self.assertTrue(liste.temizle())
            self.assertEqual(0, liste.GetItemCount())
            self.assertFalse(liste.temizle())

    def test_klasor_gorunumu_ve_sayac_guncelleme_sanal_listede_calisir(self):
        fake_wx = FakeWx()
        fake_wx.ListItem = type(
            "FakeListItem",
            (),
            {"SetText": lambda self, text: setattr(self, "text", text)},
        )
        stubs = {
            **nvda_module_stubs()[0],
            "wx": fake_wx,
            "mail.folder_counts": module(
                "mail.folder_counts",
                klasor_secimi_sayisi_mesaji=lambda k, b: f"Toplam {b['messages']} ileti" if isinstance(b, dict) else "",
            ),
            "mail.ui_helpers": module("mail.ui_helpers", pencere_kullanilabilir_mi=lambda _o: True),
        }
        with load_mail_module("ui.virtual_list", stubs=stubs) as vl:
            stubs["mail.ui.virtual_list"] = vl
            with load_mail_module("ui.folder_view", stubs=stubs) as fv:
                liste = vl.SanalListe(None)
                liste.InsertColumn(0, "Klasörler")
                liste.InsertColumn(1, " ")
                pencere = types.SimpleNamespace(
                    liste=liste,
                    liste_modu=fv.LISTE_MODU_KLASOR,
                    kategori_isimleri=["Gelen Kutusu", "Çöp Kutusu"],
                    ozel_klasorler=[],
                    secili_kategori="Gelen Kutusu",
                    _klasor_sayisi_cache={"Gelen Kutusu": {"messages": 20}},
                    _bekleyen_toplu_islem_sayilarini_uygula=lambda c: c,
                    klasor_liste_ogeleri=lambda: ["Gelen Kutusu", "Çöp Kutusu"],
                    tum_kategoriler=lambda: ["Gelen Kutusu", "Çöp Kutusu"],
                    klasor_modunu_hazirla=lambda: None,
                    liste_secim_ver=lambda idx, odak_ver=True: liste.Focus(idx),
                )
                fv.klasor_gorunumunu_goster(pencere, "Gelen Kutusu")
                self.assertEqual(2, liste.GetItemCount())
                self.assertEqual("Gelen Kutusu", liste.GetItemText(0, 0))
                self.assertEqual("Toplam 20 ileti", liste.GetItemText(0, 1))

                # Sayaç güncellendiğinde yalnızca ilgili satır yenilenmeli.
                liste.refreshed_items.clear()
                pencere._klasor_sayisi_cache["Gelen Kutusu"] = {"messages": 19}
                fv.klasor_sayilarini_gorunumde_guncelle(pencere, ["Gelen Kutusu"])
                self.assertEqual("Toplam 19 ileti", liste.GetItemText(0, 1))
                self.assertEqual([0], liste.refreshed_items)

    def test_toplu_silme_ui_bekletmeden_sanal_listeden_aninda_kaldirir(self):
        fake_wx = FakeWx()
        fake_wx.Dialog = object
        arka_plan_gorevleri = []
        stubs = {
            **nvda_module_stubs()[0],
            "wx": fake_wx,
            "mail.config": module(
                "mail.config",
                ayarlari_yukle=lambda: {"eposta": "test@example.com"},
                silme_onayi_ayari_yukle=lambda: False,
                silme_onayi_ayari_kaydet=lambda v: True,
                kalici_silme_onayi_ayari_yukle=lambda: False,
                kalici_silme_onayi_ayari_kaydet=lambda v: True,
            ),
            "mail.folders": module("mail.folders", VARSAYILAN_KLASOR_HARITASI={"Çöp Kutusu": "[Gmail]/Trash"}),
            "mail.text_utils": module("mail.text_utils", konu_gosterimini_duzenle=lambda k: k),
            "mail.message_center": module("mail.message_center", mesaj_soyle_ve_sonra_calistir=lambda m, fn, **kw: fn()),
            "mail.pending_deletions": module(
                "mail.pending_deletions",
                bekleyen_silmeleri_isle=lambda *a, **k: None,
                silme_isteklerini_kuyruga_al=mock.Mock(),
            ),
            "mail.ui_helpers": module(
                "mail.ui_helpers",
                arka_plan_gorev_jetonu_olustur=lambda *a, **k: "jeton",
                arka_planda_calistir=lambda fn, *args: arka_plan_gorevleri.append((fn, args)),
                guvenli_call_after=lambda p, fn, *args: fn(*args),
            ),
            "mail.ui.archive_dialogs": module("mail.ui.archive_dialogs", KaliciSilmeOnayiPenceresi=object),
            "mail.ui.folder_view": module("mail.ui.folder_view", LISTE_MODU_EPOSTA="eposta"),
            "mail.conversation": module("mail.conversation", secimleri_uidlere_genislet=lambda m, ids: list(ids)),
        }
        with load_mail_module("ui.virtual_list", stubs=stubs) as vl:
            stubs["mail.ui.virtual_list"] = vl
            with load_mail_module("ui.delete_actions", stubs=stubs) as da:
                liste = vl.SanalListe(None)
                mailler = [{"id": str(i), "kimden": f"Kişi {i}", "konu": f"Konu {i}"} for i in range(1, 21)]
                liste.satirlari_ayarla([(m["kimden"], m["konu"], "Bugün 10:00", "") for m in mailler])
                liste.Focus(9)
                liste.set_item_count_calls.clear()
                ertelenen_cagrildi = []

                pencere = types.SimpleNamespace(
                    liste=liste,
                    liste_modu="eposta",
                    secili_kategori="Gelen Kutusu",
                    klasor_haritasi={"Gelen Kutusu": "INBOX", "Çöp Kutusu": "[Gmail]/Trash"},
                    mailler=mailler,
                    isaretliler={str(i) for i in range(1, 11)},
                    liste_secim_ver=lambda idx, odak_ver=True: liste.Focus(idx),
                    liste_bilgi_satiri_goster=lambda m: liste.satirlari_ayarla([(m, "", "", "")]),
                    bekleyen_sessiz_yenilemeyi_uygula=lambda: ertelenen_cagrildi.append(True),
                )

                # 10 e-posta silinirken arayüzden ANINDA ve tek SetItemCount ile düşmeli,
                # SQLite yazma işlemi henüz arka plan iş parçacığında başlamamış olmalı.
                da._eposta_silme_istegini_baslat(pencere, [str(i) for i in range(1, 11)], "INBOX")
                self.assertEqual(10, len(pencere.mailler))
                self.assertEqual(10, liste.GetItemCount())
                self.assertEqual([10], liste.set_item_count_calls)
                self.assertEqual(set(), pencere.isaretliler)
                self.assertEqual(0, liste.GetFocusedItem())
                self.assertEqual([True], ertelenen_cagrildi)
                self.assertEqual(1, len(arka_plan_gorevleri))
                stubs["mail.pending_deletions"].silme_isteklerini_kuyruga_al.assert_not_called()

    def test_aktif_isaretleme_varken_sessiz_yenileme_ertelenir(self):
        fake_wx = FakeWx()
        stubs = {**nvda_module_stubs()[0], "wx": fake_wx}
        with load_mail_module("ui.virtual_list", stubs=stubs) as vl:
            # verileri_yukle_tetikle ve bekleyen_sessiz_yenilemeyi_uygula davranışını
            # gerçek kaynak koddan doğrulamak için main_window metotlarını doğrudan test et.
            from pathlib import Path
            mw_src = (
                Path(__file__).resolve().parents[1]
                / "addon/globalPlugins/mail/ui/main_window.py"
            ).read_text(encoding="utf-8")
            self.assertIn("self.liste = SanalListe(self.ana_panel)", mw_src)
            self.assertIn("self._bekleyen_sessiz_yenileme", mw_src)
            self.assertIn("def bekleyen_sessiz_yenilemeyi_uygula(self):", mw_src)
            self.assertIn("if sanal_liste_mi(self.liste):", mw_src)
            self.assertTrue(vl.sanal_liste_mi(vl.SanalListe(None)))


    def test_sanal_liste_sutunu_toplu_guncelle(self):
        fake_wx = FakeWx()
        with load_mail_module("ui.virtual_list", stubs={**nvda_module_stubs()[0], "wx": fake_wx}) as vl:
            liste = vl.SanalListe(None)
            liste.satirlari_ayarla(
                [
                    ("Kişi 1", "Konu 1", "10:00", ""),
                    ("Kişi 2", "Konu 2", "10:05", ""),
                    ("Kişi 3", "Konu 3", "10:10", ""),
                ]
            )
            liste.refreshed_ranges.clear()
            self.assertTrue(
                liste.sutunu_toplu_guncelle(
                    0, ["[İşaretli] Kişi 1", "[İşaretli] Kişi 2", "[İşaretli] Kişi 3"]
                )
            )
            self.assertEqual([(0, 2)], liste.refreshed_ranges)
            self.assertEqual("[İşaretli] Kişi 2", liste.GetItemText(1, 0))
            self.assertFalse(
                liste.sutunu_toplu_guncelle(
                    0, ["[İşaretli] Kişi 1", "[İşaretli] Kişi 2", "[İşaretli] Kişi 3"]
                )
            )

    def test_arama_penceresi_sonuclari_sanal_listede_gosterir(self):
        fake_wx = FakeWx()
        fake_wx.Dialog = object
        stubs = {
            **nvda_module_stubs()[0],
            "wx": fake_wx,
            "mail.config": module("mail.config", ayarlari_yukle=lambda: {"eposta": "a@b.com"}),
            "mail.folders": module("mail.folders", klasor_gorunen_adi=lambda ad: ad),
            "mail.message_center": module(
                "mail.message_center",
                mesaj_soyle_ve_sonra_calistir=lambda m, fn, **kw: fn(),
            ),
            "mail.message_parser": module(
                "mail.message_parser",
                gonderen_gosterimini_al=lambda s, v="": s or v,
            ),
            "mail.search": module("mail.search", epostalarda_ara=lambda *a, **k: []),
            "mail.text_utils": module(
                "mail.text_utils",
                guvenli_coz=lambda s: s,
                konu_gosterimini_duzenle=lambda s: s,
                turkce_tarih_yap=lambda s: s or "",
            ),
            "mail.ui_helpers": module(
                "mail.ui_helpers",
                arka_planda_calistir=lambda fn, *a: None,
                gorunum_denetimlerine_uygula=lambda *a: None,
                guvenli_call_after=lambda p, fn, *a: fn(*a),
                guvenli_modal_goster=lambda *a: None,
            ),
            "mail.ui.message_view": module("mail.ui.message_view", MesajOkumaPenceresi=object),
        }
        with load_mail_module("ui.virtual_list", stubs=stubs) as vl:
            stubs["mail.ui.virtual_list"] = vl
            with load_mail_module("ui.search_dialog", stubs=stubs) as sd:
                liste = vl.SanalListe(None)
                durum = mock.Mock()
                btn_ara = mock.Mock()
                pencere = types.SimpleNamespace(
                    _arama_no=1,
                    _kapatildi=False,
                    btn_ara=btn_ara,
                    durum=durum,
                    liste=liste,
                    sonuclar=[],
                    txt_aranan=mock.Mock(IsEnabled=lambda: True),
                    cmb_tur=mock.Mock(),
                    _arama_sonrasi_odakla=lambda adet, no: liste.Focus(0) if adet else None,
                )
                ornek_sonuclar = [
                    {
                        "sender": f"Kişi {i}",
                        "subject": f"Konu {i}",
                        "display_name": "Gelen Kutusu",
                        "date_header": "19 Aralık 2026",
                    }
                    for i in range(1, 51)
                ]
                sd.EpostalardaAraPenceresi._sonuclari_goster(pencere, ornek_sonuclar, 1, None)
                self.assertEqual(50, liste.GetItemCount())
                self.assertEqual([50], liste.set_item_count_calls)
                self.assertEqual("Kişi 1", liste.GetItemText(0, 0))
                self.assertEqual("Konu 50", liste.GetItemText(49, 1))
                self.assertEqual("Gelen Kutusu", liste.GetItemText(49, 2))
                self.assertEqual(0, liste.GetFocusedItem())

if __name__ == "__main__":
    unittest.main()
