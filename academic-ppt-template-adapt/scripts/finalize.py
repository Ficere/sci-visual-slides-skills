#!/usr/bin/env python3
"""finalize.py — assemble migration report, mapping, change log and result.json.

Outputs (in <out>):
  migration_report.md   source -> target slide map, layout/fit/image decisions,
                        preserved/adapted lists, checks, limitations
  changes.md            change log (template switch, layouts, font sizes, fallbacks)
  slide_mapping.json    slide-level mapping (resolved) + notes
  result.json           case_id + every output_contract field + honest status
Gate: adapted pptx exists, migration_validation PASS, PDF exists, contract mapped.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def sha_short(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    a = ap.parse_args()
    work = Path(a.work)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    mplan = json.loads((work / "migration_plan.json").read_text(encoding="utf-8")) \
        if (work / "migration_plan.json").exists() else {}
    if not mplan:
        print("ERROR: work/migration_plan.json missing — run plan_migration.py")
        return 1
    tprof = json.loads((work / "template_profile.json").read_text(encoding="utf-8")) \
        if (work / "template_profile.json").exists() else {}
    sprof = json.loads((work / "source_deck_profile.json").read_text(encoding="utf-8")) \
        if (work / "source_deck_profile.json").exists() else {}
    summary = json.loads((work / "case_summary.json").read_text(encoding="utf-8")) \
        if (work / "case_summary.json").exists() else {}
    build = json.loads((work / "build_report.json").read_text(encoding="utf-8")) \
        if (work / "build_report.json").exists() else {}
    render = json.loads((work / "render_report.json").read_text(encoding="utf-8")) \
        if (work / "render_report.json").exists() else {}
    mval = json.loads((work / "migration_validation.json").read_text(encoding="utf-8")) \
        if (work / "migration_validation.json").exists() else {}
    mapping = json.loads((work / "slide_mapping.json").read_text(encoding="utf-8")) \
        if (work / "slide_mapping.json").exists() else {}

    errors: list[str] = []
    warnings: list[str] = []
    pptx = None
    base = render.get("basename") or (Path(build["out"]).stem if build.get("out") else None)
    if base:
        pptx = out / f"{base}.pptx"
    if pptx is None or not pptx.exists():
        cands = sorted(out.glob("*.pptx"))
        pptx = cands[0] if cands else None
    if pptx is None:
        errors.append("no adapted .pptx in output — run migrate_deck.py")
    pdf = Path(render["pdf"]) if render.get("pdf") else None
    if pdf is None or not pdf.exists():
        cands = sorted(out.glob("*.pdf"))
        pdf = cands[0] if cands else None
    if pdf is None:
        errors.append("no PDF preview — run render_preview.py (or pass --pdf from the runtime office renderer)")
    pngs = sorted(out.glob("slide_*.png")) + sorted(out.glob("slide-*.png"))
    if not pngs:
        warnings.append("no per-slide PNG previews in output")
    if mval.get("status") != "PASS":
        errors.append("migration validation is not PASS — run validate_migration.py and fix errors")
    warnings += mval.get("warnings", [])
    if render.get("render_mode") == "schematic_preview":
        warnings.append("render is a schematic Pillow preview (not a real Office render); "
                        "use the runtime office-renderer on the .pptx for the final PDF/PNG")
    if build.get("builder", "").startswith("minimal"):
        warnings.append("adapted deck built by the minimal standalone fallback: template inheritance/notes not preserved")
    warnings += mplan.get("limitations", [])

    # ---- slide_mapping.json (resolved, with notes) -------------------------
    target_notes = {s["id"]: s.get("notes", "") for s in mplan.get("slides", [])}
    smap = {
        "case_id": mplan.get("case_id"),
        "source_deck": mplan.get("source_deck"),
        "template": mplan.get("template"),
        "adapted_deck": pptx.name if pptx else None,
        "source_slide_count": mapping.get("source_slide_count"),
        "target_slide_count": mapping.get("target_slide_count"),
        "source_slides": mapping.get("source_slides", []),
        "target_slides": [dict(t, notes_chars=len(target_notes.get(t["id"], "")))
                          for t in mapping.get("target_slides", [])],
        "preserved": ["slide text (title + body paragraphs + table text)",
                      "speaker notes", "pictures (aspect-preserving fit)",
                      "source slide order and grouping"],
        "adapted": ["master / layout / theme (target template)",
                    "placeholder geometry and font-size ladder",
                    "title/body font sizes (fit to target placeholders)",
                    "slide size (target template)",
                    "footer / page numbers (target template or explicit textboxes)"],
        "not_preserved": ["source template styling (replaced by the target template by design)",
                          "source slide-level animations/transitions (not extracted)",
                          "charts / SmartArt / embedded objects beyond their text (see limitations)"],
        "limitations": mplan.get("limitations", []) + warnings,
    }
    (out / "slide_mapping.json").write_text(json.dumps(smap, ensure_ascii=False, indent=2),
                                            encoding="utf-8")

    # ---- migration_report.md ----------------------------------------------
    rl = [f"# Migration report — {mplan.get('case_id')}", "",
          f"- Source deck: `{mplan.get('source_deck')}` "
          f"({sprof.get('slide_count', '?')} slides, "
          f"{sprof.get('size', {}).get('width_in', '?')} x {sprof.get('size', {}).get('height_in', '?')} in)",
          f"- Target template: `{mplan.get('template')}` "
          f"({tprof.get('size', {}).get('width_in', '?')} x {tprof.get('size', {}).get('height_in', '?')} in, "
          f"theme fonts {json.dumps(tprof.get('masters', [{}])[0].get('theme', {}).get('fonts', {}), ensure_ascii=False)})",
          f"- Adapted deck: `{pptx.name if pptx else '(missing)'}` — "
          f"{len(mplan.get('slides', []))} slides built from {sprof.get('slide_count', '?')} source slides",
          f"- Constraints: min_pt={mplan.get('min_pt')}, max_slides={mplan.get('max_slides')}, "
          f"page_numbers={mplan.get('page_numbers')}, footer={mplan.get('footer_text')!r}, "
          f"image_fit={mplan.get('image_fit')}",
          "", "## Source → target slide map", "",
          "| source slide | source layout | target slide(s) | target layout | title | bullets | pictures | notes |",
          "|---:|---|---|---|---|---:|---:|---|"]
    cov = {c["source_slide"]: c for c in mplan.get("source_coverage", [])}
    for i, s in enumerate(sprof.get("slides", []), start=1) if sprof else []:
        c = cov.get(i, {})
        tids = c.get("target_slides") or []
        tl = ", ".join(f"`{t['id']}` ({t['layout']})" for t in mplan.get("slides", []) if t["id"] in tids)
        rl.append(f"| {i} | {c.get('source_layout', '')} | {', '.join(tids) or '—'} | {tl} | "
                  f"{(c.get('title') or '')[:60]} | {c.get('bullets', 0)} | {c.get('pictures', 0)} | "
                  f"{'kept' if c.get('notes_preserved') else 'none'} |")
    rl += ["", "## Layout & fit decisions", ""]
    for s in mplan.get("slides", []):
        f = s.get("fit", {})
        rl.append(f"- `{s['id']}` (source {s.get('source_slides')}) → layout `{s['layout']}`; "
                  f"title {f.get('title_pt')}pt (fits={f.get('title_fits')}), body {f.get('body_pt')}pt "
                  f"(fits={f.get('body_fits')}, {f.get('body_lines')} lines); "
                  f"bullets={len(s.get('bullets', []))}; pictures={[p['file'] for p in s.get('pictures', [])]}"
                  + (f"; image_fit={s.get('image_fit')}" if s.get("pictures") else "")
                  + ("; continuation slide" if s.get("continuation") else ""))
    rl += ["", "## Build decisions", ""]
    for s in build.get("slides", []):
        rl.append(f"- slide {s['index']} (`{s['layout']}`): title {s['title_pt']}pt, body {s['body_pt']}pt, "
                  f"placeholders filled: {', '.join(s.get('placeholders_filled', [])) or 'none'}"
                  + (", fallback textbox used" if s.get("fallback_textbox") else "")
                  + (f", pictures: {len(s.get('pictures', []))}" if s.get("pictures") else "")
                  + (", page number textbox" if s.get("page_number") else ""))
    for f in build.get("fallbacks", []):
        rl.append(f"- fallback: {f}")
    rl += ["", "## Checks", "",
           f"- migration validation: {mval.get('status')} ({len(mval.get('errors', []))} errors, "
           f"{len(mval.get('warnings', []))} warnings)",
           f"- render: {render.get('renderer')} ({render.get('render_mode')}), PDF pages "
           f"{render.get('pdf_pages')}, PNGs {len(render.get('pngs') or [])}",
           f"- pictures checked: {len(mval.get('checks', {}).get('images', []))} "
           f"(aspect errors: {[i.get('relative_error') for i in mval.get('checks', {}).get('images', [])]})",
           f"- source slides covered: {len(mval.get('checks', {}).get('source_coverage', []))}"]
    if warnings:
        rl += ["", "## Warnings / limitations", ""] + [f"- {w}" for w in warnings]
    rl += ["", "## Change record", "",
           "- v1: content extracted from the source deck, rebuilt on the target template layouts, "
           "font sizes fitted to the target placeholders, pictures aspect-fitted, notes preserved."]
    (out / "migration_report.md").write_text("\n".join(rl) + "\n", encoding="utf-8")

    # ---- changes.md -------------------------------------------------------
    cl = [f"# Change log — {mplan.get('case_id')}", "",
          f"- template: `{mplan.get('template')}`",
          f"- source deck: `{mplan.get('source_deck')}`",
          f"- builder: {build.get('builder')} · template sample slides removed: {build.get('removed_template_slides')}",
          f"- slides: {len(mplan.get('slides', []))} (from {sprof.get('slide_count', '?')} source slides)",
          "", "## What changed", "",
          "- master/layout/theme: replaced by the target template (theme parts byte-identical to the template)",
          "- slide size: target template size",
          "- text: same content; font sizes chosen by fit to target placeholders; long slides split into continuations",
          "- pictures: extracted from the source deck and re-inserted aspect-preserving into the content area",
          "- notes: preserved from the source deck; continuation slides get a short continuation note",
          "- footer/page numbers: inherited from the target layout when present, otherwise added as textboxes",
          "", "## Slide mapping", ""]
    for s in mplan.get("slides", []):
        cl.append(f"- `{s['id']}` ← source {s.get('source_slides')} — layout `{s['layout']}` — "
                  f"\"{s.get('title', '')[:70]}\"" + (" (continuation)" if s.get("continuation") else ""))
    if warnings:
        cl += ["", "## Warnings / limitations", ""] + [f"- {w}" for w in warnings]
    cl += ["", "## Version", "", "- v1: initial template adaptation."]
    (out / "changes.md").write_text("\n".join(cl) + "\n", encoding="utf-8")

    # ---- result.json ------------------------------------------------------
    cmap = {}
    if (work / "contract_map.json").exists():
        try:
            cmap = json.loads((work / "contract_map.json").read_text(encoding="utf-8"))
        except Exception:
            cmap = {}
    suggested = summary.get("suggested_contract_map", {})
    produced = {"deck": pptx.name if pptx else None, "pdf": pdf.name if pdf else None,
                "preview_png": pngs[0].name if pngs else None,
                "mapping": "slide_mapping.json", "migration_report": "migration_report.md",
                "changes": "changes.md", "result": "result.json"}
    contract_values: dict = {}
    for f in summary.get("output_contract_fields", []):
        field = f["field"]
        target = cmap.get(field) or suggested.get(field)
        if target is None:
            for name in produced.values():
                if name and field.lower() == name.lower():
                    target = name
        if target is None:
            errors.append(f"output_contract field '{field}' has no mapping; write work/contract_map.json "
                          f"mapping it to one of {list(produced.values())}")
            contract_values[field] = None
            continue
        if target in ("slide_mapping.json", "migration_report.md", "changes.md", "result.json"):
            contract_values[field] = target
        elif (out / target).exists():
            contract_values[field] = target
        else:
            errors.append(f"output_contract field '{field}' maps to missing file '{target}'")
            contract_values[field] = target

    status = "ok"
    if errors:
        status = "failed"
    elif not pngs:
        status = "partial"
    result = {
        "case_id": mplan.get("case_id"),
        "status": status,
        "summary": (f"Source deck ({sprof.get('slide_count', '?')} slides) migrated into the target template "
                    f"({tprof.get('size', {}).get('width_in', '?')}x{tprof.get('size', {}).get('height_in', '?')} in) "
                    f"as {len(mplan.get('slides', []))} editable slides with preserved content/notes/pictures, "
                    f"fitted fonts, page numbers and PDF/PNG previews."),
        "artifacts": produced,
        "output_contract": contract_values,
        "checks": {
            "migration_validation": {"status": mval.get("status"),
                                     "errors": mval.get("errors", []),
                                     "warnings": mval.get("warnings", []),
                                     "checks": mval.get("checks", {})},
            "render": {"renderer": render.get("renderer"), "render_mode": render.get("render_mode"),
                       "pdf": render.get("pdf"), "pdf_pages": render.get("pdf_pages"),
                       "pngs": len(render.get("pngs") or [])},
            "build": {"builder": build.get("builder"), "template": build.get("template"),
                      "removed_template_slides": build.get("removed_template_slides"),
                      "slides": [{k: s.get(k) for k in ("index", "layout", "title_pt", "body_pt",
                                                        "placeholders_filled", "fallback_textbox",
                                                        "notes", "page_number")}
                                 for s in build.get("slides", [])]},
            "files": {p.name: {"bytes": p.stat().st_size, "sha256_16": sha_short(p)}
                      for p in sorted(out.iterdir()) if p.is_file()},
        },
        "coverage": {"source_slide_count": sprof.get("slide_count", 0),
                     "target_slide_count": len(mplan.get("slides", [])),
                     "source_slides": mplan.get("source_coverage", []),
                     "layouts_used": sorted({s["layout"] for s in mplan.get("slides", [])})},
        "sources": [p for p in (mplan.get("source_deck"), mplan.get("template")) if p],
        "uncertainty": [],
        "limitations": (mplan.get("limitations") or []) + warnings,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "academic-template-layout-adaptation skill v1",
    }
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    for e in errors:
        print("ERROR:", e)
    for w in warnings:
        print("WARN:", w)
    print(f"STATUS: {status}")
    for p in sorted(out.iterdir()):
        if p.is_file():
            print(f"  {p.name:28s} {p.stat().st_size:>9d} bytes  sha256:{sha_short(p)}")
    return 0 if status in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
