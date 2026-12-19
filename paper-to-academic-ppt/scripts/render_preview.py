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


def _wrap_text(dr, text: str, font_obj, max_w: float) -> list[str]:
    words = text.split()
    lines, cur = [], ""
    for wd in words:
        cand = (cur + " " + wd).strip()
        if dr.textlength(cand, font=font_obj) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines or [""]


def _resolve_vis(img: str, input_dir: Path | None, work: Path) -> Path | None:
    cands = []
    if input_dir is not None:
        cands.append(input_dir / img)
    cands.append(work / img)
    cands.append(work / "extracted_figures" / Path(img).name)
    cands.append(Path(img))
    for c in cands:
        if c.exists() and c.is_file():
            return c
    return None


def render_with_pillow(plan: dict, profile: dict, out: Path, base: str, work: Path,
                       input_dir: Path | None = None) -> list[str]:
    from PIL import Image, ImageDraw, ImageFont
    fonts = pptxlib.find_fonts()
    colors = pptxlib._theme_colors(profile)
    ACCENT = colors["accent"]
    ACCENT2 = colors["accent2"]
    DARK = colors["dark"]
    MUTED = colors["muted"]
    TINT = colors["tint"]

    def font(size, text="", bold=False):
        path = fonts.get("cjk") if any(ord(c) > 0x2E80 for c in text) else fonts.get("latin")
        path = path or fonts.get("latin") or fonts.get("cjk")
        try:
            return ImageFont.truetype(path, max(9, int(size))) if path else ImageFont.load_default(size=max(9, int(size)))
        except Exception:
            return ImageFont.load_default()

    size = profile.get("size", {"cx": 12192000, "cy": 6858000})
    W = 1280
    H = int(W * size["cy"] / size["cx"])
    m = int(W * 0.055)
    pngs, imgs = [], []

    for i, s in enumerate(plan.get("slides", []), start=1):
        role = (s.get("role") or "").strip().lower()
        img = Image.new("RGB", (W, H), (255, 255, 255))
        dr = ImageDraw.Draw(img)

        # Top accent bar
        dr.rectangle([0, 0, W, int(H * 0.022)], fill=ACCENT)

        if role == "title":
            # Clean academic cover layout
            dr.rectangle([0, 0, int(W * 0.018), H], fill=ACCENT)
            title = s.get("title", "")
            tf = font(int(H * 0.068), title)
            tlines = _wrap_text(dr, title, tf, W - 2.4 * m)
            y = int(H * 0.24)
            for ln in tlines[:3]:
                dr.text((int(m * 1.2), y), ln, font=tf, fill=(17, 24, 39))
                y += int(H * 0.082)
            y += int(H * 0.025)
            dr.rectangle([int(m * 1.2), y, int(m * 1.2 + W * 0.14), y + 5], fill=ACCENT2)
            y += int(H * 0.05)
            subtitle = s.get("subtitle", "")
            if subtitle:
                sf = font(int(H * 0.036), subtitle)
                for ln in _wrap_text(dr, subtitle, sf, W - 2.4 * m)[:3]:
                    dr.text((int(m * 1.2), y), ln, font=sf, fill=MUTED)
                    y += int(H * 0.048)
            footer = plan.get("footer_text") or ""
            if footer:
                ff = font(int(H * 0.022), footer)
                dr.text((int(m * 1.2), int(H * 0.925)), footer, font=ff, fill=MUTED)
        else:
            # Content slide header
            title = s.get("title", "")
            tsize = int(H * 0.048)
            tf = font(tsize, title)
            tlines = _wrap_text(dr, title, tf, W - 2 * m)
            y = int(H * 0.052)
            for ln in tlines[:2]:
                dr.text((m, y), ln, font=tf, fill=(17, 24, 39))
                y += int(tsize * 1.18)
            y += int(H * 0.015)
            dr.line([m, y, W - m, y], fill=(215, 222, 232), width=2)
            content_top = y + int(H * 0.028)

            # Bottom chrome reservation
            footer_y = int(H * 0.93)
            citation = (s.get("citation") or "").strip()
            callout = (s.get("callout") or "").strip()
            cit_y = int(H * 0.885) if citation else footer_y
            co_h = int(H * 0.082)
            co_y = (cit_y - co_h - int(H * 0.012)) if callout else cit_y
            content_bottom = co_y - int(H * 0.018)

            bullets = [b if isinstance(b, str) else b.get("text", "") for b in (s.get("bullets") or [])]
            visuals = []
            for vis in (s.get("visuals") or []):
                vp = _resolve_vis(vis.get("file", ""), input_dir, work)
                if vp is not None:
                    visuals.append((vis, vp))
            tbl_spec = s.get("table") if isinstance(s.get("table"), dict) else None
            has_bullets = bool(bullets)
            has_media = bool(visuals) or bool(tbl_spec)

            full_x, full_y, full_w, full_h = m, content_top, W - 2 * m, max(120, content_bottom - content_top)
            if has_bullets and has_media:
                gx = int(full_w * 0.035)
                bw = int(full_w * 0.455)
                b_box = (full_x, full_y, bw, full_h)
                m_box = (full_x + bw + gx, full_y, full_w - bw - gx, full_h)
            else:
                b_box = (full_x, full_y, full_w, full_h)
                m_box = (full_x, full_y, full_w, full_h)

            # Draw bullets
            if has_bullets:
                bx, by, bw, bh = b_box
                bsize = int(H * 0.031) if has_media else int(H * 0.034)
                while bsize > int(H * 0.020):
                    bf_t = font(bsize, " ".join(bullets))
                    tot_h = 0
                    for b in bullets:
                        clean = re.sub(r"\*\*", "", b)
                        tot_h += len(_wrap_text(dr, clean, bf_t, bw - 28)) * int(bsize * 1.32) + int(bsize * 0.42)
                    if tot_h <= bh:
                        break
                    bsize -= 1
                bf = font(bsize, " ".join(bullets))
                cy = by
                for b in bullets:
                    clean = re.sub(r"\*\*", "", b)
                    blines = _wrap_text(dr, clean, bf, bw - 28)
                    dr.ellipse([bx + 4, cy + int(bsize * 0.38), bx + 12, cy + int(bsize * 0.38) + 8], fill=ACCENT2)
                    for ln in blines:
                        dr.text((bx + 24, cy), ln, font=bf, fill=DARK)
                        cy += int(bsize * 1.32)
                    cy += int(bsize * 0.38)

            # Draw native table + visuals in m_box
            if tbl_spec and visuals:
                gy = int(m_box[3] * 0.04)
                th_h = int(m_box[3] * 0.48)
                t_box = (m_box[0], m_box[1], m_box[2], th_h)
                v_box = (m_box[0], m_box[1] + th_h + gy, m_box[2], m_box[3] - th_h - gy)
            else:
                t_box = m_box
                v_box = m_box

            if tbl_spec:
                tx, ty, tw, th = t_box
                headers = [str(h) for h in (tbl_spec.get("headers") or [])]
                rows = [[str(c) for c in r] for r in (tbl_spec.get("rows") or [])]
                ncols = max(len(headers), max((len(r) for r in rows), default=0))
                nrows = (1 if headers else 0) + len(rows)
                if ncols > 0 and nrows > 0:
                    cap = tbl_spec.get("caption")
                    cap_h = 30 if cap else 0
                    # Content-proportional column widths
                    max_lens = []
                    for ci in range(ncols):
                        ls = [len(headers[ci]) if ci < len(headers) else 4]
                        ls += [len(r[ci]) if ci < len(r) else 2 for r in rows]
                        max_lens.append(max(6, min(36, max(ls))))
                    tot_l = sum(max_lens)
                    col_ws = [int(tw * ml / tot_l) for ml in max_lens]
                    col_ws[-1] = tw - sum(col_ws[:-1])
                    col_xs = [tx]
                    for w_c in col_ws[:-1]:
                        col_xs.append(col_xs[-1] + w_c)
                    t_sz = 15 if nrows <= 5 else 13
                    tfont = font(t_sz, " ".join(headers))
                    line_h = int(t_sz * 1.28)
                    pad_x, pad_y = 8, 7
                    all_rows = ([headers] if headers else []) + rows
                    row_wrapped = []
                    row_hs = []
                    for r_vals in all_rows:
                        wrapped_cells = []
                        max_lines = 1
                        for ci in range(ncols):
                            txt_c = r_vals[ci] if ci < len(r_vals) else ""
                            wl = _wrap_text(dr, txt_c, tfont, max(30, col_ws[ci] - 2 * pad_x))
                            wrapped_cells.append(wl)
                            max_lines = max(max_lines, len(wl))
                        row_wrapped.append(wrapped_cells)
                        row_hs.append(max_lines * line_h + 2 * pad_y)
                    # Draw rows without any clipping or cross-column spillover
                    cur_y = ty
                    for r_i, wrapped_cells in enumerate(row_wrapped):
                        rh = row_hs[r_i]
                        is_hdr = bool(headers and r_i == 0)
                        bg = ACCENT if is_hdr else (TINT if (r_i % 2 == 0) else (255, 255, 255))
                        fg = (255, 255, 255) if is_hdr else DARK
                        dr.rectangle([tx, cur_y, tx + tw, cur_y + rh], fill=bg, outline=(215, 222, 232))
                        for ci in range(ncols):
                            if ci > 0:
                                dr.line([col_xs[ci], cur_y, col_xs[ci], cur_y + rh], fill=(215, 222, 232), width=1)
                            ly = cur_y + pad_y
                            for ln in wrapped_cells[ci]:
                                dr.text((col_xs[ci] + pad_x, ly), ln, font=tfont, fill=fg)
                                ly += line_h
                        cur_y += rh
                    if cap:
                        cf = font(14, cap)
                        for cln in _wrap_text(dr, cap, cf, tw)[:2]:
                            dr.text((tx, cur_y + 6), cln, font=cf, fill=MUTED)
                            cur_y += 18

            if visuals:
                vx, vy, vw, vh = v_box
                n_v = len(visuals)
                cols = n_v if n_v <= 3 else 2
                rows_g = 1 if n_v <= 3 else (n_v + 1) // 2
                gx = int(vw * 0.03) if cols > 1 else 0
                gy = int(vh * 0.04) if rows_g > 1 else 0
                cw = int((vw - gx * (cols - 1)) / cols)
                ch = int((vh - gy * (rows_g - 1)) / rows_g)
                for idx_v, (vis, vp) in enumerate(visuals):
                    cx = vx + (idx_v % cols) * (cw + gx)
                    cy = vy + (idx_v // cols) * (ch + gy)
                    cap = (vis.get("caption") or "").strip()
                    cap_h = 28 if cap else 0
                    avail_h = max(40, ch - cap_h - 6)
                    try:
                        with Image.open(vp) as vim:
                            vim = vim.convert("RGB")
                            sc = min(cw / vim.width, avail_h / vim.height)
                            nw, nh = max(1, int(vim.width * sc)), max(1, int(vim.height * sc))
                            vim_r = vim.resize((nw, nh))
                            px = cx + int((cw - nw) / 2)
                            py = cy + int((avail_h - nh) / 2)
                            img.paste(vim_r, (px, py))
                            dr.rectangle([px, py, px + nw, py + nh], outline=(215, 222, 232), width=1)
                            if cap:
                                cf = font(14, cap)
                                dr.text((cx, py + nh + 5), cap[:85], font=cf, fill=MUTED)
                    except Exception:
                        pass

            # Callout banner
            if callout:
                dr.rectangle([m, co_y, W - m, co_y + co_h], fill=TINT)
                dr.rectangle([m, co_y, m + 8, co_y + co_h], fill=ACCENT)
                cof = font(int(H * 0.025), callout)
                clean_co = re.sub(r"\*\*", "", callout)
                colines = _wrap_text(dr, clean_co, cof, W - 2 * m - 32)
                cy_co = co_y + int((co_h - len(colines[:2]) * int(H * 0.032)) / 2)
                for ln in colines[:2]:
                    dr.text((m + 20, cy_co), ln, font=cof, fill=DARK)
                    cy_co += int(H * 0.032)

            # Citation line
            if citation:
                cf = font(int(H * 0.020), citation)
                dr.text((m, cit_y), citation[:120], font=cf, fill=MUTED)

            # Footer + page number
            footer = plan.get("footer_text") or ""
            ff = font(int(H * 0.020), footer)
            if footer:
                dr.text((m, footer_y), footer, font=ff, fill=MUTED)
            if plan.get("page_numbers", True):
                dr.text((W - m - 24, footer_y), str(i), font=ff, fill=MUTED)

        p = out / f"slide_{i:02d}.png"
        img.save(p)
        pngs.append(str(p))
        imgs.append(img)

    if imgs:
        pdf_path = out / f"{base}.pdf"
        imgs[0].save(pdf_path, "PDF", save_all=True, append_images=imgs[1:], resolution=150.0)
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
    sources = json.loads((work / "sources.json").read_text(encoding="utf-8")) if (work / "sources.json").exists() else {}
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
            in_cand = Path(a.input) if (getattr(a, "input", None) and Path(a.input).exists()) else (Path(sources["input_dir"]) if sources.get("input_dir") else None)
            pngs = render_with_pillow(plan, profile, out, base, work, in_cand)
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
