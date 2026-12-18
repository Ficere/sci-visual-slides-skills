#!/usr/bin/env python3
"""validate_model.py — hard gate on work/graphical_abstract.json before rendering.

Checks (errors fail the run, warnings are recorded):
  E1  required narrative/panels and case_id present
  E2  every scientific element has a `source` ref that resolves in sources.json
  E3  every provided `quote` is verbatim in the cited block (whitespace-normalised)
  E4  every numeric result value appears in its cited source text (or in the
      computed chart values) — no number without provenance
  E5  chart ids have computed values in chart_values.json; declared values match
  E6  data_file / x / y columns exist and were used (chart_data.py)
  E7  canvas matches explicit constraints in case.json (width/height/orientation)
  W*  numbers in narrative text not found in the cited source (warning)
  W*  missing unit / legend / sources list

Exit 0 = PASS, 1 = FAIL. Report: <work>/validation_report.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from extract_sources import resolve_ref


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def num_candidates(raw) -> list[str]:
    s = str(raw).strip().replace("−", "-").replace("–", "-")
    cands = {s}
    plain = s.replace(",", "").replace("%", "").strip()
    cands.add(plain)
    cands.add(plain.rstrip("0").rstrip(".") if "." in plain else plain)
    try:
        f = float(plain)
        cands.add(f"{f:g}")
    except Exception:
        pass
    return [c for c in cands if c]


def number_in_text(raw, text: str) -> bool:
    t = (text or "").replace(",", "").replace("−", "-").replace("–", "-")
    return any(c in t for c in num_candidates(raw))


def find_numbers(text: str) -> list[str]:
    return re.findall(r"[-+]?\d[\d,]*(?:\.\d+)?%?", text or "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--input", default="/input")
    ap.add_argument("--model", default=None)
    a = ap.parse_args()
    work = Path(a.work)
    model_path = Path(a.model) if a.model else work / "graphical_abstract.json"
    errors: list[str] = []
    warnings: list[str] = []
    if not model_path.exists():
        print(f"ERROR: model not found: {model_path}")
        return 1
    model = json.loads(model_path.read_text(encoding="utf-8"))
    sources_path = work / "sources.json"
    sources = json.loads(sources_path.read_text(encoding="utf-8")) if sources_path.exists() else None
    summary_path = work / "case_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    cv_path = work / "chart_values.json"
    chart_values = json.loads(cv_path.read_text(encoding="utf-8")) if cv_path.exists() else {}

    if not sources:
        warnings.append("sources.json missing — run extract_sources.py to enable source/quote checks")

    def check_source(label: str, el: dict, required: bool = True):
        ref = el.get("source")
        quote = el.get("quote")
        if not ref:
            if required:
                errors.append(f"E2 {label}: missing `source` ref (see work/sources.txt for [bNNNN] anchors)")
            return None
        if sources is None:
            return None
        text = resolve_ref(sources, ref)
        if text is None:
            errors.append(f"E2 {label}: source ref does not resolve: {ref!r}")
            return None
        if quote:
            if norm(quote) not in norm(text):
                errors.append(f"E3 {label}: quote is not verbatim in {ref}: {quote[:80]!r}")
        return text

    # E1 required structure
    if not model.get("case_id"):
        errors.append("E1 missing case_id")
    if not model.get("title"):
        errors.append("E1 missing title")
    narr = model.get("narrative") or {}
    panels = model.get("panels") or []
    roles = [p.get("role") for p in panels]
    if not panels and not narr:
        errors.append("E1 need `panels` or `narrative`")
    if not panels:
        for k in ("question", "methods", "results", "conclusion"):
            if not narr.get(k):
                errors.append(f"E1 narrative.{k} missing (or provide panels)")
    else:
        for r in ("question", "method", "results", "conclusion"):
            if r not in roles:
                warnings.append(f"E1 no panel with role={r}; the four-part narrative may be incomplete")

    # panels
    for p in panels:
        check_source(f"panel[{p.get('id')}]", p, required=False)

    # question / conclusion
    q = narr.get("question") or {}
    if q:
        qt = check_source("narrative.question", q)
        if qt:
            for n in find_numbers(q.get("text", "")):
                if not number_in_text(n, qt):
                    warnings.append(f"W numeric token {n!r} in question not found in {q.get('source')}")
    c = narr.get("conclusion") or {}
    if c:
        ct = check_source("narrative.conclusion", c)
        if ct:
            for n in find_numbers(c.get("text", "")):
                if not number_in_text(n, ct):
                    warnings.append(f"W numeric token {n!r} in conclusion not found in {c.get('source')}")

    # methods
    for i, s in enumerate(narr.get("methods") or []):
        if isinstance(s, str):
            errors.append(f"E2 narrative.methods[{i}] is a bare string; add source (object form)")
            continue
        check_source(f"narrative.methods[{i}]", s)

    # results
    result_values: list[float] = []
    for i, r in enumerate(narr.get("results") or []):
        if isinstance(r, str):
            errors.append(f"E2 narrative.results[{i}] is a bare string; add source (object form)")
            continue
        text = check_source(f"narrative.results[{i}]", r)
        val = r.get("value")
        if val is None or str(val).strip() == "":
            errors.append(f"E4 narrative.results[{i}] has no value")
        elif text is not None:
            try:
                result_values.append(float(str(val).replace(",", "").replace("%", "")))
            except Exception:
                pass
            if not number_in_text(val, text):
                errors.append(f"E4 result value {val!r} not found in its cited source {r.get('source')!r} "
                              f"— cite the block that states the number or remove it")

    # entities & relations
    ents = model.get("entities") or []
    eids = set()
    for e in ents:
        if not e.get("id"):
            errors.append("E2 entity without id")
        eids.add(e.get("id"))
        if not e.get("label"):
            errors.append(f"E2 entity {e.get('id')} has no label")
        check_source(f"entity[{e.get('id')}]", e)
    for r in model.get("relations") or []:
        rid = r.get("id")
        if r.get("from") not in eids:
            errors.append(f"E2 relation[{rid}] from entity {r.get('from')!r} not in entities")
        if r.get("to") not in eids:
            errors.append(f"E2 relation[{rid}] to entity {r.get('to')!r} not in entities")
        check_source(f"relation[{rid}]", r)

    # charts
    charts = model.get("charts") or []
    model_chart_ids = {ch.get("id") for ch in charts}
    for cid in chart_values:
        if cid not in model_chart_ids:
            warnings.append(f"W chart_values has {cid} but model does not declare it")
    for ch in charts:
        cid = ch.get("id")
        if not cid:
            errors.append("E5 chart without id")
            continue
        if not ch.get("data_file"):
            errors.append(f"E5 chart[{cid}] has no data_file")
        if not ch.get("unit"):
            warnings.append(f"W chart[{cid}] has no unit")
        if ch.get("source") is not None:
            check_source(f"chart[{cid}]", ch, required=False)
        cv = chart_values.get(cid)
        if not cv:
            errors.append(f"E5 chart[{cid}] has no computed values — run chart_data.py")
            continue
        if cv.get("declared_values_match") is False:
            errors.append(f"E5 chart[{cid}]: declared `values` do not match values recomputed from "
                          f"{cv.get('data_file')} (remove the declared values or fix the data mapping)")
        if cv.get("n_groups", 0) == 0:
            errors.append(f"E5 chart[{cid}] computed 0 groups")
        if cv.get("n_rows_skipped", 0) > 0:
            warnings.append(f"W chart[{cid}]: {cv['n_rows_skipped']} non-numeric rows skipped in {cv.get('y')}")

    # canvas vs constraints
    cons = summary.get("constraints") or {}
    scan = cons.get("scan") or {}
    canvas = model.get("canvas") or {}
    for key in ("width", "height"):
        if scan.get(key) and str(canvas.get(key)) != str(scan[key]):
            errors.append(f"E7 canvas.{key}={canvas.get(key)} but case.json constraint says {scan[key]}")
    if scan.get("orientation"):
        got = canvas.get("orientation") or ("landscape" if int(canvas.get("width", 1600)) >= int(canvas.get("height", 1000)) * 1.05 else "portrait")
        if got != scan["orientation"]:
            errors.append(f"E7 canvas orientation {got!r} != constraint {scan['orientation']!r}")

    # colors
    for it in (model.get("color_map") or {}).get("legend", []):
        col = it.get("color", "")
        if not re.match(r"^#[0-9A-Fa-f]{6}$", col or ""):
            errors.append(f"E8 color_map entry {it.get('label')!r} has invalid color {col!r}")
    if charts and any(ch.get("series") for ch in charts) and not (model.get("chart_series") or (model.get("color_map") or {}).get("legend")):
        warnings.append("W charts use a series column but no chart_series/color_map legend is declared")

    if not model.get("sources"):
        warnings.append("W model.sources list is empty (list the refs you used)")
    if not model.get("caption"):
        warnings.append("W no caption declared (a short source-bound caption is expected)")

    report = {"status": "PASS" if not errors else "FAIL", "errors": errors,
              "warnings": warnings,
              "counts": {"panels": len(panels), "entities": len(ents),
                         "relations": len(model.get("relations") or []),
                         "charts": len(charts),
                         "results": len(narr.get("results") or []),
                         "sources": len(model.get("sources") or [])}}
    (work / "validation_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                 encoding="utf-8")
    for e in errors:
        print("ERROR:", e)
    for w in warnings:
        print("WARN:", w)
    print(f"RESULT: {report['status']} ({len(errors)} errors, {len(warnings)} warnings)")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
