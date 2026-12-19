#!/usr/bin/env python3
"""validate_deck.py — structural + content validation of the BUILT pptx.

D1 deck opens; slide count == plan; <= max; template master/layout/theme kept
D2 title placeholder filled and matches the planned claim; title font >= min
D3 bullets present, match plan, body font >= min, text fits placeholder at the
   actual font size (no overflow)
D4 speaker notes present and not a repeat of slide text
D5 pictures: media exists, aspect ratio preserved (no stretching)
D6 footer/page numbers present (explicit or inherited from the layout)
D7 evidence refs resolve; numbers on slides are in cited evidence/sources
D8 render report: PDF pages == slide count, per-slide PNG previews exist

Writes <work>/deck_validation.json. Exit 0 = PASS.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pptxlib  # noqa: E402
from extract_sources import resolve_ref  # noqa: E402
from validate_plan import (norm, norm_role, number_in_text, slide_numbers,  # noqa: E402
                           layout_by_name, LEAK_RE)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def img_size_bytes(data: bytes) -> tuple[int, int] | None:
    try:
        from PIL import Image
        import io
        with Image.open(io.BytesIO(data)) as im:
            return im.size
    except Exception:
        pass
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        import struct
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    return None


def check_slide_collisions(shapes: list[dict]) -> list[str]:
    """Detect geometric bounding-box overlaps among visible text/pic/table shapes."""
    boxes = []
    for idx, sh in enumerate(shapes):
        x, y, w, h = sh.get("x"), sh.get("y"), sh.get("w"), sh.get("h")
        if x is None or y is None or not w or not h or w <= 0 or h <= 0:
            continue
        kind = sh.get("kind")
        txt = (sh.get("text") or "").strip()
        # Ignore decorative background rectangles that have no text
        if kind == "sp" and not txt:
            continue
        label = f"{kind}({sh.get('ph_type') or sh.get('name') or idx})"
        boxes.append((x, y, x + w, y + h, w * h, kind, label))
    hits = []
    for i in range(len(boxes)):
        ax0, ay0, ax1, ay1, aa, ak, al = boxes[i]
        for j in range(i + 1, len(boxes)):
            bx0, by0, bx1, by1, ba, bk, bl = boxes[j]
            ix = min(ax1, bx1) - max(ax0, bx0)
            iy = min(ay1, by1) - max(ay0, by0)
            if ix <= 100000 or iy <= 100000:  # < ~0.11 in tolerance
                continue
            inter = ix * iy
            ratio = inter / max(1, min(aa, ba))
            if ratio > 0.12:
                hits.append(f"{al} overlaps {bl} ({ratio:.0%})")
    return hits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--input", default="/input")
    ap.add_argument("--deck", default=None)
    a = ap.parse_args()
    work = Path(a.work)
    out = Path(a.out)
    errors: list[str] = []
    warnings: list[str] = []
    plan = json.loads((work / "deck_plan.json").read_text(encoding="utf-8")) \
        if (work / "deck_plan.json").exists() else {}
    sources = json.loads((work / "sources.json").read_text(encoding="utf-8")) \
        if (work / "sources.json").exists() else {"refs": {}, "files": []}
    tprofile = json.loads((work / "template_profile.json").read_text(encoding="utf-8")) \
        if (work / "template_profile.json").exists() else {}
    render = json.loads((work / "render_report.json").read_text(encoding="utf-8")) \
        if (work / "render_report.json").exists() else {}
    summary = json.loads((work / "case_summary.json").read_text(encoding="utf-8")) \
        if (work / "case_summary.json").exists() else {}
    deck = Path(a.deck) if a.deck else None
    if deck is None:
        base = render.get("basename")
        cands = [out / f"{base}.pptx"] if base else []
        cands += sorted(out.glob("*.pptx"))
        deck = next((p for p in cands if p.exists()), None)
    if deck is None:
        print("ERROR: no built .pptx found in output dir — run build_deck.py")
        return 1
    try:
        prof = pptxlib.inspect_pptx(deck)
    except Exception as exc:
        print(f"ERROR: cannot open deck {deck}: {exc}")
        return 1
    slides_plan = plan.get("slides", [])
    checks: dict = {"deck": str(deck), "slide_count": prof["slide_count"],
                    "plan_slides": len(slides_plan), "images": [], "slides": []}

    # D1
    if prof["slide_count"] != len(slides_plan):
        errors.append(f"D1 slide count {prof['slide_count']} != plan {len(slides_plan)}")
    if not prof["masters"]:
        errors.append("D1 deck has no slide master")
    tpl_layouts = set()
    for m in tprofile.get("masters", []):
        for l in m.get("layouts", []):
            tpl_layouts.add(l["name"].strip().lower())
    for i, s in enumerate(prof["slides"], start=1):
        lname = (s.get("layout_name") or "").strip().lower()
        if lname and tpl_layouts and lname not in tpl_layouts:
            errors.append(f"D1 slide {i}: layout {s.get('layout_name')!r} not from the template")
        if s.get("layout_part") is None:
            errors.append(f"D1 slide {i}: no layout relationship")
    # theme preserved (compare theme part hashes)
    tpl_path = Path(tprofile.get("path") or "")
    if tpl_path.exists():
        with zipfile.ZipFile(tpl_path) as zt, zipfile.ZipFile(deck) as zd:
            tnames = sorted(n for n in zt.namelist() if n.startswith("ppt/theme/"))
            for n in tnames:
                if n not in zd.namelist():
                    errors.append(f"D1 theme part missing from deck: {n}")
                elif sha256_bytes(zt.read(n)) != sha256_bytes(zd.read(n)):
                    errors.append(f"D1 theme part changed vs template: {n} (theme fonts/colors must be kept)")
            t_master = sorted(n for n in zt.namelist() if n.startswith("ppt/slideMasters/slideMaster"))
            if t_master and not any(n in zd.namelist() for n in t_master):
                errors.append("D1 slide master from the template missing in deck")
    else:
        warnings.append("W template path unavailable; theme-preservation check skipped")

    min_pt = float(plan.get("min_pt") or 12)
    for i, (s, sp) in enumerate(zip(prof["slides"], slides_plan), start=1):
        sid = sp.get("id") or f"s{i}"
        title = sp.get("title", "")
        # D2 title
        title_shapes = [sh for sh in s["shapes"] if sh.get("ph_type") in ("title", "ctrTitle")]
        if not title_shapes:
            # fallback textbox: first text shape containing the title
            title_shapes = [sh for sh in s["shapes"] if sh["kind"] == "sp" and title and title[:20] in (sh.get("text") or "")]
        if not title_shapes or not (title_shapes[0].get("text") or "").strip():
            errors.append(f"D2 slide {sid}: no title text in the built slide")
        else:
            got = norm(title_shapes[0]["text"])
            if norm(title) not in got and got not in norm(title):
                errors.append(f"D2 slide {sid}: built title differs from plan: {title_shapes[0]['text'][:60]!r}")
            sizes = title_shapes[0].get("font_sizes") or []
            if sizes and min(sizes) < max(16, min_pt):
                errors.append(f"D2 slide {sid}: title font {min(sizes)}pt < minimum")
        # D3 body
        bullets = [re.sub(r"\*\*", "", b if isinstance(b, str) else b.get("text", "")) for b in sp.get("bullets", [])]
        body_shapes = [sh for sh in s["shapes"] if sh["kind"] == "sp" and sh.get("ph_type") not in ("title", "ctrTitle")
                       and sh.get("text")]
        if bullets:
            all_text = "\n".join(sh.get("text") or "" for sh in s["shapes"] if sh["kind"] == "sp")
            missing = [b for b in bullets if norm(b) not in norm(all_text)]
            if missing:
                errors.append(f"D3 slide {sid}: {len(missing)} bullet(s) not in the built slide "
                              f"(first: {missing[0][:60]!r})")
            sizes = []
            for sh in body_shapes:
                if norm(sh.get("text") or "") and any(norm(b)[:25] in norm(sh.get("text") or "") for b in bullets):
                    sizes += sh.get("font_sizes") or []
            body_pt = min(sizes) if sizes else None
            if body_pt is not None and body_pt < min_pt - 0.01:
                errors.append(f"D3 slide {sid}: body font {body_pt}pt < min {min_pt}pt")
            # overflow check at the actual font size
            if body_pt is not None:
                shape = next((sh for sh in body_shapes
                              if any(norm(b)[:25] in norm(sh.get("text") or "") for b in bullets)), None)
                if shape and shape.get("w") and shape.get("h"):
                    fit = pptxlib.fit_paragraphs(bullets, shape["w"], shape["h"], start_pt=body_pt,
                                                 min_pt=body_pt, space_after=6)
                    if not fit["fits"]:
                        errors.append(f"D3 slide {sid}: body text overflows the placeholder at {body_pt}pt "
                                      f"({fit['height_pt']}pt > {fit['available_pt']}pt)")
        # D4 notes
        notes = (s.get("notes") or "").strip()
        if not notes:
            errors.append(f"D4 slide {sid}: no speaker notes in the built deck")
        else:
            slide_text = title + "\n" + "\n".join(bullets)
            sw = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", slide_text.lower()))
            nw = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", notes.lower()))
            if sw and len(sw & nw) / len(sw) > 0.85:
                errors.append(f"D4 slide {sid}: notes repeat the slide text")
        # D5 pictures
        for pic in [sh for sh in s["shapes"] if sh["kind"] == "pic"]:
            media = pic.get("media")
            if not media:
                errors.append(f"D5 slide {sid}: picture without media target")
                continue
            with zipfile.ZipFile(deck) as zd:
                if media not in zd.namelist():
                    errors.append(f"D5 slide {sid}: media part missing: {media}")
                    continue
                size = img_size_bytes(zd.read(media))
            if size and pic.get("w") and pic.get("h"):
                ar_src = size[0] / size[1]
                ar_box = pic["w"] / pic["h"]
                rel = abs(ar_box - ar_src) / ar_src
                crop = pic.get("crop")
                checks["images"].append({"slide": sid, "media": media, "source_px": list(size),
                                         "aspect_src": round(ar_src, 4), "aspect_placed": round(ar_box, 4),
                                         "relative_error": round(rel, 4), "cropped": bool(crop)})
                if rel > 0.03 and not crop:
                    errors.append(f"D5 slide {sid}: picture stretched (aspect {ar_box:.3f} vs source {ar_src:.3f})")
        # D6 footer / page number
        if plan.get("page_numbers", True) and norm_role(sp.get("role")) != "title":
            layout = layout_by_name(tprofile, sp.get("layout"))
            inherited = bool(layout and any(ph.get("type") == "sldNum" for ph in layout.get("placeholders", [])))
            has_num = any(sh["kind"] == "sp" and (sh.get("text") or "").strip() == str(i) for sh in s["shapes"])
            if not (inherited or has_num):
                errors.append(f"D6 slide {sid}: page number missing (no slide-number placeholder and no textbox)")
        if plan.get("footer_text"):
            layout = layout_by_name(tprofile, sp.get("layout"))
            inherited = bool(layout and any(ph.get("type") == "ftr" for ph in layout.get("placeholders", [])))
            has_f = any(plan["footer_text"] in (sh.get("text") or "") for sh in s["shapes"])
            if not (inherited or has_f):
                warnings.append(f"W slide {sid}: footer text not found and layout has no footer placeholder")
        # D7 evidence + numbers
        ev = sp.get("evidence") or []
        texts = []
        for e in ev:
            if isinstance(e, str):
                e = {"ref": e}
            t = resolve_ref(sources, e.get("ref", ""))
            if t is None:
                errors.append(f"D7 slide {sid}: evidence ref does not resolve: {e.get('ref')!r}")
            else:
                texts.append(t)
        for b in sp.get("bullets", []):
            if isinstance(b, dict) and b.get("source"):
                t = resolve_ref(sources, b["source"])
                if t:
                    texts.append(t)
        tbl_spec = sp.get("table") if isinstance(sp.get("table"), dict) else None
        tbl_texts = []
        if tbl_spec:
            if tbl_spec.get("source_ref"):
                t = resolve_ref(sources, tbl_spec["source_ref"])
                if t:
                    texts.append(t)
            for h in tbl_spec.get("headers") or []:
                tbl_texts.append(str(h))
            for row in tbl_spec.get("rows") or []:
                tbl_texts.extend(str(c) for c in row)
        for sh in s.get("shapes", []):
            if sh.get("kind") == "table" and sh.get("text"):
                tbl_texts.append(sh["text"])
        slide_text = (title + "\n" + "\n".join(bullets)
                      + ("\n" + "\n".join(tbl_texts) if tbl_texts else ""))
        for n in slide_numbers(slide_text):
            if not any(number_in_text(n, t) for t in texts):
                errors.append(f"D7 slide {sid}: number {n!r} not in cited evidence/sources")
        # D9 geometric bounding-box overlap & internal marker leakage
        for col in check_slide_collisions(s.get("shapes", [])):
            errors.append(f"D9 slide {sid}: {col}")
        for sh in s.get("shapes", []):
            sh_txt = (sh.get("text") or "").strip()
            if sh_txt:
                lm = LEAK_RE.search(sh_txt)
                if lm:
                    errors.append(f"D9 slide {sid}: internal marker {lm.group(0)!r} leaked in built slide text")
        checks["slides"].append({"id": sid, "layout": s.get("layout_name"), "notes_chars": len(notes),
                                 "bullets": len(bullets), "role": norm_role(sp.get("role"))})

    # D8 render
    if not render:
        errors.append("D8 render_report.json missing — run render_preview.py")
    else:
        pdf = render.get("pdf")
        if not pdf or not Path(pdf).exists():
            errors.append("D8 no PDF preview produced (use LibreOffice or the runtime office renderer)")
        else:
            pages = render.get("pdf_pages")
            if pages != len(slides_plan):
                errors.append(f"D8 PDF pages {pages} != slides {len(slides_plan)}")
        if render.get("render_mode") == "schematic_preview":
            warnings.append("W PDF/PNG are a schematic Pillow preview, not a real Office render; "
                            "call the runtime office-renderer on the .pptx and rerun render_preview.py --pdf")
        pngs = render.get("pngs") or []
        if len(pngs) < len(slides_plan):
            warnings.append(f"W only {len(pngs)} slide PNG previews for {len(slides_plan)} slides")
    checks["render"] = {"renderer": render.get("renderer"), "render_mode": render.get("render_mode"),
                        "pdf": render.get("pdf"), "pdf_pages": render.get("pdf_pages"),
                        "pngs": len(render.get("pngs") or [])}

    report = {"status": "PASS" if not errors else "FAIL", "errors": errors, "warnings": warnings,
              "checks": checks}
    (work / "deck_validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                               encoding="utf-8")
    for e in errors:
        print("ERROR:", e)
    for w in warnings:
        print("WARN:", w)
    print(f"RESULT: {report['status']} ({len(errors)} errors, {len(warnings)} warnings; "
          f"{prof['slide_count']} slides, {len(checks['images'])} pictures)")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
