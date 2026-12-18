#!/usr/bin/env python3
"""inspect_pptx.py — profile the target template AND the existing source deck.

Writes:
  <work>/template_profile.json     masters/layouts/placeholders/theme/font ladder/slides
  <work>/template_summary.txt      human-readable layout list
  <work>/source_deck_profile.json  the deck to migrate: per-slide shapes/text/pictures/notes
  <work>/source_deck_summary.txt   human-readable source inventory
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pptxlib  # noqa: E402


def guess_paths(case: dict, input_dir: Path) -> tuple[Path | None, Path | None]:
    template = None
    source = None
    for key in ("template", "template_file", "template_path", "target_template", "master",
                "target_deck"):
        v = case.get(key)
        if isinstance(v, str) and (input_dir / v).exists():
            template = input_dir / v
    for key in ("source_deck", "starting_deck", "input_deck", "deck", "draft_deck",
                "original_deck", "source"):
        v = case.get(key)
        if isinstance(v, str) and (input_dir / v).exists():
            source = input_dir / v
    pptxs = sorted(input_dir.rglob("*.pptx"))
    for p in pptxs:
        name = p.name.lower()
        if template is None and any(k in name for k in ("template", "target", "master", "new")):
            template = p
        if source is None and any(k in name for k in ("source", "deck", "draft", "original", "old", "input")):
            if p != template:
                source = p
    if template is None and source is None and pptxs:
        if len(pptxs) >= 2:
            template, source = pptxs[0], pptxs[1]
        else:
            source = pptxs[0]
    if template is None and len(pptxs) >= 2:
        template = [p for p in pptxs if p != source][0]
    return template, source


def summarize_template(profile: dict) -> str:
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
            lines.append(f"  Layout: {l['name']!r} (type={l['type']!r})")
            for ph in l["placeholders"]:
                if ph.get("w"):
                    lines.append(f"    - ph {ph['type']}[{ph['idx']}] {ph['name']!r}: "
                                 f"x={ph['x'] / pptxlib.EMU_IN:.2f}in y={ph['y'] / pptxlib.EMU_IN:.2f}in "
                                 f"w={ph['w'] / pptxlib.EMU_IN:.2f}in h={ph['h'] / pptxlib.EMU_IN:.2f}in")
                else:
                    lines.append(f"    - ph {ph['type']}[{ph['idx']}] {ph['name']!r}: (inherits geometry)")
    return "\n".join(lines) + "\n"


def summarize_source(profile: dict) -> str:
    lines = [f"Source deck: {profile.get('path')}  |  {profile['slide_count']} slides  |  "
             f"{profile['size']['width_in']} x {profile['size']['height_in']} in",
             f"Theme fonts: {json.dumps(profile['masters'][0].get('theme', {}).get('fonts', {}), ensure_ascii=False) if profile.get('masters') else '{}'}", ""]
    for i, s in enumerate(profile["slides"], start=1):
        lines.append(f"Slide {i} — layout={s.get('layout_name')!r} notes={len(s.get('notes') or '')} chars")
        for sh in s["shapes"]:
            if sh["kind"] == "pic":
                lines.append(f"  [pic] {sh.get('name')!r} media={sh.get('media')} "
                             f"box={(sh.get('w') or 0) / pptxlib.EMU_IN:.2f}x{(sh.get('h') or 0) / pptxlib.EMU_IN:.2f}in")
            elif sh["kind"] == "table":
                lines.append(f"  [table] {sh.get('name')!r} text={sh.get('text', '')[:100]!r}")
            else:
                t = (sh.get("text") or "").strip()
                if t:
                    lines.append(f"  [{sh.get('ph_type') or 'text'}] {sh.get('name')!r} "
                                 f"sizes={sh.get('font_sizes')} text={t[:160]!r}")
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
    if (work / "case_summary.json").exists():
        try:
            case = json.loads((work / "case_summary.json").read_text(encoding="utf-8")).get("case", {})
        except Exception:
            case = {}
    template, source = guess_paths(case, input_dir)
    if a.template:
        template = Path(a.template)
    if a.source_deck:
        source = Path(a.source_deck)
    if template is None:
        print("ERROR: target template .pptx not found in input")
        return 2
    if source is None:
        print("WARN: no existing source deck found; migration will be a template build from text only")
    tprof = pptxlib.inspect_pptx(template)
    tprof["path"] = str(template)
    (work / "template_profile.json").write_text(json.dumps(tprof, ensure_ascii=False, indent=2),
                                                encoding="utf-8")
    tsum = summarize_template(tprof)
    (work / "template_summary.txt").write_text(tsum, encoding="utf-8")
    print(tsum)
    print("TEMPLATE:", template)
    if source is not None and source.exists():
        sprof = pptxlib.inspect_pptx(source)
        sprof["path"] = str(source)
        (work / "source_deck_profile.json").write_text(json.dumps(sprof, ensure_ascii=False, indent=2),
                                                       encoding="utf-8")
        ssum = summarize_source(sprof)
        (work / "source_deck_summary.txt").write_text(ssum, encoding="utf-8")
        print(ssum)
        print("SOURCE DECK:", source)
    print("NEXT: python3 scripts/plan_migration.py --work <work> --input <input>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
