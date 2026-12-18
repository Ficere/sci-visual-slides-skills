#!/usr/bin/env python3
"""plan_migration.py — deterministic migration plan: source deck -> target template.

For every source slide it extracts the content (title, subtitle, body paragraphs,
tables, pictures, speaker notes), picks a target layout from the template, computes
font sizes that fit the target placeholders (splitting a slide into continuation
slides when the body cannot fit at min_pt), extracts pictures into <work>/assets
with their source aspect ratio, and records a source->target slide mapping.

Writes <work>/migration_plan.json and <work>/slide_mapping.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pptxlib  # noqa: E402

TITLE_TYPES = ("title", "ctrTitle")
SKIP_TYPES = ("ftr", "sldNum", "dt")
BODY_PH = ("body", "obj", "pic", "chart", "tbl", "dt")


def layout_by_name(profile: dict, name: str | None) -> dict | None:
    if not name:
        return None
    for m in profile.get("masters", []):
        for l in m.get("layouts", []):
            if l["name"].strip().lower() == name.strip().lower():
                return l
    return None


def layout_names(profile: dict) -> list[str]:
    out = []
    for m in profile.get("masters", []):
        for l in m.get("layouts", []):
            out.append(l["name"])
    return out


def ph_geom(layout: dict | None, types: tuple[str, ...], fallback: tuple[float, float, float, float]):
    if layout:
        for ph in layout.get("placeholders", []):
            if ph.get("type") in types and ph.get("w"):
                return ph["w"], ph["h"]
    w, h = fallback[0], fallback[1]
    return int(w * pptxlib.EMU_IN), int(h * pptxlib.EMU_IN)


def pick_layout(profile: dict, source_slide: dict, is_first: bool) -> str:
    names = layout_names(profile)
    lower = {n.lower(): n for n in names}
    has_body = bool(source_slide["body"])
    has_pic = bool(source_slide["pictures"])
    has_sub = bool(source_slide.get("subtitle"))
    candidates = []
    if is_first and has_sub:
        candidates += ["Title Slide", "Title and Content"]
    if has_body and has_pic:
        candidates += ["Two Content", "Title and Content"]
    elif has_body:
        candidates += ["Title and Content", "Title and Content"]
    elif has_pic:
        candidates += ["Picture with Caption", "Content with Caption", "Title and Content"]
    elif has_sub:
        candidates += ["Section Header", "Title Slide", "Title Only"]
    else:
        candidates += ["Title Only", "Title and Content", "Blank"]
    for c in candidates:
        if c.lower() in lower:
            return lower[c.lower()]
    return names[0] if names else "Title and Content"


def extract_source_slide(sprof: dict, idx: int, zip_path: Path, assets: Path) -> dict:
    s = sprof["slides"][idx - 1]
    title = ""
    subtitle = ""
    body: list[str] = []
    pictures = []
    tables = 0
    unsupported = []
    # title
    for sh in s["shapes"]:
        if sh["kind"] == "sp" and sh.get("ph_type") in TITLE_TYPES and (sh.get("text") or "").strip():
            title = sh["text"].strip().split("\n")[0].strip()
            break
    if not title:
        for sh in s["shapes"]:
            if sh["kind"] == "sp" and (sh.get("text") or "").strip() and sh.get("ph_type") not in SKIP_TYPES:
                t = sh["text"].strip().split("\n")[0].strip()
                if len(t) <= 160:
                    title = t
                    break
    if not title:
        title = f"Slide {idx}"
    # subtitle
    for sh in s["shapes"]:
        if sh["kind"] == "sp" and sh.get("ph_type") in ("subTitle",) and (sh.get("text") or "").strip():
            subtitle = sh["text"].strip()
            break
    if not subtitle and idx == 1:
        for sh in s["shapes"]:
            if sh["kind"] == "sp" and (sh.get("text") or "").strip():
                t = sh["text"].strip()
                if t != title and sh.get("ph_type") not in TITLE_TYPES and sh.get("ph_type") not in SKIP_TYPES:
                    subtitle = t
                    break
    # body paragraphs (text shapes + table text)
    for sh in s["shapes"]:
        if sh["kind"] == "sp":
            if sh.get("ph_type") in TITLE_TYPES or sh.get("ph_type") in SKIP_TYPES:
                continue
            t = (sh.get("text") or "").strip()
            if not t or t == title or t == subtitle:
                continue
            paras = [p.strip() for p in sh.get("paragraphs", []) if p.strip()]
            if not paras:
                paras = [ln.strip() for ln in t.split("\n") if ln.strip()]
            body.extend(paras)
        elif sh["kind"] == "table":
            tables += 1
            for ln in (sh.get("text") or "").split("\n"):
                if ln.strip():
                    body.append(ln.strip())
        elif sh["kind"] == "pic":
            media = sh.get("media")
            if not media:
                continue
            ext = Path(media).suffix or ".png"
            name = f"src_s{idx}_{len(pictures) + 1}{ext}"
            target = assets / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(zip_path) as z:
                if media in z.namelist():
                    target.write_bytes(z.read(media))
            size = pptxlib.image_size(target) if target.exists() else None
            if size is None:
                unsupported.append(f"picture {media}: unreadable image size")
                continue
            pictures.append({"file": name, "source_media": media, "source_slide": idx,
                             "source_px": list(size),
                             "source_aspect": round(size[0] / size[1], 4)})
    return {"index": idx, "source_layout": s.get("layout_name"), "title": title,
            "subtitle": subtitle, "body": body, "pictures": pictures,
            "notes": (s.get("notes") or "").strip(), "tables": tables,
            "unsupported": unsupported}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", required=True)
    ap.add_argument("--min-pt", type=float, default=None)
    ap.add_argument("--max-slides", type=int, default=None)
    a = ap.parse_args()
    work = Path(a.work)
    input_dir = Path(a.input)
    assets = work / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    tprof = json.loads((work / "template_profile.json").read_text(encoding="utf-8")) \
        if (work / "template_profile.json").exists() else {}
    sprof = json.loads((work / "source_deck_profile.json").read_text(encoding="utf-8")) \
        if (work / "source_deck_profile.json").exists() else {}
    if not tprof:
        print("ERROR: template_profile.json missing — run inspect_pptx.py")
        return 2
    summary = json.loads((work / "case_summary.json").read_text(encoding="utf-8")) \
        if (work / "case_summary.json").exists() else {}
    dc = summary.get("deck_constraints") or {}
    def pick_num(keys, default):
        for k, v in dc.items():
            if any(x in k for x in keys):
                try:
                    return float(v)
                except Exception:
                    continue
        return default
    min_pt = a.min_pt if a.min_pt is not None else pick_num(("min_pt", "min_font"), 14.0)
    title_pt = pick_num(("title_pt",), 32.0)
    body_pt = pick_num(("body_pt",), 20.0)
    max_slides = a.max_slides if a.max_slides is not None else pick_num(("max_slides", "slide_limit", "slides_max", "slide_count"), None)
    max_slides = int(max_slides) if max_slides else None
    page_numbers = True
    footer_text = ""
    for k, v in dc.items():
        if "page_number" in k:
            page_numbers = str(v).lower() not in ("false", "0", "no", "none")
        if "footer" in k and isinstance(v, str):
            footer_text = v
    case = summary.get("case", {}) or {}
    for k in ("page_numbers", "footer_text"):
        if k in case:
            if k == "page_numbers":
                page_numbers = bool(case[k])
            else:
                footer_text = str(case[k])
    crop_mode = False
    for k, v in dc.items():
        if "crop" in k and str(v).lower() in ("true", "1", "yes", "fill", "crop"):
            crop_mode = True

    source_path = Path(sprof.get("path") or "") if sprof else None
    slides_out = []
    coverage = []
    limitations = []
    if sprof and source_path and source_path.exists():
        for idx in range(1, sprof["slide_count"] + 1):
            src = extract_source_slide(sprof, idx, source_path, assets)
            layout_name = pick_layout(tprof, src, is_first=(idx == 1))
            layout = layout_by_name(tprof, layout_name)
            tw, th = ph_geom(layout, TITLE_TYPES, (11.3, 1.1, 0.6, 0.3))
            bw, bh = ph_geom(layout, BODY_PH, (11.3, 4.6, 0.6, 1.7))
            title = src["title"]
            tfit = pptxlib.fit_title(title, tw, th, start_pt=title_pt, min_pt=max(14.0, min_pt))
            if not tfit["fits"]:
                limitations.append(f"source slide {idx}: title does not fit at {tfit['pt']}pt")
            chunks: list[list[str]] = []
            if src["body"]:
                cur: list[str] = []
                for b in src["body"]:
                    trial = cur + [b]
                    f = pptxlib.fit_paragraphs(trial, bw, bh, start_pt=min_pt, min_pt=min_pt)
                    if f["fits"] or not cur:
                        cur = trial
                    else:
                        chunks.append(cur)
                        cur = [b]
                if cur:
                    chunks.append(cur)
            else:
                chunks = [[]]
            first_target = None
            for ci, chunk in enumerate(chunks):
                tid = f"t{len(slides_out) + 1}"
                if first_target is None:
                    first_target = tid
                t = title if ci == 0 else f"{title} (cont.)"
                t2 = pptxlib.fit_title(t, tw, th, start_pt=title_pt, min_pt=max(14.0, min_pt))
                bfit = pptxlib.fit_paragraphs(chunk, bw, bh, start_pt=body_pt, min_pt=min_pt) \
                    if chunk else {"pt": body_pt, "fits": True, "lines": []}
                if not bfit["fits"]:
                    limitations.append(f"source slide {idx} chunk {ci + 1}: body does not fit at {min_pt}pt "
                                       f"({bfit['height_pt']}pt > {bfit['available_pt']}pt)")
                spec = {
                    "id": tid,
                    "source_slides": [idx],
                    "source_slide": idx,
                    "continuation": ci > 0,
                    "layout": layout_name,
                    "title": t,
                    "subtitle": src["subtitle"] if (ci == 0 and src["subtitle"]) else "",
                    "bullets": chunk,
                    "pictures": src["pictures"] if ci == 0 else [],
                    "notes": src["notes"] if ci == 0 else
                    (f"Continued from slide {idx}: the remaining points complete the same claim. "
                     "Walk through them at the same level of detail before moving on."),
                    "fit": {"title_pt": t2["pt"], "title_fits": t2["fits"],
                            "body_pt": bfit["pt"], "body_fits": bfit["fits"],
                            "body_lines": sum(bfit.get("lines", []) or []),
                            "overflow": (not t2["fits"]) or (not bfit["fits"])},
                    "image_fit": ("crop" if crop_mode else "contain"),
                }
                slides_out.append(spec)
            coverage.append({"source_slide": idx, "title": src["title"],
                             "target_slides": [s["id"] for s in slides_out if s["source_slide"] == idx],
                             "bullets": len(src["body"]), "pictures": len(src["pictures"]),
                             "notes_preserved": bool(src["notes"]),
                             "source_layout": src["source_layout"],
                             "source_notes_chars": len(src["notes"])})
            for u in src.get("unsupported", []):
                limitations.append(f"source slide {idx}: {u}")
    else:
        limitations.append("no source deck profile found: built the deck from text materials only")
        # fall back: one slide per heading in sources (if any)
        slides_out.append({"id": "t1", "source_slides": [], "source_slide": 0, "continuation": False,
                           "layout": layout_names(tprof)[0] if layout_names(tprof) else "Title and Content",
                           "title": summary.get("case_id", "Presentation"), "subtitle": "", "bullets": [],
                           "pictures": [], "notes": "No source deck was provided; the deck was generated from the case materials.",
                           "fit": {"title_pt": title_pt, "title_fits": True, "body_pt": body_pt,
                                   "body_fits": True, "body_lines": 0, "overflow": False},
                           "image_fit": "contain"})
    if max_slides and len(slides_out) > max_slides:
        limitations.append(f"content-preserving split produced {len(slides_out)} slides > max_slides {max_slides}; "
                           "content was kept rather than truncated")
    plan = {
        "case_id": summary.get("case_id") or case.get("case_id") or "unknown-case",
        "template": str(tprof.get("path")),
        "source_deck": str(source_path) if source_path else None,
        "min_pt": min_pt, "title_pt": title_pt, "body_pt": body_pt,
        "max_slides": max_slides,
        "page_numbers": page_numbers, "footer_text": footer_text,
        "image_fit": "crop" if crop_mode else "contain",
        "slides": slides_out,
        "source_coverage": coverage,
        "limitations": limitations,
    }
    (work / "migration_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
    mapping = {
        "case_id": plan["case_id"],
        "source_deck": plan["source_deck"],
        "template": plan["template"],
        "source_slide_count": sprof.get("slide_count") if sprof else 0,
        "target_slide_count": len(slides_out),
        "source_slides": coverage,
        "target_slides": [{"id": s["id"], "source_slides": s["source_slides"],
                           "layout": s["layout"], "title": s["title"],
                           "continuation": s["continuation"],
                           "bullets": len(s["bullets"]), "pictures": [p["file"] for p in s["pictures"]],
                           "fit": s["fit"]} for s in slides_out],
    }
    (work / "slide_mapping.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2),
                                             encoding="utf-8")
    print(f"PLAN: {len(slides_out)} target slides from {sprof.get('slide_count', 0) if sprof else 0} source slides "
          f"(min_pt={min_pt}, max_slides={max_slides}, layouts={sorted(set(s['layout'] for s in slides_out))})")
    for s in slides_out:
        print(f"  {s['id']}: src {s['source_slides']} layout={s['layout']!r} title_pt={s['fit']['title_pt']} "
              f"body_pt={s['fit']['body_pt']} bullets={len(s['bullets'])} pics={len(s['pictures'])} "
              f"cont={s['continuation']} overflow={s['fit']['overflow']}")
    for l in limitations:
        print("WARN:", l)
    print("NEXT: python3 scripts/migrate_deck.py --input <input> --work <work> --out <out>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
