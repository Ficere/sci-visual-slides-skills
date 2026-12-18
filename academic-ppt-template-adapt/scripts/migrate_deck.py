#!/usr/bin/env python3
"""migrate_deck.py — rebuild the source deck inside the target template.

Uses migration_plan.json + extracted pictures (<work>/assets) + the target template:
removes template sample slides, adds one slide per plan entry on the chosen template
layout (master/layout/theme/placeholder inheritance preserved), fills title/subtitle/
body placeholders with the fitted font sizes, inserts pictures aspect-preserved into
the content area, writes speaker notes, and adds footer/page numbers only when the
layout does not inherit them.

Writes <out>/<basename>.pptx (default `adapted.pptx`) and <work>/build_report.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pptxlib  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--basename", default=None)
    ap.add_argument("--plan", default=None)
    a = ap.parse_args()
    input_dir = Path(a.input)
    work = Path(a.work)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    plan_path = Path(a.plan) if a.plan else work / "migration_plan.json"
    if not plan_path.exists():
        print(f"ERROR: migration plan not found: {plan_path} — run plan_migration.py first")
        return 2
    mplan = json.loads(plan_path.read_text(encoding="utf-8"))
    tprof = json.loads((work / "template_profile.json").read_text(encoding="utf-8")) \
        if (work / "template_profile.json").exists() else None
    if not tprof:
        print("ERROR: template_profile.json missing — run inspect_pptx.py")
        return 2
    template = Path(tprof.get("path") or "")
    if not template.exists():
        cands = sorted(input_dir.rglob("*.pptx"))
        if not cands:
            print("ERROR: template pptx not found")
            return 2
        template = cands[0]
    summary = json.loads((work / "case_summary.json").read_text(encoding="utf-8")) \
        if (work / "case_summary.json").exists() else {}
    basename = a.basename
    if not basename:
        cmap = {}
        if (work / "contract_map.json").exists():
            try:
                cmap = json.loads((work / "contract_map.json").read_text(encoding="utf-8"))
            except Exception:
                cmap = {}
        for f in summary.get("output_contract_fields", []):
            tgt = cmap.get(f["field"]) or summary.get("suggested_contract_map", {}).get(f["field"])
            if tgt and tgt.endswith(".pptx"):
                basename = Path(tgt).stem
                break
        basename = basename or "adapted"
    out_pptx = out / f"{basename}.pptx"
    # adapt migration plan -> build_deck plan
    deck_plan = {
        "title_pt": mplan.get("title_pt", 32),
        "body_pt": mplan.get("body_pt", 20),
        "min_pt": mplan.get("min_pt", 14),
        "page_numbers": mplan.get("page_numbers", True),
        "footer_text": mplan.get("footer_text", ""),
        "slides": [],
    }
    for s in mplan.get("slides", []):
        deck_plan["slides"].append({
            "id": s["id"],
            "layout": s["layout"],
            "title": s["title"],
            "subtitle": s.get("subtitle") or "",
            "bullets": [{"text": b} for b in s.get("bullets", [])],
            "visuals": [{"file": p["file"]} for p in s.get("pictures", [])],
            "notes": s.get("notes", ""),
        })
    assets_dir = work / "assets"
    report = pptxlib.build_deck(template, deck_plan, out_pptx, assets_dir, tprof)
    report["template"] = str(template)
    report["plan_slides"] = len(deck_plan["slides"])
    report["source_deck"] = mplan.get("source_deck")
    (work / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    print(f"BUILT: {out_pptx} ({out_pptx.stat().st_size} bytes) via {report.get('builder')}")
    print(f"slides: {report.get('slide_count')} | removed template slides: {report.get('removed_template_slides')}")
    for s in report.get("slides", []):
        print(f"  {s['index']}: layout={s['layout']!r} title_pt={s['title_pt']} body_pt={s['body_pt']} "
              f"filled={s['placeholders_filled']} fallback={s['fallback_textbox']} "
              f"pics={len(s['pictures'])} notes={s['notes']} pagenum={s['page_number']}")
    for w in report.get("warnings", []):
        print("WARN:", w)
    for f in report.get("fallbacks", []):
        print("FALLBACK:", f)
    print("NEXT: python3 scripts/render_preview.py --work <work> --out <out>; "
          "python3 scripts/validate_migration.py --work <work> --out <out> --input <input>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
