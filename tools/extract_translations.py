# -*- coding: utf-8 -*-
"""Engelsiz Mail Python kaynaklarından yeniden üretilebilir gettext şablonu çıkarır."""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
from pathlib import Path
import re
import babel

if babel.__version__ != "2.18.0":
    raise SystemExit("Çeviri araçları Babel 2.18.0 gerektirir. requirements-dev.txt bağımlılıklarını kurun.")

try:
    from babel.messages.catalog import Catalog
    from babel.messages.extract import extract_from_dir
    from babel.messages.pofile import write_po
except ImportError as exc:  # pragma: no cover - yalnız geliştirme ortamı denetimi
    raise SystemExit("Çeviri şablonunu üretmek için Babel paketi gereklidir.") from exc

SABIT_OLUSTURMA_ZAMANI = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _eklenti_kokunu_coz(kaynak_kok: Path) -> Path:
    kaynak_kok = Path(kaynak_kok).resolve()
    if not (kaynak_kok / "globalPlugins").is_dir() and (kaynak_kok / "addon" / "globalPlugins").is_dir():
        return kaynak_kok / "addon"
    return kaynak_kok


def _surumu_al(kaynak_kok: Path) -> str:
    kaynak_kok = _eklenti_kokunu_coz(kaynak_kok)
    yol = kaynak_kok / "globalPlugins" / "mail" / "version.py"
    if not yol.is_file():
        return ""
    eslesme = re.search(r'^EKLENTI_SURUMU\s*=\s*[\'\"]([^\'\"]+)', yol.read_text(encoding="utf-8"), re.M)
    return eslesme.group(1) if eslesme else ""


def ceviri_sablonunu_olustur(kaynak_kok: Path, hedef: Path) -> Path:
    kaynak_kok = _eklenti_kokunu_coz(kaynak_kok)
    python_koku = kaynak_kok / "globalPlugins" / "mail"
    if not python_koku.is_dir():
        raise ValueError(f"Python kaynak klasörü bulunamadı: {python_koku}")

    katalog = Catalog(
        project="Engelsiz Mail",
        version=_surumu_al(kaynak_kok),
        copyright_holder="Mehmet Aykurt",
        msgid_bugs_address="m.aykurt38@gmail.com",
        charset="utf-8",
        creation_date=SABIT_OLUSTURMA_ZAMANI,
    )
    bulunan_konumlar: set[tuple[str, str, int]] = set()
    for dosya, satir, mesaj, yorumlar, baglam in extract_from_dir(
        str(python_koku),
        directory_filter=lambda yol: "vendor" not in Path(yol).parts and "__pycache__" not in Path(yol).parts,
    ):
        if not mesaj:
            continue
        konum_yolu = f"globalPlugins/mail/{dosya}".replace("\\", "/")
        bulunan_konumlar.add((mesaj, konum_yolu, satir))
        katalog.add(
            mesaj,
            locations=[(konum_yolu, satir)],
            auto_comments=yorumlar,
            context=baglam,
        )

    # Python 3.11 tokenizer'ı f-string içindeki _() çağrılarını atlayabildiği için
    # AST üzerinden eksik kalan f-string içi çeviri metinlerini tamamla.
    for py_dosya in sorted(python_koku.rglob("*.py")):
        if "vendor" in py_dosya.parts or "__pycache__" in py_dosya.parts:
            continue
        goreli = f"globalPlugins/mail/{py_dosya.relative_to(python_koku).as_posix()}"
        agac = ast.parse(py_dosya.read_text(encoding="utf-8"), filename=str(py_dosya))
        for dugum in ast.walk(agac):
            if (
                isinstance(dugum, ast.Call)
                and isinstance(dugum.func, ast.Name)
                and dugum.func.id == "_"
                and dugum.args
                and isinstance(dugum.args[0], ast.Constant)
                and isinstance(dugum.args[0].value, str)
                and dugum.args[0].value
            ):
                mesaj = dugum.args[0].value
                satir = getattr(dugum, "lineno", 1)
                if (mesaj, goreli, satir) not in bulunan_konumlar:
                    bulunan_konumlar.add((mesaj, goreli, satir))
                    katalog.add(mesaj, locations=[(goreli, satir)])

    hedef = Path(hedef).resolve()
    hedef.parent.mkdir(parents=True, exist_ok=True)
    with hedef.open("wb") as dosya:
        write_po(
            dosya,
            katalog,
            width=100,
            sort_by_file=True,
            include_previous=False,
            omit_header=False,
        )
    return hedef


def _komut_satiri():
    ayristirici = argparse.ArgumentParser(description=__doc__)
    ayristirici.add_argument("kaynak", type=Path, help="Engelsiz Mail kaynak proje kökü")
    ayristirici.add_argument("hedef", type=Path, help="Oluşturulacak .pot dosyası")
    return ayristirici.parse_args()


def main():
    secenekler = _komut_satiri()
    print(ceviri_sablonunu_olustur(secenekler.kaynak, secenekler.hedef))


if __name__ == "__main__":
    main()
