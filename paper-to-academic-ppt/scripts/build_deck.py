#!/usr/bin/env python3
"""build_deck.py — build an editable PPTX from template + deck_plan.json.

Uses python-pptx (template master/layouts/theme/notes master preserved; existing
template sample slides removed; placeholders filled; pictures aspect-fitted;
speaker notes written; footer/page numbers only when the layout lacks them).
Falls back to a minimal standalone OOXML deck if python-pptx cannot be used
(reported in build_report.json + result.json limitations).

Writes: <out>/<basename>.pptx and <work>/build_report.json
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
    plan_path = Path(a.plan) if a.plan else work / "deck_plan.json"
    if not plan_path.exists():
        print(f"ERROR: plan not found: {plan_path}")
        return 2
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    profile = json.loads((work / "template_profile.json").read_text(encoding="utf-8")) \
        if (work / "template_profile.json").exists() else None
    if not profile:
        print("ERROR: template_profile.json missing — run inspect_template.py")
        return 2
    template = Path(profile.get("path") or "")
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
        basename = basename or "presentation"
    out_pptx = out / f"{basename}.pptx"
    report = pptxlib.build_deck(template, plan, out_pptx, input_dir, profile, work_dir=work)
    report["template"] = str(template)
    report["plan_slides"] = len(plan.get("slides", []))
    (work / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    print(f"BUILT: {out_pptx} ({out_pptx.stat().st_size} bytes) via {report.get('builder')}")
    print(f"slides: {report.get('slide_count')} | removed template slides: {report.get('removed_template_slides')}")
    for s in report.get("slides", []):
        print(f"  slide {s['index']}: layout={s['layout']!r} title_pt={s['title_pt']} body_pt={s['body_pt']} "
              f"filled={s['placeholders_filled']} fallback={s['fallback_textbox']} "
              f"pics={len(s['pictures'])} notes={s['notes']} pagenum={s['page_number']}")
    for w in report.get("warnings", []):
        print("WARN:", w)
    for f in report.get("fallbacks", []):
        print("FALLBACK:", f)
    print("NEXT: python3 scripts/render_preview.py --work <work> --out <out>; "
          "then python3 scripts/validate_deck.py --work <work> --out <out>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
