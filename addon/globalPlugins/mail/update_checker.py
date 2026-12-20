# -*- coding: utf-8 -*-
"""Engelsiz Mail - GitHub update.json üzerinden manuel güncelleme denetimi."""

try:
    import addonHandler
    addonHandler.initTranslation()
except (ImportError, AttributeError):
    _ = lambda metin: metin

import json
import urllib.error
import urllib.parse
import urllib.request

from .errors import MailHatasi
from .logger import hata_kaydet
from .version import EKLENTI_SURUMU

GUNCELLEME_JSON_URL = (
    "https://raw.githubusercontent.com/MehmetAykurt/engelsiz-mail/main/update.json"
)
GUNCELLEME_ZAMAN_ASIMI_SN = 15


def surum_parcala(surum_metni):
    """Noktalı sürüm dizesini karşılaştırılabilir tam sayı demetine dönüştürür."""
    if not surum_metni or not isinstance(surum_metni, str):
        return ()
    temiz = surum_metni.strip()
    if temiz.lower().startswith("v"):
        temiz = temiz[1:].strip()
    if not temiz:
        return ()
    parcalar = []
    for parca in temiz.split("."):
        parca = parca.strip()
        if not parca.isdigit():
            return ()
        parcalar.append(int(parca))
    return tuple(parcalar)


def yeni_surum_var_mi(mevcut_surum, uzak_surum):
    """Uzak sürüm mevcut sürümden kesin olarak yeniyse True döndürür."""
    mevcut = surum_parcala(mevcut_surum)
    uzak = surum_parcala(uzak_surum)
    if not mevcut or not uzak:
        return False
    uzunluk = max(len(mevcut), len(uzak))
    mevcut_esit = mevcut + (0,) * (uzunluk - len(mevcut))
    uzak_esit = uzak + (0,) * (uzunluk - len(uzak))
    return uzak_esit > mevcut_esit


def guvenli_indirme_baglantisi_mi(url):
    """Yalnızca geçerli ve güvenli HTTPS indirme bağlantılarına izin verir."""
    if not url or not isinstance(url, str):
        return False
    temiz = url.strip()
    if not temiz or any(ch.isspace() for ch in temiz):
        return False
    try:
        ayrik = urllib.parse.urlsplit(temiz)
    except Exception:
        return False
    return ayrik.scheme.lower() == "https" and bool(ayrik.netloc)


def guncelleme_bilgisini_getir(
    url=GUNCELLEME_JSON_URL,
    zaman_asimi=GUNCELLEME_ZAMAN_ASIMI_SN,
    mevcut_surum=EKLENTI_SURUMU,
    acici=None,
):
    """GitHub üzerindeki update.json dosyasını indirip sürüm karşılaştırması yapar."""
    istek = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"EngelsizMail/{mevcut_surum}",
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    acici_fn = acici or urllib.request.urlopen
    try:
        with acici_fn(istek, timeout=zaman_asimi) as yanit:
            ham = yanit.read()
    except urllib.error.HTTPError as e:
        hata_kaydet("Güncelleme bilgisi HTTP hatası verdi.", e)
        raise MailHatasi(
            _("Güncelleme sunucusundan yanıt alınamadı (HTTP {0}).").format(e.code)
        )
    except urllib.error.URLError as e:
        hata_kaydet("Güncelleme sunucusuna bağlanılamadı.", e)
        raise MailHatasi(
            _("Güncelleme sunucusuna bağlanılamadı. İnternet bağlantınızı denetleyin.")
        )
    except TimeoutError as e:
        hata_kaydet("Güncelleme denetimi zaman aşımına uğradı.", e)
        raise MailHatasi(
            _("Güncelleme denetimi zaman aşımına uğradı. Lütfen yeniden deneyin.")
        )
    except Exception as e:
        hata_kaydet("Güncelleme bilgisi okunamadı.", e)
        raise MailHatasi(
            _("Güncelleme bilgisi alınırken bir hata oluştu.")
        )

    try:
        metin = ham.decode("utf-8-sig") if isinstance(ham, (bytes, bytearray)) else str(ham)
        veri = json.loads(metin)
    except Exception as e:
        hata_kaydet("Güncelleme JSON verisi ayrıştırılamadı.", e)
        raise MailHatasi(_("Güncelleme bilgisi geçersiz biçimde döndü."))

    if not isinstance(veri, dict):
        raise MailHatasi(_("Güncelleme bilgisi geçersiz biçimde döndü."))

    uzak_surum = str(veri.get("surum", "") or "").strip()
    if not surum_parcala(uzak_surum):
        raise MailHatasi(_("Güncelleme dosyasında geçerli bir sürüm bilgisi bulunamadı."))

    link = str(veri.get("link", "") or "").strip()
    sha256 = str(veri.get("sha256", "") or "").strip()
    aciklama = str(veri.get("aciklama", "") or "").strip()
    guncelleme_var = yeni_surum_var_mi(str(mevcut_surum or "").strip(), uzak_surum)

    if guncelleme_var and not guvenli_indirme_baglantisi_mi(link):
        raise MailHatasi(_("Güncelleme indirme bağlantısı geçerli veya güvenli değil."))

    return {
        "guncelleme_var": guncelleme_var,
        "mevcut_surum": str(mevcut_surum or "").strip(),
        "yeni_surum": uzak_surum,
        "link": link,
        "sha256": sha256,
        "aciklama": aciklama,
    }
