# -*- coding: utf-8 -*-
"""Engelsiz Mail - Manuel güncelleme denetimi diyalogu ve arka plan akışı."""

try:
    import addonHandler
    addonHandler.initTranslation()
except (ImportError, AttributeError):
    _ = lambda metin: metin

import webbrowser

import ui
import wx

from ..errors import MailHatasi
from ..logger import hata_kaydet
from ..message_center import mesaj_soyle_ve_sonra_calistir
from ..ui_helpers import (
    arka_plan_gorev_jetonu_olustur,
    arka_planda_calistir,
    gorev_icin_guvenli_call_after,
    gorunum_denetimlerine_uygula,
    guvenli_modal_goster,
)
from ..update_checker import (
    guncelleme_bilgisini_getir,
    guvenli_indirme_baglantisi_mi,
)


def guncelleme_ozet_metni_olustur(sonuc):
    """Güncelleme penceresinde okunacak erişilebilir özet metnini oluşturur."""
    mevcut = str(sonuc.get("mevcut_surum", "") or "").strip()
    yeni = str(sonuc.get("yeni_surum", "") or "").strip()
    aciklama = str(sonuc.get("aciklama", "") or "").strip()

    satirlar = [
        _("Engelsiz Mail için yeni bir sürüm mevcut."),
        "",
        _("Mevcut sürüm: {0}").format(mevcut),
        _("Yeni sürüm: {0}").format(yeni),
    ]
    if aciklama:
        satirlar.extend(
            [
                "",
                _("Yenilikler:"),
                aciklama,
            ]
        )
    return "\n".join(satirlar)


class GuncellemeSonucDiyalogu(wx.Dialog):
    """Yeni sürüm bilgilerini gösteren erişilebilir güncelleme penceresi."""

    def __init__(self, parent, sonuc):
        super().__init__(
            parent,
            title=_("Yeni Sürüm Mevcut"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self._sonuc = dict(sonuc or {})
        self._link = str(self._sonuc.get("link", "") or "").strip()

        panel = wx.Panel(self)
        ana_duzen = wx.BoxSizer(wx.VERTICAL)

        etiket = wx.StaticText(panel, label=_("Sürüm bilgileri ve yenilikler:"))
        ana_duzen.Add(etiket, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

        self.bilgi_alani = wx.TextCtrl(
            panel,
            value=guncelleme_ozet_metni_olustur(self._sonuc),
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_WORDWRAP,
            size=(540, 240),
        )
        self.bilgi_alani.SetName(_("Sürüm bilgileri ve yenilikler"))
        ana_duzen.Add(self.bilgi_alani, 1, wx.ALL | wx.EXPAND, 10)

        dugme_duzeni = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_indir = wx.Button(panel, label=_("&İndir"))
        self.btn_kopyala = wx.Button(panel, label=_("Bağlantıyı &Kopyala"))
        self.btn_kapat = wx.Button(panel, wx.ID_CANCEL, label=_("&Kapat"))

        self.btn_indir.Bind(wx.EVT_BUTTON, self._indir_tiklandi)
        self.btn_kopyala.Bind(wx.EVT_BUTTON, self._baglantiyi_kopyala_tiklandi)
        self.btn_kapat.Bind(wx.EVT_BUTTON, lambda evt: self.EndModal(wx.ID_CANCEL))

        dugme_duzeni.Add(self.btn_indir, 0, wx.RIGHT, 8)
        dugme_duzeni.Add(self.btn_kopyala, 0, wx.RIGHT, 8)
        dugme_duzeni.AddStretchSpacer()
        dugme_duzeni.Add(self.btn_kapat, 0)
        ana_duzen.Add(dugme_duzeni, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 10)

        panel.SetSizer(ana_duzen)
        ana_duzen.Fit(self)
        self.SetEscapeId(wx.ID_CANCEL)
        self.CenterOnParent()
        try:
            gorunum_denetimlerine_uygula(self.bilgi_alani)
        except Exception:
            pass
        wx.CallAfter(self.bilgi_alani.SetFocus)

    def _indir_tiklandi(self, event=None):
        if not guvenli_indirme_baglantisi_mi(self._link):
            ui.message(_("Geçerli bir indirme bağlantısı bulunamadı."))
            return
        try:
            webbrowser.open(self._link)
            ui.message(_("İndirme bağlantısı tarayıcıda açılıyor."))
        except Exception as e:
            hata_kaydet("Güncelleme indirme bağlantısı açılamadı.", e)
            ui.message(_("İndirme bağlantısı açılamadı. Bağlantıyı kopyalamayı deneyin."))

    def _baglantiyi_kopyala_tiklandi(self, event=None):
        if not self._link:
            ui.message(_("Kopyalanacak indirme bağlantısı bulunamadı."))
            return
        try:
            if wx.TheClipboard.Open():
                try:
                    wx.TheClipboard.SetData(wx.TextDataObject(self._link))
                    wx.TheClipboard.Flush()
                finally:
                    wx.TheClipboard.Close()
                ui.message(_("İndirme bağlantısı panoya kopyalandı."))
                return
        except Exception as e:
            hata_kaydet("Güncelleme bağlantısı panoya kopyalanamadı.", e)
        ui.message(_("İndirme bağlantısı panoya kopyalanamadı."))


def arka_planda_guncelleme_denetle(pencere, odak_denetimi=None):
    """Güncelleme denetimini mesaj merkezinden bildirerek arka planda başlatır."""
    jeton = arka_plan_gorev_jetonu_olustur(pencere, "guncelleme_denetimi")

    def _sonucu_goster(sonuc):
        if sonuc.get("guncelleme_var"):
            diyalog = GuncellemeSonucDiyalogu(pencere, sonuc)
            guvenli_modal_goster(diyalog, odak_denetcimi=odak_denetimi, ebeveyn=pencere)
            return
        bilgi = _("Engelsiz Mail güncel (Sürüm {0}).").format(
            sonuc.get("mevcut_surum", "")
        )
        ui.message(bilgi)
        wx.MessageBox(
            bilgi,
            _("Güncelleme Denetimi"),
            wx.OK | wx.ICON_INFORMATION,
            pencere,
        )

    def _hatayi_goster(hata_mesaji):
        ui.message(hata_mesaji)
        wx.MessageBox(
            hata_mesaji,
            _("Güncelleme Denetimi Hatası"),
            wx.OK | wx.ICON_ERROR,
            pencere,
        )

    def _calistir():
        try:
            sonuc = guncelleme_bilgisini_getir()
            gorev_icin_guvenli_call_after(jeton, _sonucu_goster, sonuc)
        except MailHatasi as e:
            gorev_icin_guvenli_call_after(jeton, _hatayi_goster, str(e))
        except Exception as e:
            hata_kaydet("Güncelleme denetimi sırasında beklenmeyen hata oluştu.", e)
            gorev_icin_guvenli_call_after(
                jeton,
                _hatayi_goster,
                _("Güncelleme denetimi sırasında beklenmeyen bir hata oluştu."),
            )

    mesaj_soyle_ve_sonra_calistir(
        _("Güncelleme kontrolü yapılıyor, lütfen bekleyiniz."),
        lambda: arka_planda_calistir(_calistir),
        ad="Güncelleme denetimi",
    )
