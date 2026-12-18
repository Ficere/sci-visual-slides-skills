#!/usr/bin/env python3
"""finalize.py — assemble evidence map, notes, change log and result.json.

Outputs (in <out>):
  evidence_map.json   slide -> claim -> evidence refs -> quotes (resolved) + notes
  deck_notes.md       presenter notes (one section per slide) + narrative
  changes.md          what was built, template/layout mapping, fit decisions, checks
  result.json         case_id + every output_contract field + honest status
Gate: pptx exists, deck_validation PASS, PDF exists, contract fields map to files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_sources import resolve_ref  # noqa: E402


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
    plan = json.loads((work / "deck_plan.json").read_text(encoding="utf-8")) \
        if (work / "deck_plan.json").exists() else {}
    if not plan:
        print("ERROR: work/deck_plan.json missing")
        return 1
    sources = json.loads((work / "sources.json").read_text(encoding="utf-8")) \
        if (work / "sources.json").exists() else {"refs": {}, "files": []}
    tprofile = json.loads((work / "template_profile.json").read_text(encoding="utf-8")) \
        if (work / "template_profile.json").exists() else {}
    summary = json.loads((work / "case_summary.json").read_text(encoding="utf-8")) \
        if (work / "case_summary.json").exists() else {}
    build = json.loads((work / "build_report.json").read_text(encoding="utf-8")) \
        if (work / "build_report.json").exists() else {}
    render = json.loads((work / "render_report.json").read_text(encoding="utf-8")) \
        if (work / "render_report.json").exists() else {}
    plan_val = json.loads((work / "validation_report.json").read_text(encoding="utf-8")) \
        if (work / "validation_report.json").exists() else {}
    deck_val = json.loads((work / "deck_validation.json").read_text(encoding="utf-8")) \
        if (work / "deck_validation.json").exists() else {}

    errors: list[str] = []
    warnings: list[str] = []
    pptx = None
    base = render.get("basename") or build.get("out") and Path(build["out"]).stem
    if base:
        pptx = out / f"{base}.pptx"
    if pptx is None or not pptx.exists():
        cands = sorted(out.glob("*.pptx"))
        pptx = cands[0] if cands else None
    if pptx is None:
        errors.append("no .pptx in output — run build_deck.py")
    pdf = Path(render["pdf"]) if render.get("pdf") else None
    if pdf is None or not pdf.exists():
        cands = sorted(out.glob("*.pdf"))
        pdf = cands[0] if cands else None
    if pdf is None:
        errors.append("no PDF preview — run render_preview.py (or pass --pdf from the runtime office renderer)")
    pngs = sorted(out.glob("slide_*.png")) + sorted(out.glob("slide-*.png"))
    if not pngs:
        warnings.append("no per-slide PNG previews in output")
    if plan_val.get("status") != "PASS":
        errors.append("plan validation is not PASS — run validate_plan.py and fix errors")
    if deck_val.get("status") != "PASS":
        errors.append("deck validation is not PASS — run validate_deck.py and fix errors")
    warnings += [f"plan: {w}" for w in plan_val.get("warnings", [])]
    warnings += [f"deck: {w}" for w in deck_val.get("warnings", [])]
    if render.get("render_mode") == "schematic_preview":
        warnings.append("render is a schematic Pillow preview (not a real Office render); "
                        "use the runtime office-renderer on the .pptx for the final PDF/PNG")
    if build.get("builder", "").startswith("minimal"):
        warnings.append("deck built by the minimal standalone fallback (python-pptx unavailable): "
                        "template inheritance and speaker notes are NOT preserved")

    # ---- evidence_map.json -------------------------------------------------
    emap = {"case_id": plan.get("case_id"), "deck": pptx.name if pptx else None,
            "audience": plan.get("audience"), "duration_min": plan.get("duration_min"),
            "narrative": plan.get("narrative", {}), "slides": [], "coverage": {},
            "files": [{"path": f.get("path"), "sha256": f.get("sha256"), "kind": f.get("kind"),
                       "route": f.get("route")} for f in sources.get("files", [])]}
    roles = []
    for i, sp in enumerate(plan.get("slides", []), start=1):
        ev_out = []
        for e in sp.get("evidence") or []:
            if isinstance(e, str):
                e = {"ref": e}
            text = resolve_ref(sources, e.get("ref", ""))
            ev_out.append({"what": e.get("what"), "label": e.get("label"), "ref": e.get("ref"),
                           "quote": e.get("quote"), "resolved": text is not None,
                           "resolved_preview": (text or "")[:200]})
        bullets_out = []
        for b in sp.get("bullets") or []:
            if isinstance(b, str):
                b = {"text": b}
            text = resolve_ref(sources, b["source"]) if b.get("source") else None
            bullets_out.append({"text": b.get("text"), "source": b.get("source"),
                                "quote": b.get("quote"), "resolved": text is not None})
        roles.append(sp.get("role"))
        emap["slides"].append({
            "slide": i, "id": sp.get("id"), "role": sp.get("role"), "layout": sp.get("layout"),
            "claim": sp.get("title"), "bullets": bullets_out, "evidence": ev_out,
            "visuals": sp.get("visuals") or [], "numbers": sp.get("numbers") or [],
            "notes_chars": len((sp.get("notes") or "")), "notes": sp.get("notes")})
    emap["coverage"] = {"roles": roles, "n_slides": len(roles),
                        "has_title": any(r in ("title", "cover") for r in roles),
                        "has_problem": any(r in ("problem", "question", "background") for r in roles),
                        "has_method": any(r in ("method", "methods", "approach") for r in roles),
                        "has_results": any(r in ("results", "result", "findings") for r in roles),
                        "has_limitations": any(r in ("limitations", "limitation", "caveats") for r in roles),
                        "has_conclusion": any(r in ("conclusion", "takeaway", "summary") for r in roles)}
    (out / "evidence_map.json").write_text(json.dumps(emap, ensure_ascii=False, indent=2),
                                           encoding="utf-8")

    # ---- deck_notes.md -----------------------------------------------------
    nl = [f"# Speaker notes — {plan.get('title', '')}", "",
          f"- case_id: `{plan.get('case_id')}` · audience: {plan.get('audience', '')} · "
          f"duration: {plan.get('duration_min', '?')} min · slides: {len(plan.get('slides', []))}", ""]
    narr = plan.get("narrative") or {}
    if narr:
        nl += ["## Narrative backbone", ""]
        for k in ("problem", "gap", "method", "results", "limitations", "takeaway"):
            if narr.get(k):
                nl.append(f"- **{k}**: {narr[k]}")
        nl.append("")
    for i, sp in enumerate(plan.get("slides", []), start=1):
        nl += [f"## Slide {i} — {sp.get('title', '')}", "",
               f"*role: {sp.get('role')} · layout: {sp.get('layout')}*", "",
               (sp.get("notes") or "").strip(), ""]
    (out / "deck_notes.md").write_text("\n".join(nl) + "\n", encoding="utf-8")

    # ---- changes.md --------------------------------------------------------
    cl = [f"# Change log — {plan.get('title', '')}", "",
          f"- case_id: `{plan.get('case_id')}`",
          f"- template: `{tprofile.get('path', '')}` "
          f"({tprofile.get('size', {}).get('width_in', '?')} x {tprofile.get('size', {}).get('height_in', '?')} in)",
          f"- builder: {build.get('builder')} · template sample slides removed: {build.get('removed_template_slides')}",
          f"- audience: {plan.get('audience')} · duration: {plan.get('duration_min')} min",
          "",
          "## Slide map (claim → layout → evidence)", ""]
    for i, sp in enumerate(plan.get("slides", []), start=1):
        refs = ", ".join((e.get("ref") if isinstance(e, dict) else str(e)) for e in (sp.get("evidence") or []))
        cl.append(f"{i}. **[{sp.get('role')}] {sp.get('title', '')}** — layout `{sp.get('layout')}` — "
                  f"evidence: {refs or '(none)'}")
    cl += ["", "## Template adaptation decisions", ""]
    for s in build.get("slides", []):
        cl.append(f"- slide {s['index']} (`{s['layout']}`): title {s['title_pt']}pt, body {s['body_pt']}pt, "
                  f"placeholders filled: {', '.join(s.get('placeholders_filled', [])) or 'none'}"
                  + (", fallback textbox used" if s.get("fallback_textbox") else "")
                  + (f", pictures: {len(s.get('pictures', []))}" if s.get("pictures") else ""))
    for f in build.get("fallbacks", []):
        cl.append(f"- fallback: {f}")
    cl += ["", "## Checks", ""]
    cl.append(f"- plan validation: {plan_val.get('status')} ({len(plan_val.get('errors', []))} errors, "
              f"{len(plan_val.get('warnings', []))} warnings)")
    cl.append(f"- deck validation: {deck_val.get('status')} ({len(deck_val.get('errors', []))} errors, "
              f"{len(deck_val.get('warnings', []))} warnings)")
    cl.append(f"- render: {render.get('renderer')} ({render.get('render_mode')}), PDF pages "
              f"{render.get('pdf_pages')}, PNGs {len(render.get('pngs') or [])}")
    if warnings:
        cl += ["", "## Warnings / limitations", ""] + [f"- {w}" for w in warnings]
    for lim in plan.get("limitations") or []:
        cl.append(f"- {lim}")
    cl += ["", "## Change record", "",
           "- v1: deck built from the template and the source-bound deck plan; notes generated separately from slide text."]
    (out / "changes.md").write_text("\n".join(cl) + "\n", encoding="utf-8")

    # ---- result.json -------------------------------------------------------
    cmap = {}
    if (work / "contract_map.json").exists():
        try:
            cmap = json.loads((work / "contract_map.json").read_text(encoding="utf-8"))
        except Exception:
            cmap = {}
    suggested = summary.get("suggested_contract_map", {})
    produced = {"deck": pptx.name if pptx else None, "pdf": pdf.name if pdf else None,
                "preview_png": pngs[0].name if pngs else None,
                "evidence_map": "evidence_map.json", "notes": "deck_notes.md",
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
        if target in ("evidence_map.json", "deck_notes.md", "changes.md", "result.json"):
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
        "case_id": plan.get("case_id"),
        "status": status,
        "summary": (f"Academic presentation '{plan.get('title', '')}' built from the paper and the "
                    f"template: {len(plan.get('slides', []))} editable slides, {len(emap['slides'])} "
                    f"evidence-mapped claims, speaker notes, PDF/PNG previews."),
        "title": plan.get("title"),
        "audience": plan.get("audience"),
        "duration_min": plan.get("duration_min"),
        "artifacts": produced,
        "output_contract": contract_values,
        "checks": {
            "plan_validation": {"status": plan_val.get("status"),
                                "errors": plan_val.get("errors", []),
                                "warnings": plan_val.get("warnings", [])},
            "deck_validation": {"status": deck_val.get("status"),
                                "errors": deck_val.get("errors", []),
                                "warnings": deck_val.get("warnings", []),
                                "checks": deck_val.get("checks", {})},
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
        "coverage": emap["coverage"],
        "sources": [f.get("path") for f in sources.get("files", [])],
        "uncertainty": plan.get("uncertainty") or [],
        "limitations": (plan.get("limitations") or []) + warnings,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "paper-to-academic-presentation skill v1",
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
