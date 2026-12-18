#!/usr/bin/env python3
"""inspect_template.py — profile the target template (and any starting deck).

Writes:
  <work>/template_profile.json  slide size, masters, layouts + placeholders (EMU + inches),
                                theme fonts/colors, font-size ladder, existing slides
  <work>/template_summary.txt   human-readable layout/placeholder list
  <work>/source_deck_profile.json  (only if a starting deck exists)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pptxlib  # noqa: E402


def guess_roles(case: dict, input_dir: Path) -> tuple[Path | None, Path | None]:
    """Find (template, starting_deck) paths from case.json hints or file names."""
    flat = json.dumps(case, ensure_ascii=False).lower()
    pptxs = sorted(input_dir.rglob("*.pptx"))
    template = None
    source = None
    # explicit paths in case
    for key in ("template", "template_file", "template_path", "master", "target_template",
                "target_deck", "presentation_template"):
        v = case.get(key)
        if isinstance(v, str):
            p = input_dir / v
            if p.exists():
                template = p
    for key in ("starting_deck", "source_deck", "input_deck", "deck", "draft_deck", "original_deck"):
        v = case.get(key)
        if isinstance(v, str):
            p = input_dir / v
            if p.exists():
                source = p
    for p in pptxs:
        name = p.name.lower()
        if template is None and any(k in name for k in ("template", "master", "target")):
            template = p
        if source is None and any(k in name for k in ("deck", "draft", "source", "original", "starting", "slide")):
            if p != template:
                source = p
    if template is None and pptxs:
        if "starting" in flat or "existing deck" in flat or "source deck" in flat:
            if source is None and len(pptxs) >= 2:
                template = [p for p in pptxs if p != source][0]
            elif len(pptxs) == 1:
                source = pptxs[0]
        else:
            template = pptxs[0]
    if template is None and len(pptxs) == 1:
        template = pptxs[0]
    return template, source


def summarize(profile: dict) -> str:
    lines = []
    s = profile["size"]
    lines.append(f"Slide size: {s['width_in']} x {s['height_in']} in ({s['cx']} x {s['cy']} EMU)")
    lines.append(f"Slides in file: {profile['slide_count']}")
    for mi, m in enumerate(profile["masters"]):
        th = m.get("theme", {})
        lines.append(f"\nMaster {mi + 1}: {m['part']}")
        lines.append(f"  Theme fonts: major={th.get('fonts', {}).get('major')!r} "
                     f"minor={th.get('fonts', {}).get('minor')!r}")
        lines.append(f"  Theme colors: {json.dumps(th.get('colors', {}), ensure_ascii=False)}")
        lines.append(f"  Font-size ladder: {json.dumps(m.get('font_sizes', {}), ensure_ascii=False)}")
        for l in m["layouts"]:
            lines.append(f"  Layout: {l['name']!r} (type={l['type']!r}, part={l['part']})")
            for ph in l["placeholders"]:
                if ph.get("w"):
                    lines.append(f"    - ph {ph['type']}[{ph['idx']}] {ph['name']!r}: "
                                 f"x={ph['x'] / pptxlib.EMU_IN:.2f}in y={ph['y'] / pptxlib.EMU_IN:.2f}in "
                                 f"w={ph['w'] / pptxlib.EMU_IN:.2f}in h={ph['h'] / pptxlib.EMU_IN:.2f}in")
                else:
                    lines.append(f"    - ph {ph['type']}[{ph['idx']}] {ph['name']!r}: (inherits geometry)")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", required=True)
    ap.add_argument("--template", default=None)
    ap.add_argument("--source-deck", default=None)
    a = ap.parse_args()
    input_dir = Path(a.input)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    case = {}
    for cand in (work / "case_summary.json",):
        if cand.exists():
            try:
                case = json.loads(cand.read_text(encoding="utf-8")).get("case", {})
            except Exception:
                case = {}
    template, source = guess_roles(case, input_dir)
    if a.template:
        template = Path(a.template)
    if a.source_deck:
        source = Path(a.source_deck)
    if template is None:
        print("ERROR: no template .pptx found in input (looked for *template*/*master* or case.json hints)")
        return 2
    prof = pptxlib.inspect_pptx(template)
    prof["path"] = str(template)
    (work / "template_profile.json").write_text(json.dumps(prof, ensure_ascii=False, indent=2),
                                                encoding="utf-8")
    summary = summarize(prof)
    (work / "template_summary.txt").write_text(summary, encoding="utf-8")
    print(summary)
    print("TEMPLATE:", template, "-> work/template_profile.json")
    if source is not None and source.exists():
        sprof = pptxlib.inspect_pptx(source)
        sprof["path"] = str(source)
        (work / "source_deck_profile.json").write_text(json.dumps(sprof, ensure_ascii=False, indent=2),
                                                       encoding="utf-8")
        print(f"STARTING DECK: {source} ({sprof['slide_count']} slides) -> work/source_deck_profile.json")
    print("NEXT: python3 scripts/validate_plan.py --work <work> (after writing work/deck_plan.json)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
