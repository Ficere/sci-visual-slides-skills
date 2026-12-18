#!/usr/bin/env python3
"""render_preview.py — render the deck to PDF + per-slide PNG previews.

Route order:
  1. --pdf <existing pdf> (e.g. produced by the runtime office-renderer tool)
  2. soffice/libreoffice --headless --convert-to pdf  (+ pdftoppm for PNGs)
  3. Pillow schematic preview from deck_plan.json (honest fallback, marked in
     render_report.json; call the runtime office renderer for a true Office render)

Writes <out>/<basename>.pdf, <out>/slide_NN.png, <work>/render_report.json.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pptxlib  # noqa: E402


def pdf_pages(p: Path) -> int | None:
    try:
        data = p.read_bytes()
        if not data.startswith(b"%PDF"):
            return None
        return len(re.findall(rb"/Type\s*/Page\b", data)) or None
    except Exception:
        return None


def find_deck(out: Path, basename: str | None) -> Path | None:
    if basename and (out / f"{basename}.pptx").exists():
        return out / f"{basename}.pptx"
    cands = sorted(out.glob("*.pptx"))
    return cands[0] if cands else None


def render_with_pillow(plan: dict, profile: dict, out: Path, base: str, work: Path,
                       input_dir: Path | None = None) -> list[str]:
    from PIL import Image, ImageDraw, ImageFont
    fonts = pptxlib.find_fonts()

    def font(size, text=""):
        path = fonts.get("cjk") if any(ord(c) > 0x2E80 for c in text) else fonts.get("latin")
        path = path or fonts.get("latin") or fonts.get("cjk")
        try:
            return ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)
        except Exception:
            return ImageFont.load_default()

    size = profile.get("size", {"cx": 12192000, "cy": 6858000})
    W = 1280
    H = int(W * size["cy"] / size["cx"])
    pngs = []
    imgs = []
    for i, s in enumerate(plan.get("slides", []), start=1):
        img = Image.new("RGB", (W, H), (255, 255, 255))
        dr = ImageDraw.Draw(img)
        m = int(W * 0.06)
        # accent bar
        dr.rectangle([0, 0, W, int(H * 0.025)], fill=(47, 109, 179))
        title = s.get("title", "")
        tsize = int(H * 0.062)
        f = font(tsize, title)
        y = int(H * 0.09)
        # wrap title by width estimate
        words = title.split()
        lines, cur = [], ""
        for wd in words:
            cand = (cur + " " + wd).strip()
            if dr.textlength(cand, font=f) <= W - 2 * m or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        for ln in lines[:2]:
            dr.text((m, y), ln, font=f, fill=(17, 24, 39))
            y += int(tsize * 1.18)
        y += int(H * 0.03)
        dr.line([m, y, W - m, y], fill=(203, 213, 225), width=2)
        y += int(H * 0.035)
        # choose a bullet font size so the whole bullet list fits the preview
        bullets = list(s.get("bullets", []))
        bsize = int(H * 0.042)
        avail_h = H * 0.86 - y
        while bsize > int(H * 0.022) and bullets:
            est = 0.0
            for b in bullets:
                text = b if isinstance(b, str) else b.get("text", "")
                lines_est = max(1, int(len(text) / max(20, (W - 2 * m) / (0.52 * bsize))) + 1)
                est += lines_est * bsize * 1.28 + bsize * 0.25
            if est <= avail_h:
                break
            bsize -= 1
        bf = font(bsize)
        for b in bullets:
            text = b if isinstance(b, str) else b.get("text", "")
            # wrap
            words = text.split()
            blines, cur = [], ""
            for wd in words:
                cand = (cur + " " + wd).strip()
                if dr.textlength(cand, font=bf) <= W - 2 * m - int(H * 0.04) or not cur:
                    cur = cand
                else:
                    blines.append(cur)
                    cur = wd
            if cur:
                blines.append(cur)
            dr.text((m + int(H * 0.02), y), "•", font=bf, fill=(200, 100, 30))
            for j, ln in enumerate(blines):
                dr.text((m + int(H * 0.045), y), ln, font=bf, fill=(31, 41, 55))
                y += int(bsize * 1.28)
            y += int(bsize * 0.25)
        # visuals (pictures) pasted in the lower content area, aspect preserved
        visuals = list(s.get("visuals") or [])
        for pic in s.get("pictures") or []:
            visuals.append({"file": pic.get("file"), "caption": pic.get("caption", "")})
        for vis in visuals:
            vf = vis.get("file")
            if not vf:
                continue
            candidates = []
            if input_dir:
                candidates.append(input_dir / vf)
            candidates.append(work / "assets" / vf)
            candidates.append(Path(vf))
            vp = next((c for c in candidates if c.exists()), None)
            if vp is None:
                continue
            try:
                pic = Image.open(vp).convert("RGB")
                box_w = int(W - 2 * m)
                box_h = int(H * 0.30)
                sc = min(box_w / pic.width, box_h / pic.height)
                pw, ph = int(pic.width * sc), int(pic.height * sc)
                px = int(m + (box_w - pw) / 2)
                py = int(H * 0.56)
                img.paste(pic.resize((pw, ph), Image.LANCZOS), (px, py))
                cap = vis.get("caption")
                if cap:
                    cf = font(max(10, int(H * 0.022)), cap)
                    dr.text((px, py + ph + 6), cap[:110], font=cf, fill=(75, 85, 99))
            except Exception:
                pass
        # footer + page number
        fs = max(10, int(H * 0.02))
        ff = font(fs)
        footer = plan.get("footer_text") or ""
        if footer:
            dr.text((m, H - int(H * 0.06)), footer, font=ff, fill=(107, 114, 128))
        if plan.get("page_numbers", True):
            dr.text((W - m - 20, H - int(H * 0.06)), str(i), font=ff, fill=(107, 114, 128))
        p = out / f"slide_{i:02d}.png"
        img.save(p, "PNG", optimize=True)
        pngs.append(str(p))
        imgs.append(img)
    pdf_path = out / f"{base}.pdf"
    if imgs:
        imgs[0].save(pdf_path, "PDF", save_all=True, append_images=imgs[1:], resolution=110.0)
    return pngs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--basename", default=None)
    ap.add_argument("--pdf", default=None, help="existing PDF (e.g. from the runtime office-renderer tool)")
    a = ap.parse_args()
    work = Path(a.work)
    out = Path(a.out)
    plan = json.loads((work / "migration_plan.json").read_text(encoding="utf-8")) \
        if (work / "migration_plan.json").exists() else (
            json.loads((work / "deck_plan.json").read_text(encoding="utf-8"))
            if (work / "deck_plan.json").exists() else {})
    profile = json.loads((work / "template_profile.json").read_text(encoding="utf-8")) \
        if (work / "template_profile.json").exists() else {}
    summary = json.loads((work / "case_summary.json").read_text(encoding="utf-8")) \
        if (work / "case_summary.json").exists() else {}
    base = a.basename
    if not base:
        cmap = {}
        if (work / "contract_map.json").exists():
            try:
                cmap = json.loads((work / "contract_map.json").read_text(encoding="utf-8"))
            except Exception:
                cmap = {}
        for f in summary.get("output_contract_fields", []):
            tgt = cmap.get(f["field"]) or summary.get("suggested_contract_map", {}).get(f["field"])
            if tgt and tgt.endswith(".pptx"):
                base = Path(tgt).stem
                break
        base = base or "presentation"
    deck = find_deck(out, base)
    report = {"deck": str(deck) if deck else None, "basename": base, "renderer": None,
              "render_mode": None, "pdf": None, "pdf_pages": None, "pngs": [],
              "warnings": [], "notes": []}
    pdf_path = out / f"{base}.pdf"
    if a.pdf:
        src = Path(a.pdf)
        if src.exists():
            if src.resolve() != pdf_path.resolve():
                shutil.copy(src, pdf_path)
            report["renderer"] = "provided-pdf (runtime office renderer)"
            report["render_mode"] = "office_pdf"
            report["pdf"] = str(pdf_path)
        else:
            report["warnings"].append(f"--pdf not found: {a.pdf}")
    if report["pdf"] is None and deck is not None and (shutil.which("soffice") or shutil.which("libreoffice")):
        exe = shutil.which("soffice") or shutil.which("libreoffice")
        try:
            r = subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", str(out), str(deck)],
                               capture_output=True, text=True, timeout=300)
            produced = out / (deck.stem + ".pdf")
            if produced.exists() and produced.stat().st_size > 1000:
                if produced.name != pdf_path.name:
                    produced.replace(pdf_path)
                report["renderer"] = f"{Path(exe).name} (LibreOffice headless)"
                report["render_mode"] = "office_pdf"
                report["pdf"] = str(pdf_path)
            else:
                report["warnings"].append(f"soffice produced no PDF: {r.stderr[-300:]}")
        except Exception as exc:
            report["warnings"].append(f"soffice failed: {exc}")
    if report["pdf"] and shutil.which("pdftoppm"):
        try:
            subprocess.run(["pdftoppm", "-png", "-r", "100", str(pdf_path), str(out / "slide")],
                           capture_output=True, timeout=300)
            report["pngs"] = sorted(str(p) for p in out.glob("slide-*.png") + out.glob("slide_*.png"))
        except Exception as exc:
            report["warnings"].append(f"pdftoppm failed: {exc}")
    if report["pdf"] is None and plan:
        try:
            pngs = render_with_pillow(plan, profile, out, base, work, Path(a.input))
            report["renderer"] = "pillow-schematic-preview"
            report["render_mode"] = "schematic_preview"
            report["pngs"] = pngs
            report["pdf"] = str(pdf_path) if pdf_path.exists() else None
            report["warnings"].append("schematic Pillow preview: not a real Office render; call the runtime "
                                      "office-renderer on the .pptx and rerun with --pdf <path>")
        except Exception as exc:
            report["warnings"].append(f"pillow preview failed: {exc}")
    if report["pdf"]:
        report["pdf_pages"] = pdf_pages(Path(report["pdf"]))
        if plan and report["pdf_pages"] and report["pdf_pages"] != len(plan.get("slides", [])):
            report["warnings"].append(f"PDF pages {report['pdf_pages']} != slides {len(plan.get('slides', []))}")
    if report["pdf"] is None:
        report["render_mode"] = report["render_mode"] or "unavailable"
        report["warnings"].append("no PDF produced — use the runtime office-renderer / pdf tool and rerun with --pdf")
    (work / "render_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                             encoding="utf-8")
    print(f"RENDERER: {report['renderer']} ({report['render_mode']})")
    print(f"PDF: {report['pdf']} pages={report['pdf_pages']}")
    print(f"PNGS: {len(report['pngs'])}")
    for w in report["warnings"]:
        print("WARN:", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
