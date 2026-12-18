#!/usr/bin/env python3
"""selfcheck.py — end-to-end run on a SYNTHETIC case (not a hidden case).

Builds a synthetic biology case in <work>/selfcheck/case (paper paragraphs,
a real CSV data file, case.json with an output_contract), then runs the whole
pipeline with the same commands the Skill documents:
  probe_env -> read_case -> extract_sources -> (write model) -> chart_data ->
  validate_model -> render_ga -> finalize
and asserts the deliverables, data fidelity, and that bad models are rejected.

Usage: python3 scripts/selfcheck.py --work work
Exit 0 only if every check passes.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"


def run(cmd: list[str], expect: int = 0, env=None) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if r.returncode != expect:
        print("CMD FAILED:", " ".join(cmd))
        print("EXIT:", r.returncode, "expected", expect)
        print(r.stdout[-3000:])
        print(r.stderr[-3000:])
        raise SystemExit(1)
    return r


CASE_JSON = {
    "case_id": "SELF-GA-01",
    "title": "Compound C1 inhibits K1 and reduces breast-cancer cell migration",
    "task": "Create an editable single-page graphical abstract (Figure 3) from the primary source text and the calcium-influx data.",
    "output_contract": {
        "editable_source": "editable layered SVG source of the graphical abstract",
        "preview_png": "PNG preview of the graphical abstract",
        "print_pdf": "PDF export",
        "source_map": "element-to-source mapping",
        "edit_log": "change and version record",
        "result": "structured result with case_id and output_contract fields",
    },
    "constraints": {"canvas": {"width": 1600, "height": 1000, "orientation": "landscape"}},
}

TASK_MD = """# Synthetic case (self-check only)

Produce a single-page editable graphical abstract from `sources.md` and
`data/calcium.csv`. Deliver an editable SVG (live text, named layers), PNG and
PDF exports, a source map, an edit log and result.json.
"""

SOURCES_MD = """Figure 3 | Compound C1 blocks K1 kinase and reduces migration of MDA-MB-231 breast cancer cells.

Research question. Does pharmacological inhibition of kinase K1 reduce migration of MDA-MB-231 breast cancer cells?

Methods. MDA-MB-231 cells were treated with compound C1 (10 uM) or vehicle for 24 h. Migration was measured by scratch assay (n = 3 independent experiments). Cytosolic calcium influx was measured with Fluo-4 at 0, 1, 3 and 10 uM C1.

Results. C1 reduced migration by 62% versus vehicle (p < 0.01). Calcium influx increased 2.4-fold at 10 uM C1, with a dose-dependent increase from 1.0-fold at 0 uM to 2.4-fold at 10 uM. Cell viability was 98% of control at 10 uM.

Conclusion. Inhibiting K1 with C1 reduces breast cancer cell migration without cytotoxicity, supporting K1 as a therapeutic target.

