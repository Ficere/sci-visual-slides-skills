#!/usr/bin/env python3
"""finalize.py — assemble traceable deliverables and run the delivery gate.

Outputs (in <out>):
  source_map.json   element -> source ref -> quote/value (with chart data provenance)
  edit_log.md       what was produced, from which sources, checks, limitations
  result.json       case_id + every output_contract field + honest status/checks
Also verifies: SVG is layered live-text, PNG/PDF are real files, no layout
overflow (warnings), contract fields map to existing files.
Exit 0 = delivered (status ok/partial), 1 = gate failed.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_sources import resolve_ref  # noqa: E402


def sha256_short(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def png_size(p: Path) -> tuple[int, int] | None:
    try:
        with p.open("rb") as f:
            head = f.read(24)
        if head[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        w, h = struct.unpack(">II", head[16:24])
        return int(w), int(h)
    except Exception:
        return None


def pdf_pages(p: Path) -> int | None:
    try:
        data = p.read_bytes()
        if not data.startswith(b"%PDF"):
            return None
        return len(re.findall(rb"/Type\s*/Page\b", data)) or None
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    a = ap.parse_args()
    work = Path(a.work)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    summary = json.loads((work / "case_summary.json").read_text(encoding="utf-8")) \
        if (work / "case_summary.json").exists() else {}
    model_path = work / "graphical_abstract.json"
    if not model_path.exists():
        print("ERROR: work/graphical_abstract.json missing")
        return 1
    model = json.loads(model_path.read_text(encoding="utf-8"))
    sources = json.loads((work / "sources.json").read_text(encoding="utf-8")) \
        if (work / "sources.json").exists() else {"files": [], "refs": []}
    chart_values = json.loads((work / "chart_values.json").read_text(encoding="utf-8")) \
        if (work / "chart_values.json").exists() else {}
    layout = json.loads((work / "layout_report.json").read_text(encoding="utf-8")) \
        if (work / "layout_report.json").exists() else {}
    render = json.loads((work / "render_report.json").read_text(encoding="utf-8")) \
        if (work / "render_report.json").exists() else {}
    validation = json.loads((work / "validation_report.json").read_text(encoding="utf-8")) \
        if (work / "validation_report.json").exists() else {}

    warnings: list[str] = []
    errors: list[str] = []

    # locate produced artifacts
    exp = render.get("export") or {}
    svg = Path(exp["svg"]) if exp.get("svg") else None
    png = Path(exp["png"]) if exp.get("png") else None
    pdf = Path(exp["pdf"]) if exp.get("pdf") else None
    if svg is None or not svg.exists():
        cands = sorted(out.glob("*.svg"))
        svg = cands[0] if cands else None
    if png is None or not png.exists():
        cands = sorted(out.glob("*.png"))
        png = cands[0] if cands else None
    if pdf is None or not pdf.exists():
        cands = sorted(out.glob("*.pdf"))
        pdf = cands[0] if cands else None
    if svg is None:
        errors.append("no editable SVG produced — run render_ga.py")
    if png is None:
        warnings.append("no PNG export found (run render_ga.py / harness renderer)")
    if pdf is None:
        warnings.append("no PDF export found (run render_ga.py / harness renderer)")

    checks: dict = {}
    if svg is not None:
        svg_text = svg.read_text(encoding="utf-8", errors="replace")
        n_text = svg_text.count("<text ")
        n_layers = svg_text.count('data-layer="')
        n_refs = svg_text.count("data-ref=")
        checks["svg"] = {"file": svg.name, "bytes": svg.stat().st_size,
                         "text_elements": n_text, "layers": n_layers, "data_refs": n_refs,
                         "live_text": n_text > 0, "layered": n_layers >= 3}
        if n_text == 0:
            errors.append("SVG has no live <text> elements (text was converted to paths?)")
        if n_layers < 3:
            errors.append("SVG has fewer than 3 named layers — not a layered editable source")
        if n_refs == 0:
            warnings.append("SVG has no data-ref attributes — element provenance not embedded")
        if "<image" in svg_text and n_text == 0:
            warnings.append("SVG embeds raster images only")
    if png is not None:
        size = png_size(png)
        checks["png"] = {"file": png.name, "bytes": png.stat().st_size,
                         "pixels": list(size) if size else None,
                         "route": exp.get("png_route")}
        if size is None:
            errors.append("PNG file is not a valid PNG")
    if pdf is not None:
        checks["pdf"] = {"file": pdf.name, "bytes": pdf.stat().st_size,
                         "pages": pdf_pages(pdf), "route": exp.get("pdf_route")}
        if pdf_pages(pdf) is None:
            errors.append("PDF file is not a valid PDF")
    if layout.get("overflow"):
        warnings.append(f"{len(layout['overflow'])} panel(s) overflow: {layout['overflow']}")
    if validation.get("status") != "PASS":
        errors.append("validation_report is not PASS — run validate_model.py and fix errors")
    if validation.get("warnings"):
        warnings.extend(validation["warnings"])

    # ---- source_map.json --------------------------------------------------
    def entry(kind: str, eid: str, el: dict, label: str = "", value=None):
        ref = el.get("source")
        text = resolve_ref(sources, ref) if ref else None
        item = {"id": eid, "type": kind, "label": label or el.get("label") or el.get("text", "")[:120],
                "source": ref, "quote": el.get("quote"), "resolved": text is not None,
                "value": value if value is not None else el.get("value")}
        if text is not None:
            item["resolved_preview"] = text[:240]
        return item

    source_map: dict = {"case_id": model.get("case_id"), "model_version": model.get("version", 1),
                        "elements": [], "charts": [], "files": []}
    narr = model.get("narrative") or {}
    if narr.get("question"):
        source_map["elements"].append(entry("question", "narrative.question", narr["question"]))
    for i, s in enumerate(narr.get("methods") or []):
        if isinstance(s, dict):
            source_map["elements"].append(entry("method", f"method.{i + 1}", s, s.get("label", "")))
    for i, r in enumerate(narr.get("results") or []):
        if isinstance(r, dict):
            source_map["elements"].append(entry("result", f"result.{i + 1}", r, r.get("label", ""),
                                                value=f"{r.get('value', '')} {r.get('unit', '')}".strip()))
    if narr.get("conclusion"):
        source_map["elements"].append(entry("conclusion", "narrative.conclusion", narr["conclusion"]))
    for e in model.get("entities") or []:
        source_map["elements"].append(entry("entity", e.get("id", ""), e))
    for r in model.get("relations") or []:
        source_map["elements"].append(entry("relation", r.get("id", ""), r,
                                            f"{r.get('from')} --{r.get('label', r.get('effect', ''))}--> {r.get('to')}"))
    for p in model.get("panels") or []:
        if p.get("source"):
            source_map["elements"].append(entry("panel", p.get("id", ""), p, p.get("title", "")))
    for i, u in enumerate(model.get("uncertainty") or []):
        if isinstance(u, dict):
            source_map["elements"].append(entry("uncertainty", f"uncertainty.{i + 1}", u, u.get("text", "")))
    for cid, cv in chart_values.items():
        source_map["charts"].append({
            "chart_id": cid, "data_file": cv.get("data_file"), "x": cv.get("x"), "y": cv.get("y"),
            "series": cv.get("series"), "aggregate": cv.get("aggregate"), "error": cv.get("error"),
            "unit": cv.get("unit"), "labels": cv.get("labels"), "values": cv.get("values"),
            "errors": cv.get("errors"), "n_rows_used": cv.get("n_rows_used"),
            "n_per_group": cv.get("n_per_group"), "source_ref": cv.get("source_ref"),
            "note": "values recomputed from the source data file by chart_data.py"})
    for f in sources.get("files", []):
        source_map["files"].append({"path": f.get("path"), "kind": f.get("kind"),
                                    "route": f.get("route"), "sha256": f.get("sha256"),
                                    "blocks": len(f.get("blocks", [])),
                                    "has_table": bool(f.get("table"))})
    (out / "source_map.json").write_text(json.dumps(source_map, ensure_ascii=False, indent=2),
                                         encoding="utf-8")

    # ---- edit_log.md ------------------------------------------------------
    files_used = sorted({e["source"].split("#")[0] for e in source_map["elements"] if e.get("source")}
                        | {c["data_file"] for c in source_map["charts"] if c.get("data_file")})
    log_lines = [
        f"# Edit log — {model.get('title', 'graphical abstract')}",
        "",
        f"- case_id: `{model.get('case_id')}`",
        f"- model version: {model.get('version', 1)}",
        f"- canvas: {layout.get('canvas', {})}",
        f"- generated_by: `render_ga.py` (deterministic layout) + `finalize.py`",
        "",
        "## What was produced",
        "",
        f"- Editable source: `{svg.name if svg else '(missing)'}` — live `<text>`, named layers, "
        f"`data-ref` attributes for element-level provenance.",
        f"- Raster export: `{png.name if png else '(missing)'}`"
        + (f" via {exp.get('png_route')}" if exp.get('png_route') else ""),
        f"- Print/export PDF: `{pdf.name if pdf else '(missing)'}`"
        + (f" via {exp.get('pdf_route')}" if exp.get('pdf_route') else ""),
        f"- Provenance: `source_map.json` ({len(source_map['elements'])} elements, "
        f"{len(source_map['charts'])} charts).",
        "",
        "## Sources used",
        "",
    ]
    for f in files_used:
        log_lines.append(f"- `{f}`")
    log_lines += ["", "## Content decisions", ""]
    for p in model.get("panels") or []:
        log_lines.append(f"- Panel `{p.get('id')}` ({p.get('role')}): {p.get('title', '')}")
    if model.get("entities"):
        log_lines.append("- Entities: " + ", ".join(f"{e.get('label')} [{e.get('id')}]"
                                                    for e in model["entities"]))
    if model.get("relations"):
        log_lines.append("- Relations: " + "; ".join(
            f"{r.get('from')} -> {r.get('to')} ({r.get('label', r.get('effect', ''))})"
            for r in model["relations"]))
    log_lines += ["", "## Checks", ""]
    for k, v in checks.items():
        log_lines.append(f"- {k}: " + json.dumps(v, ensure_ascii=False))
    log_lines.append(f"- validation: {validation.get('status', 'not run')} "
                     f"({len(validation.get('errors', []))} errors, {len(validation.get('warnings', []))} warnings)")
    if warnings:
        log_lines += ["", "## Warnings / limitations", ""] + [f"- {w}" for w in warnings]
    for lim in model.get("limitations") or []:
        log_lines.append(f"- {lim}")
    log_lines += ["", "## Change record", "", "- v1: initial generation from the cited source blocks and data files."]
    extra = work / "edit_log_extra.md"
    if extra.exists():
        log_lines += ["", extra.read_text(encoding="utf-8").strip()]
    (out / "edit_log.md").write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    # ---- result.json ------------------------------------------------------
    cmap = {}
    if (work / "contract_map.json").exists():
        try:
            cmap = json.loads((work / "contract_map.json").read_text(encoding="utf-8"))
        except Exception:
            cmap = {}
    suggested = summary.get("suggested_contract_map", {})
    produced = {"svg": svg.name if svg else None, "png": png.name if png else None,
                "pdf": pdf.name if pdf else None, "source_map": "source_map.json",
                "edit_log": "edit_log.md", "result": "result.json"}
    contract_values: dict = {}
    for f in summary.get("output_contract_fields", []):
        field = f["field"]
        target = cmap.get(field) or suggested.get(field)
        if target is None:
            # a contract field that names a produced file directly
            for name in produced.values():
                if name and (field == name or field.lower() == name.lower()):
                    target = name
        if target is None:
            errors.append(f"output_contract field '{field}' has no mapping; write work/contract_map.json "
                          f"mapping it to one of {list(produced.values())}")
            contract_values[field] = None
            continue
        if target in ("source_map.json", "edit_log.md", "result.json"):
            contract_values[field] = target
        elif (out / target).exists():
            contract_values[field] = target
        else:
            errors.append(f"output_contract field '{field}' maps to missing file '{target}'")
            contract_values[field] = target

    status = "ok" if not errors and not warnings else ("partial" if not errors else "failed")
    if errors:
        status = "failed"
    result = {
        "case_id": model.get("case_id"),
        "status": status,
        "summary": (f"Editable single-page graphical abstract '{model.get('title', '')}' with "
                    f"{len(model.get('panels') or [])} panels, {len(model.get('entities') or [])} entities, "
                    f"{len(model.get('relations') or [])} relations, {len(model.get('charts') or [])} data charts; "
                    f"SVG source + PNG/PDF exports + element-level source map."),
        "title": model.get("title"),
        "artifacts": produced,
        "output_contract": contract_values,
        "checks": checks,
        "validation": {"status": validation.get("status"), "errors": validation.get("errors", []),
                       "warnings": validation.get("warnings", [])},
        "layout": {"canvas": layout.get("canvas"), "panels": layout.get("panels"),
                   "overflow": layout.get("overflow", [])},
        "sources": [{"file": f, "role": "input material"} for f in files_used],
        "uncertainty": model.get("uncertainty") or [],
        "limitations": (model.get("limitations") or []) + warnings,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generator": "editable-graphical-abstract skill v1",
    }
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    for e in errors:
        print("ERROR:", e)
    for w in warnings:
        print("WARN:", w)
    print(f"STATUS: {status}")
    for p in sorted(out.iterdir()):
        if p.is_file():
            print(f"  {p.name:28s} {p.stat().st_size:>9d} bytes  sha256:{sha256_short(p)}")
    return 0 if status in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
