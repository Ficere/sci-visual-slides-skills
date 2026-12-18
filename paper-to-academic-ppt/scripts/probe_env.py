#!/usr/bin/env python3
"""probe_env.py — report which rendering / extraction tools are available.

Writes <work>/env_report.json and prints a compact summary. Never fails hard.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def has_mod(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    report = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "modules": {m: has_mod(m) for m in
                    ("PIL", "numpy", "matplotlib", "cairosvg", "fitz", "pdfplumber",
                     "pypdf", "pptx", "docx", "lxml", "pandas")},
        "tools": {t: shutil.which(t) for t in
                  ("pdftotext", "rsvg-convert", "inkscape", "magick", "convert",
                   "soffice", "libreoffice", "pdftoppm", "chromium", "chromium-browser",
                   "google-chrome", "tesseract")},
    }
    try:
        import pptxlib
        report["fonts"] = pptxlib.find_fonts()
    except Exception as exc:
        report["fonts"] = {"error": str(exc)}
    routes = {
        "pptx_build": ("python-pptx" if report["modules"]["pptx"] else
                       "minimal OOXML fallback (no template inheritance/notes) — pip install python-pptx if possible"),
        "pptx_inspect": "stdlib zip+XML (always)",
        "render_pdf": ("LibreOffice/soffice" if any(report["tools"].get(t) for t in ("soffice", "libreoffice"))
                       else "NONE — use harness office-renderer tool on the .pptx, then render_preview.py --pdf <path>; "
                            "Pillow schematic preview is the last resort"),
        "preview_png": ("pdftoppm" if report["tools"].get("pdftoppm") else
                        ("pillow schematic preview" if report["modules"]["PIL"] else "NONE")),
        "pdf_text": ("pdftotext" if report["tools"].get("pdftotext") else
                     ("PyMuPDF" if report["modules"]["fitz"] else
                      ("pdfplumber" if report["modules"]["pdfplumber"] else
                       ("pypdf" if report["modules"]["pypdf"] else
                        "NONE — use harness PDF-text tool, save to work/text/<name>.txt")))),
    }
    report["routes"] = routes
    (work / "env_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
    print("PYTHON:", report["python"], "|", report["platform"])
    print("MODULES:", ", ".join(f"{k}={'Y' if v else 'n'}" for k, v in report["modules"].items()))
    print("TOOLS:", ", ".join(f"{k}={'Y' if v else 'n'}" for k, v in report["tools"].items()))
    print("FONTS:", report.get("fonts"))
    for k, v in routes.items():
        print(f"ROUTE {k}: {v}")
    if report["fonts"].get("latin") is None and report["fonts"].get("cjk") is None:
        print("WARN: no TTF font found; PNG text falls back to Pillow default. "
              "Set GA_LATIN_FONT / GA_CJK_FONT to a font path.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