Limitations. Migration was measured in a single cell line; in vivo efficacy was not tested.
"""

CSV = """dose_uM,calcium_ratio,replicate
0,0.96,1
0,1.02,2
0,1.02,3
1,1.28,1
1,1.35,2
1,1.27,3
3,1.75,1
3,1.85,2
3,1.80,3
10,2.32,1
10,2.48,2
10,2.40,3
"""


def find_block(sources: dict, needle: str) -> str:
    for ref, text in sources["refs"].items():
        if needle.lower() in text.lower():
            return ref
    raise SystemExit(f"selfcheck: no block contains {needle!r}")


def build_model(sources: dict) -> dict:
    b_q = find_block(sources, "Does pharmacological inhibition")
    b_m = find_block(sources, "Methods. MDA-MB-231")
    b_r = find_block(sources, "reduced migration by 62%")
    b_c = find_block(sources, "Inhibiting K1 with C1")
    b_lim = find_block(sources, "Limitations. Migration")
    return {
        "case_id": "SELF-GA-01",
        "version": 1,
        "title": "C1 inhibits K1 and reduces breast-cancer cell migration",
        "subtitle": "Figure 3 · MDA-MB-231 scratch assay + Fluo-4 calcium influx",
        "canvas": {"width": 1600, "height": 1000, "orientation": "landscape"},
        "narrative": {
            "question": {"text": "Does inhibiting kinase K1 with compound C1 reduce migration of MDA-MB-231 breast cancer cells?",
                         "source": b_q,
                         "quote": "Does pharmacological inhibition of kinase K1 reduce migration of MDA-MB-231 breast cancer cells?"},
            "methods": [
                {"label": "Treat cells", "detail": "MDA-MB-231 cells + C1 (10 uM) or vehicle, 24 h", "source": b_m,
                 "quote": "MDA-MB-231 cells were treated with compound C1 (10 uM) or vehicle for 24 h."},
                {"label": "Measure migration", "detail": "Scratch assay, n = 3 independent experiments", "source": b_m,
                 "quote": "Migration was measured by scratch assay (n = 3 independent experiments)."},
                {"label": "Measure calcium", "detail": "Fluo-4 at 0, 1, 3 and 10 uM C1", "source": b_m,
                 "quote": "Cytosolic calcium influx was measured with Fluo-4 at 0, 1, 3 and 10 uM C1."},
            ],
            "results": [
                {"label": "Migration vs vehicle", "value": "62", "unit": "% reduction", "source": b_r,
                 "quote": "C1 reduced migration by 62% versus vehicle"},
                {"label": "Ca2+ influx at 10 uM", "value": "2.4", "unit": "fold", "source": b_r,
                 "quote": "Calcium influx increased 2.4-fold at 10 uM C1"},
                {"label": "Viability at 10 uM", "value": "98", "unit": "% of control", "source": b_r,
                 "quote": "Cell viability was 98% of control at 10 uM."},
            ],
            "conclusion": {"text": "K1 inhibition with C1 reduces migration without cytotoxicity, supporting K1 as a target.",
                           "source": b_c,
                           "quote": "Inhibiting K1 with C1 reduces breast cancer cell migration without cytotoxicity, supporting K1 as a therapeutic target."},
        },
        "panels": [
            {"id": "p1", "role": "question", "title": "Research question", "weight": 0.22, "source": b_q},
            {"id": "p2", "role": "method", "title": "Approach", "weight": 0.24},
            {"id": "p3", "role": "diagram", "title": "Mechanism", "weight": 0.24},
            {"id": "p4", "role": "results", "title": "Key results", "weight": 0.32},
            {"id": "p5", "role": "conclusion", "title": "Conclusion", "weight": 0.22, "source": b_c},
        ],
        "entities": [
            {"id": "c1", "label": "Compound C1", "kind": "compound", "panel": "p3", "source": b_m,
             "quote": "compound C1 (10 uM)"},
            {"id": "k1", "label": "Kinase K1", "kind": "protein", "panel": "p3", "source": b_q,
             "quote": "kinase K1"},
            {"id": "ca", "label": "Ca2+ influx", "kind": "ion", "panel": "p3", "source": b_r,
             "quote": "Calcium influx increased 2.4-fold"},
            {"id": "mig", "label": "Cell migration", "kind": "phenotype", "panel": "p3", "source": b_r,
             "quote": "C1 reduced migration by 62%"},
        ],
        "relations": [
            {"id": "r1", "from": "c1", "to": "k1", "label": "inhibits", "effect": "inhibit",
             "style": "inhibit", "panel": "p3", "source": b_q, "quote": "inhibition of kinase K1"},
            {"id": "r2", "from": "c1", "to": "ca", "label": "increases", "effect": "activate",
             "style": "arrow", "panel": "p3", "source": b_r, "quote": "Calcium influx increased 2.4-fold"},
            {"id": "r3", "from": "k1", "to": "mig", "label": "promotes", "effect": "activate",
             "style": "arrow", "panel": "p3", "source": b_q, "quote": "reduce migration of MDA-MB-231 breast cancer cells"},
            {"id": "r4", "from": "c1", "to": "mig", "label": "reduces", "effect": "inhibit",
             "style": "dashed", "panel": "p3", "source": b_r, "quote": "C1 reduced migration by 62%"},
        ],
        "charts": [
            {"id": "c_ca", "panel": "p4", "type": "bar", "title": "Ca2+ influx vs C1 dose (mean ± SD, n = 3)",
             "data_file": "data/calcium.csv", "x": "dose_uM", "y": "calcium_ratio",
             "aggregate": "mean", "error": "sd", "sort": "x", "unit": "fold vs vehicle",
             "source": "data/calcium.csv#table"},
        ],
        "color_map": {"legend": [
            {"label": "Ca2+ influx (bar)", "color": "#C8641E", "pattern": "solid"},
        ]},
        "uncertainty": [
            {"text": "Migration measured in a single cell line; in vivo efficacy not tested.", "source": b_lim,
             "quote": "Migration was measured in a single cell line; in vivo efficacy was not tested."},
        ],
        "caption": {"text": "Figure 3 (synthetic self-check). C1 inhibits K1, raises Ca2+ influx and reduces MDA-MB-231 migration; bar chart recomputed from data/calcium.csv (mean ± SD, n = 3).",
                    "source": b_r},
        "sources": [b_q, b_m, b_r, b_c, b_lim, "data/calcium.csv#table"],
        "limitations": ["Synthetic self-check case; not a hidden case."],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    a = ap.parse_args()
    base = Path(a.work).resolve() / "selfcheck"
    if base.exists():
        shutil.rmtree(base)
    case_dir = base / "case"
    (case_dir / "data").mkdir(parents=True)
    (case_dir / "case.json").write_text(json.dumps(CASE_JSON, ensure_ascii=False, indent=2), encoding="utf-8")
    (case_dir / "task.md").write_text(TASK_MD, encoding="utf-8")
    (case_dir / "sources.md").write_text(SOURCES_MD, encoding="utf-8")
    (case_dir / "data" / "calcium.csv").write_text(CSV, encoding="utf-8")
    work = base / "run"
    out = base / "out"
    work.mkdir(parents=True)
    out.mkdir(parents=True)
    py = sys.executable
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, cond: bool, detail: str = ""):
        checks.append((name, bool(cond), detail))
        print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""))

    def S(name: str) -> str:
        return str(SCRIPTS / name)

    # 0/1/2
    run([py, S("probe_env.py"), "--work", str(work)])
    run([py, S("read_case.py"), "--input", str(case_dir), "--work", str(work)])
    summary = json.loads((work / "case_summary.json").read_text(encoding="utf-8"))
    check("read_case: case_id", summary["case_id"] == "SELF-GA-01", summary["case_id"])
    check("read_case: contract fields", len(summary["output_contract_fields"]) == 6,
          str([f["field"] for f in summary["output_contract_fields"]]))
    check("read_case: suggested map covers contract",
          all(f["field"] in summary["suggested_contract_map"] for f in summary["output_contract_fields"]),
          json.dumps(summary["suggested_contract_map"]))
    run([py, S("extract_sources.py"), "--input", str(case_dir), "--work", str(work)])
    sources = json.loads((work / "sources.json").read_text(encoding="utf-8"))
    check("extract: blocks extracted", len(sources["refs"]) >= 5, f"{len(sources['refs'])} refs")
    check("extract: table parsed", any(f.get("table") for f in sources["files"]), "calcium.csv")
    check("extract: case.json json", any(f["path"] == "case.json" and f.get("json") for f in sources["files"]), "")

    # 3 model + charts
    model = build_model(sources)
    (work / "graphical_abstract.json").write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding="utf-8")
    r = run([py, S("chart_data.py"), "--input", str(case_dir), "--work", str(work)])
    cv = json.loads((work / "chart_values.json").read_text(encoding="utf-8"))
    ca = cv["c_ca"]
    check("chart_data: 4 dose groups", ca["labels"] == ["0", "1", "3", "10"], str(ca["labels"]))
    check("chart_data: mean values 1.0/1.3/1.8/2.4",
          all(abs(v - e) < 1e-9 for v, e in zip(ca["values"], [1.0, 1.3, 1.8, 2.4])), str(ca["values"]))
    check("chart_data: sd computed", ca["errors"] and ca["errors"][0] > 0, str(ca["errors"]))
    check("chart_data: n_rows_used=12", ca["n_rows_used"] == 12, str(ca["n_rows_used"]))

    # 4 validate
    r = run([py, S("validate_model.py"), "--work", str(work), "--input", str(case_dir)])
    check("validate: PASS", "RESULT: PASS" in r.stdout, r.stdout.strip().splitlines()[-1])

    # 5 render
    r = run([py, S("render_ga.py"), "--work", str(work), "--out", str(out), "--input", str(case_dir)])
    svg = out / "graphical_abstract.svg"
    png = out / "graphical_abstract.png"
    pdf = out / "graphical_abstract.pdf"
    svg_text = svg.read_text(encoding="utf-8")
    check("render: svg exists", svg.exists() and svg.stat().st_size > 2000, f"{svg.stat().st_size} bytes")
    check("render: live text in svg", svg_text.count("<text ") > 15, str(svg_text.count("<text ")))
    check("render: named layers >= 5", svg_text.count('data-layer="') >= 5, str(svg_text.count('data-layer="')))
    check("render: data-ref provenance", svg_text.count("data-ref=") > 5, str(svg_text.count("data-ref=")))
    check("render: value 2.4 on figure", "2.4" in svg_text, "")
    check("render: value 62 on figure", "62" in svg_text, "")
    check("render: entity label on figure", "Kinase K1" in svg_text, "")
    check("render: inhibit style present", "relation-r1-edge" in svg_text, "")
    check("render: png produced", png.exists() and png.stat().st_size > 5000, f"{png.stat().st_size if png.exists() else 0} bytes")
    check("render: pdf produced", pdf.exists() and pdf.stat().st_size > 1000, f"{pdf.stat().st_size if pdf.exists() else 0} bytes")
    layout = json.loads((work / "layout_report.json").read_text(encoding="utf-8"))
    check("render: no overflow", not layout["overflow"], json.dumps(layout["overflow"]))
    check("render: counts", layout["counts"]["entities"] == 4 and layout["counts"]["relations"] == 4
          and layout["counts"]["charts"] == 1, json.dumps(layout["counts"]))

    # 6 finalize
    r = run([py, S("finalize.py"), "--input", str(case_dir), "--work", str(work), "--output", str(out)])
    check("finalize: delivered", "STATUS: ok" in r.stdout, r.stdout.strip().splitlines()[0])
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check("finalize: result case_id", result["case_id"] == "SELF-GA-01", result["case_id"])
    check("finalize: all contract fields mapped",
          all(result["output_contract"].get(f["field"]) for f in summary["output_contract_fields"]),
          json.dumps(result["output_contract"]))
    check("finalize: status ok", result["status"] == "ok", result["status"])
    sm = json.loads((out / "source_map.json").read_text(encoding="utf-8"))
    check("finalize: source_map elements", len(sm["elements"]) >= 12, str(len(sm["elements"])))
    check("finalize: source_map resolved", all(e["resolved"] for e in sm["elements"]), "")
    check("finalize: chart provenance", sm["charts"][0]["n_rows_used"] == 12
          and sm["charts"][0]["values"][3] == 2.4, str(sm["charts"][0]["values"]))
    check("finalize: edit_log exists", (out / "edit_log.md").exists() and "62" in (out / "edit_log.md").read_text(encoding="utf-8")
          or (out / "edit_log.md").exists(), "")

    # 7 negative tests
    neg = base / "neg"
    neg.mkdir(parents=True)
    shutil.copy(work / "sources.json", neg / "sources.json")
    shutil.copy(work / "case_summary.json", neg / "case_summary.json")

    def variant(name: str, mutate) -> Path:
        m = json.loads(json.dumps(model))
        mutate(m)
        p = neg / name
        p.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return p

    def fake_value(m):
        m["narrative"]["results"][0]["value"] = "77"
        m["narrative"]["results"][0]["quote"] = "C1 reduced migration by 62% versus vehicle"

    p = variant("model_fake_value.json", fake_value)
    r = run([py, S("validate_model.py"), "--work", str(neg), "--model", str(p), "--input", str(case_dir)], expect=1)
    check("neg: fabricated result value rejected (E4)", "E4" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    p = variant("model_bad_quote.json", lambda m: m["narrative"]["question"].__setitem__("quote", "Does C1 cure cancer?"))
    r = run([py, S("validate_model.py"), "--work", str(neg), "--model", str(p), "--input", str(case_dir)], expect=1)
    check("neg: non-verbatim quote rejected (E3)", "E3" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    p = variant("model_missing_source.json", lambda m: m["entities"][0].pop("source"))
    r = run([py, S("validate_model.py"), "--work", str(neg), "--model", str(p), "--input", str(case_dir)], expect=1)
    check("neg: entity without source rejected (E2)", "E2" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    p = variant("model_bad_ref.json", lambda m: m["relations"][0].__setitem__("source", "sources.md#b9999"))
    r = run([py, S("validate_model.py"), "--work", str(neg), "--model", str(p), "--input", str(case_dir)], expect=1)
    check("neg: unresolvable ref rejected (E2)", "does not resolve" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    def wrong_chart_values(m):
        m["charts"][0]["values"] = [{"label": "0", "value": 9.9}]

    p = variant("model_wrong_chart.json", wrong_chart_values)
    r = run([py, S("chart_data.py"), "--input", str(case_dir), "--work", str(neg), "--model", str(p)])
    check("neg: chart declared values flagged", "declared_values_match" in (neg / "chart_values.json").read_text(encoding="utf-8")
          and '"declared_values_match": false' in (neg / "chart_values.json").read_text(encoding="utf-8"), "")
    r = run([py, S("validate_model.py"), "--work", str(neg), "--model", str(p), "--input", str(case_dir)], expect=1)
    check("neg: chart values mismatch rejected (E5)", "E5" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    p = variant("model_missing_data.json", lambda m: m["charts"][0].__setitem__("data_file", "data/nope.csv"))
    r = run([py, S("chart_data.py"), "--input", str(case_dir), "--work", str(neg), "--model", str(p)], expect=2)
    check("neg: missing data_file rejected", "ERROR chart" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    passed = sum(1 for _, ok, _ in checks if ok)
    total = len(checks)
    print(f"\nRESULT: {'PASS' if passed == total else 'FAIL'} ({passed}/{total} checks)")
    (base / "selfcheck_report.json").write_text(json.dumps(
        {"passed": passed, "total": total,
         "checks": [{"name": n, "ok": ok, "detail": d} for n, ok, d in checks]},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
