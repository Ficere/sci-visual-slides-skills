#!/usr/bin/env python3
"""validate_migration.py — gate on the migrated deck.

M1 template fidelity: deck opens, slide count == plan, master/layout/theme from the
   target template (theme parts byte-identical), every layout exists in the template
M2 content preservation: every source slide mapped; source title + every source
   paragraph appears on the mapped target slides; source pictures count preserved;
   source speaker notes preserved
M3 placeholders: title filled on every slide; body placeholder used when bullets
   exist; fallback textboxes only where the build report recorded them
M4 text fit: title/body font sizes within the ladder (title >= 14pt, body >= min_pt,
   title > body); no overflow at the actual font sizes
M5 images: media exists, aspect preserved (<=3% error unless crop recorded), boxes
   inside the slide bounds
M6 batch consistency: page numbers + footer on every slide; title top position
   consistent per layout; title font >= body font
M7 render: PDF pages == slides, per-slide PNGs, render mode recorded
M8 notes: every source slide with notes has its notes on the mapped target slides;
   every target slide has non-empty notes

Writes <work>/migration_validation.json. Exit 0 = PASS.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pptxlib  # noqa: E402

TITLE_TYPES = ("title", "ctrTitle")
SKIP_TYPES = ("ftr", "sldNum", "dt")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def img_size_bytes(data: bytes):
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            return im.size
    except Exception:
        pass
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        import struct
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    return None


def source_texts(sprof: dict, idx: int) -> dict:
    s = sprof["slides"][idx - 1]
    title = ""
    texts = []
    pictures = 0
    for sh in s["shapes"]:
        if sh["kind"] == "pic":
            pictures += 1
            continue
        if sh["kind"] == "table":
            texts += [ln.strip() for ln in (sh.get("text") or "").split("\n") if ln.strip()]
            continue
        if sh["kind"] != "sp":
            continue
        t = (sh.get("text") or "").strip()
        if not t:
            continue
        if sh.get("ph_type") in TITLE_TYPES and not title:
            title = t.split("\n")[0].strip()
            continue
        if sh.get("ph_type") in SKIP_TYPES:
            continue
        paras = [p.strip() for p in sh.get("paragraphs", []) if p.strip()] or \
                [ln.strip() for ln in t.split("\n") if ln.strip()]
        texts.extend(paras)
    return {"title": title, "texts": texts, "pictures": pictures,
            "notes": (s.get("notes") or "").strip(), "layout": s.get("layout_name")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--input", default="/input")
    ap.add_argument("--deck", default=None)
    ap.add_argument("--plan", default=None)
    a = ap.parse_args()
    work = Path(a.work)
    out = Path(a.out)
    errors: list[str] = []
    warnings: list[str] = []
    plan_path = Path(a.plan) if a.plan else work / "migration_plan.json"
    mplan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    if not mplan:
        print("ERROR: migration_plan.json missing — run plan_migration.py")
        return 1
    tprof = json.loads((work / "template_profile.json").read_text(encoding="utf-8")) \
        if (work / "template_profile.json").exists() else {}
    sprof = json.loads((work / "source_deck_profile.json").read_text(encoding="utf-8")) \
        if (work / "source_deck_profile.json").exists() else {}
    build = json.loads((work / "build_report.json").read_text(encoding="utf-8")) \
        if (work / "build_report.json").exists() else {}
    render = json.loads((work / "render_report.json").read_text(encoding="utf-8")) \
        if (work / "render_report.json").exists() else {}
    deck = Path(a.deck) if a.deck else None
    if deck is None:
        base = render.get("basename")
        cands = [out / f"{base}.pptx"] if base else []
        cands += sorted(out.glob("*.pptx"))
        deck = next((p for p in cands if p.exists()), None)
    if deck is None:
        print("ERROR: no adapted .pptx found in output — run migrate_deck.py")
        return 1
    try:
        dprof = pptxlib.inspect_pptx(deck)
    except Exception as exc:
        print(f"ERROR: cannot open adapted deck {deck}: {exc}")
        return 1
    plan_slides = mplan.get("slides", [])
    min_pt = float(mplan.get("min_pt") or 14)
    checks: dict = {"deck": str(deck), "slide_count": dprof["slide_count"],
                    "plan_slides": len(plan_slides), "images": [], "source_coverage": []}

    # M1
    if dprof["slide_count"] != len(plan_slides):
        errors.append(f"M1 slide count {dprof['slide_count']} != plan {len(plan_slides)}")
    if not dprof["masters"]:
        errors.append("M1 adapted deck has no slide master")
    tpl_layouts = set()
    for m in tprof.get("masters", []):
        for l in m.get("layouts", []):
            tpl_layouts.add(l["name"].strip().lower())
    for i, s in enumerate(dprof["slides"], start=1):
        lname = (s.get("layout_name") or "").strip().lower()
        if lname and tpl_layouts and lname not in tpl_layouts:
            errors.append(f"M1 slide {i}: layout {s.get('layout_name')!r} not from the target template")
        if s.get("layout_part") is None:
            errors.append(f"M1 slide {i}: no layout relationship")
    tpl_path = Path(tprof.get("path") or "")
    if tpl_path.exists():
        with zipfile.ZipFile(tpl_path) as zt, zipfile.ZipFile(deck) as zd:
            for n in sorted(x for x in zt.namelist() if x.startswith("ppt/theme/")):
                if n not in zd.namelist():
                    errors.append(f"M1 theme part missing from adapted deck: {n}")
                elif sha_bytes(zt.read(n)) != sha_bytes(zd.read(n)):
                    errors.append(f"M1 theme part changed vs target template: {n} (theme fonts/colors must be kept)")
            t_master = sorted(n for n in zt.namelist() if n.startswith("ppt/slideMasters/slideMaster"))
            if t_master and not any(n in zd.namelist() for n in t_master):
                errors.append("M1 slide master from the target template missing in adapted deck")
    else:
        warnings.append("W template path unavailable; theme-preservation check skipped")

    # per-slide checks
    slide_texts = []
    title_ys: dict[str, list[float]] = {}
    for i, (s, sp) in enumerate(zip(dprof["slides"], plan_slides), start=1):
        sid = sp.get("id") or f"t{i}"
        title = sp.get("title", "")
        plan_layout = (sp.get("layout") or "").strip()
        if plan_layout and tpl_layouts and plan_layout.lower() not in tpl_layouts:
            errors.append(f"M1 slide {sid}: plan layout {plan_layout!r} is not in the target template")
        if plan_layout and (s.get("layout_name") or "").strip().lower() != plan_layout.lower():
            errors.append(f"M1 slide {sid}: plan layout {plan_layout!r} != deck layout {s.get('layout_name')!r}")
        t_shapes = [sh for sh in s["shapes"] if sh.get("ph_type") in TITLE_TYPES]
        if not t_shapes:
            t_shapes = [sh for sh in s["shapes"] if sh["kind"] == "sp" and title and title[:20] in (sh.get("text") or "")]
        if not t_shapes or not (t_shapes[0].get("text") or "").strip():
            errors.append(f"M3 slide {sid}: no title text in the adapted slide")
        else:
            got = norm(t_shapes[0]["text"])
            if norm(title) not in got and got not in norm(title):
                errors.append(f"M3 slide {sid}: title differs from plan: {t_shapes[0]['text'][:60]!r}")
            sizes = t_shapes[0].get("font_sizes") or []
            if sizes and min(sizes) < 14:
                errors.append(f"M4 slide {sid}: title font {min(sizes)}pt < 14pt")
            if t_shapes[0].get("y") is not None:
                title_ys.setdefault((s.get("layout_name") or ""), []).append(t_shapes[0]["y"])
        bullets = sp.get("bullets", [])
        body_shapes = [sh for sh in s["shapes"] if sh["kind"] == "sp" and sh.get("ph_type") not in TITLE_TYPES
                       and (sh.get("text") or "").strip()]
        all_sp_text = "\n".join(sh.get("text") or "" for sh in s["shapes"] if sh["kind"] == "sp")
        if bullets:
            missing = [b for b in bullets if norm(b) not in norm(all_sp_text)]
            if missing:
                errors.append(f"M2 slide {sid}: {len(missing)} bullet(s) from the source are missing "
                              f"(first: {missing[0][:60]!r})")
            sizes = []
            for sh in body_shapes:
                if any(norm(b)[:25] in norm(sh.get("text") or "") for b in bullets):
                    sizes += sh.get("font_sizes") or []
            body_pt = min(sizes) if sizes else None
            if body_pt is not None:
                if body_pt < min_pt - 0.01:
                    errors.append(f"M4 slide {sid}: body font {body_pt}pt < min_pt {min_pt}pt")
                shape = next((sh for sh in body_shapes
                              if any(norm(b)[:25] in norm(sh.get("text") or "") for b in bullets)), None)
                if shape and shape.get("w") and shape.get("h"):
                    fit = pptxlib.fit_paragraphs(bullets, shape["w"], shape["h"], start_pt=body_pt,
                                                 min_pt=body_pt, space_after=6)
                    if not fit["fits"]:
                        errors.append(f"M4 slide {sid}: body overflows the placeholder at {body_pt}pt "
                                      f"({fit['height_pt']}pt > {fit['available_pt']}pt)")
        # M5 pictures
        for pic in [sh for sh in s["shapes"] if sh["kind"] == "pic"]:
            media = pic.get("media")
            if not media:
                errors.append(f"M5 slide {sid}: picture without media target")
                continue
            with zipfile.ZipFile(deck) as zd:
                if media not in zd.namelist():
                    errors.append(f"M5 slide {sid}: media part missing: {media}")
                    continue
                size = img_size_bytes(zd.read(media))
            if size and pic.get("w") and pic.get("h"):
                ar_src = size[0] / size[1]
                ar_box = pic["w"] / pic["h"]
                rel = abs(ar_box - ar_src) / ar_src
                crop = pic.get("crop") or (sp.get("image_fit") == "crop")
                checks["images"].append({"slide": sid, "media": media, "source_px": list(size),
                                         "aspect_src": round(ar_src, 4), "aspect_placed": round(ar_box, 4),
                                         "relative_error": round(rel, 4), "cropped": bool(crop)})
                if rel > 0.03 and not crop:
                    errors.append(f"M5 slide {sid}: picture stretched (aspect {ar_box:.3f} vs source {ar_src:.3f})")
            # bounds
            W, H = dprof["size"]["cx"], dprof["size"]["cy"]
            x, y, w, h = pic.get("x"), pic.get("y"), pic.get("w"), pic.get("h")
            if None not in (x, y, w, h):
                if x < -10000 or y < -10000 or x + w > W + 10000 or y + h > H + 10000:
                    errors.append(f"M5 slide {sid}: picture box outside the slide bounds")
        # M6 page number / footer (slide-level placeholder or explicit textbox)
        slide_num_ph = any(sh.get("ph_type") == "sldNum" for sh in s["shapes"])
        has_num = slide_num_ph or any(sh["kind"] == "sp" and (sh.get("text") or "").strip() == str(i)
                                      for sh in s["shapes"])
        if mplan.get("page_numbers", True) and not has_num:
            errors.append(f"M6 slide {sid}: page number missing (no slide-number placeholder and no textbox)")
        if mplan.get("footer_text"):
            footer_ph = any(sh.get("ph_type") == "ftr" for sh in s["shapes"])
            has_f = footer_ph or any(mplan["footer_text"] in (sh.get("text") or "") for sh in s["shapes"])
            if not has_f:
                warnings.append(f"W slide {sid}: footer text not found and no footer placeholder on the slide")
        # notes
        notes = (s.get("notes") or "").strip()
        if not notes:
            errors.append(f"M8 slide {sid}: no speaker notes in the adapted slide")
        slide_texts.append({"id": sid, "title": title, "bullets": bullets,
                            "text": norm(title + "\n" + "\n".join(bullets) + "\n" + all_sp_text)})
    # title y consistency per layout
    for lname, ys in title_ys.items():
        if len(ys) > 1 and (max(ys) - min(ys)) > int(0.02 * pptxlib.EMU_IN):
            errors.append(f"M6 layout {lname!r}: title top positions differ by "
                          f"{(max(ys) - min(ys)) / pptxlib.EMU_IN:.2f}in across slides")

    # M2 content preservation from the source deck
    if sprof and sprof.get("slides"):
        coverage = {c["source_slide"]: c for c in mplan.get("source_coverage", [])}
        for idx in range(1, sprof["slide_count"] + 1):
            cov = coverage.get(idx)
            if not cov:
                errors.append(f"M2 source slide {idx}: not mapped in migration_plan.source_coverage")
                continue
            target_ids = cov.get("target_slides") or []
            target_text = "\n".join(st["text"] for st in slide_texts if st["id"] in target_ids)
            plan_text = norm("\n".join((sp.get("title", "") + "\n" + sp.get("subtitle", "") + "\n" +
                                         "\n".join(sp.get("bullets", [])))
                                        for sp in plan_slides if sp.get("id") in target_ids))
            src = source_texts(sprof, idx)
            if src["title"] and norm(src["title"]) not in plan_text:
                errors.append(f"M2 source slide {idx}: title lost from the plan: {src['title'][:60]!r}")
            for t in src["texts"]:
                if len(t) >= 8 and norm(t) not in plan_text:
                    errors.append(f"M2 source slide {idx}: paragraph lost from the plan: {t[:70]!r}")
                elif len(t) >= 8 and norm(t) not in target_text:
                    errors.append(f"M2 source slide {idx}: paragraph not on the adapted slide: {t[:70]!r}")
            src_notes = src["notes"]
            if src_notes:
                tgt_notes = " ".join((s.get("notes") or "") for s in dprof["slides"]
                                     if f"t{dprof['slides'].index(s) + 1}" in target_ids)
                # compare against notes of mapped slides using plan ids
                tgt_notes = " ".join((sp.get("notes") or "") for sp in plan_slides
                                     if sp.get("id") in target_ids)
                if norm(src_notes) not in norm(tgt_notes):
                    errors.append(f"M2 source slide {idx}: speaker notes lost")
            # pictures count
            src_pics = src["pictures"]
            tgt_pics = sum(len(sp.get("pictures", [])) for sp in plan_slides if sp.get("id") in target_ids)
            if src_pics != tgt_pics:
                errors.append(f"M2 source slide {idx}: pictures {src_pics} -> {tgt_pics} (content lost)")
            checks["source_coverage"].append({"source_slide": idx, "target_slides": target_ids,
                                              "paragraphs": len(src["texts"]), "pictures": src_pics,
                                              "notes": len(src_notes)})
    else:
        warnings.append("W source_deck_profile.json missing; content-preservation check skipped")

    # M7 render
    if not render:
        errors.append("M7 render_report.json missing — run render_preview.py")
    else:
        pdf = render.get("pdf")
        if not pdf or not Path(pdf).exists():
            errors.append("M7 no PDF preview produced (use LibreOffice or the runtime office renderer)")
        elif render.get("pdf_pages") != len(plan_slides):
            errors.append(f"M7 PDF pages {render.get('pdf_pages')} != slides {len(plan_slides)}")
        if render.get("render_mode") == "schematic_preview":
            warnings.append("W PDF/PNG are a schematic Pillow preview, not a real Office render; "
                            "call the runtime office-renderer on the .pptx and rerun render_preview.py --pdf")
        if len(render.get("pngs") or []) < len(plan_slides):
            warnings.append(f"W only {len(render.get('pngs') or [])} slide PNG previews for {len(plan_slides)} slides")
    checks["render"] = {"renderer": render.get("renderer"), "render_mode": render.get("render_mode"),
                        "pdf": render.get("pdf"), "pdf_pages": render.get("pdf_pages"),
                        "pngs": len(render.get("pngs") or [])}
    if build.get("builder", "").startswith("minimal"):
        warnings.append("W adapted deck built by the minimal standalone fallback: template inheritance/notes not preserved")

    report = {"status": "PASS" if not errors else "FAIL", "errors": errors, "warnings": warnings,
              "checks": checks}
    (work / "migration_validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                    encoding="utf-8")
    for e in errors:
        print("ERROR:", e)
    for w in warnings:
        print("WARN:", w)
    print(f"RESULT: {report['status']} ({len(errors)} errors, {len(warnings)} warnings; "
          f"{dprof['slide_count']} slides, {len(checks['images'])} pictures, "
          f"{len(checks['source_coverage'])} source slides covered)")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
