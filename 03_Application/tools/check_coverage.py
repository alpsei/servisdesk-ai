"""coverage.xml'den satır ve dal kapsamını okur; eşik altındaysa çıkış kodu 1 verir.

Kullanım: python tools/check_coverage.py coverage.xml --stmt 80 --branch 70
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("xml_path")
    parser.add_argument("--stmt", type=float, required=True, help="en düşük satır kapsamı (%%)")
    parser.add_argument("--branch", type=float, required=True, help="en düşük dal kapsamı (%%)")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # Windows konsolunda Türkçe karakterler bozulmasın

    root = ET.parse(args.xml_path).getroot()
    line = float(root.attrib["line-rate"]) * 100
    branch = float(root.attrib["branch-rate"]) * 100
    print(f"Statement: %{line:.1f} (eşik %{args.stmt:g})")
    print(f"Branch:    %{branch:.1f} (eşik %{args.branch:g})")

    failed = []
    if line < args.stmt:
        failed.append("statement")
    if branch < args.branch:
        failed.append("branch")
    if failed:
        print("BAŞARISIZ: eşik altında -> " + ", ".join(failed))
        return 1
    print("Kapsam eşikleri sağlandı.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
