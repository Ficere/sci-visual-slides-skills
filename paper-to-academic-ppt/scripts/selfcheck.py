#!/usr/bin/env python3
"""selfcheck.py — end-to-end run on a SYNTHETIC paper + template (not a hidden case).

Builds in <work>/selfcheck/case:
  case.json, task.md, paper.md (abstract/methods/results/limitations/conclusion +
  Figure/Table captions), figures/fig2.png (Pillow), template.pptx (python-pptx default
  template with master + layouts + theme).
Then runs: probe_env -> read_case -> extract_sources -> inspect_template ->
(write deck_plan.json) -> validate_plan -> build_deck -> render_preview ->
validate_deck -> finalize, plus negative tests that must be rejected.

Usage: python3 scripts/selfcheck.py --work work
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

CASE_JSON = {
    "case_id": "SELF-PPT-01",
    "title": "Spatially resolved metabolomics reveals lactate-driven immune exclusion",
    "audience": "departmental seminar (immunology + cancer metabolism)",
    "duration_min": 8,
    "max_slides": 8,
    "template": "template.pptx",
    "paper": "paper.md",
    "output_contract": {
        "editable_deck": "editable PPTX built from the template",
        "pdf_export": "PDF render of the deck",
        "preview_png": "PNG preview of the first slide",
        "evidence_map": "slide-level evidence mapping",
        "speaker_notes": "presenter notes",
        "change_log": "template/layout adaptation and change log",
        "result": "structured result with case_id and output_contract fields",
    },
}

TASK_MD = """# Synthetic case (self-check only)

Turn `paper.md` into an 8-minute departmental seminar deck (at most 8 slides) using
`template.pptx` (master/layout-based editable template). Keep every slide's claim
traceable to the paper (figure/table/section), put speaker notes in the notes pane,
and deliver the editable PPTX plus PDF/PNG previews.
"""

PAPER_MD = """Spatially resolved metabolomics reveals lactate-driven immune exclusion in pancreatic tumours

Abstract. Pancreatic ductal adenocarcinoma excludes cytotoxic T cells, but the metabolic signals that drive exclusion are poorly defined. We combined spatial metabolomics with multiplex imaging in human and mouse tumours to test whether lactate gradients shape T-cell infiltration.

Figure 1 | Study design and spatial metabolomics workflow. Fresh-frozen sections from human tumours and mouse models were profiled by MALDI mass spectrometry imaging and multiplex immunofluorescence.

Figure 2 | Lactate gradients across tumour regions. Lactate signal is highest in the tumour core and declines toward adjacent stroma (n = 24 patients).

Table 1 | Patient cohort characteristics (n = 24).

Methods. Tissue sections (10 µm) were analysed by MALDI-MSI at 50 µm resolution. CD8 was detected by multiplex immunofluorescence. Lactate concentration was quantified against calibration standards. MCT1 inhibitor AZD3965 was administered to tumour-bearing mice for 7 days.

Results. Lactate concentration was 3.2-fold higher in the tumour core than in adjacent stroma (p < 0.001). CD8+ T cells were 58% lower in high-lactate regions than in low-lactate regions. In mice, MCT1 inhibition restored T-cell infiltration by 2.1-fold.

Limitations. The cohort included 24 patients from a single centre, and causality was tested only in mouse models; clinical benefit of MCT1 inhibition remains untested.

Conclusion. Lactate accumulation is associated with T-cell exclusion in pancreatic cancer, and blocking lactate transport can re-enable anti-tumour immunity in mice.
"""


def run(cmd: list[str], expect: int = 0, env=None) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if r.returncode != expect:
        print("CMD FAILED:", " ".join(cmd))
        print("EXIT:", r.returncode, "expected", expect)
        print(r.stdout[-4000:])
        print(r.stderr[-4000:])
        raise SystemExit(1)
    return r


def find_block(sources: dict, needle: str) -> str:
    for ref, text in sources["refs"].items():
        if needle.lower() in text.lower():
            return ref
    raise SystemExit(f"selfcheck: no block contains {needle!r}")


def make_figure(path: Path):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (900, 520), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 0, 900, 46], fill=(47, 109, 179))
    dr.text((20, 14), "Figure 2 | Lactate signal across tumour regions", fill=(255, 255, 255))
    bars = [("Tumour core", 3.2, (200, 100, 30)), ("Interface", 1.9, (230, 159, 0)),
            ("Adjacent stroma", 1.0, (0, 114, 178))]
    x0, y0, bw, gap = 220, 450, 150, 70
    for i, (lab, val, col) in enumerate(bars):
        h = int(300 * val / 3.2)
        x = x0 + i * (bw + gap)
        dr.rectangle([x, y0 - h, x + bw, y0], fill=col)
        dr.text((x + 10, y0 - h - 22), f"{val:.1f}-fold", fill=(17, 24, 39))
        dr.text((x, y0 + 10), lab, fill=(17, 24, 39))
    dr.line([150, y0, 860, y0], fill=(100, 100, 100), width=2)
    dr.line([150, 120, 150, y0], fill=(100, 100, 100), width=2)
    dr.text((20, 490), "Synthetic illustration for self-check only (not real data).", fill=(120, 120, 120))
    img.save(path, "PNG")


def make_template(path: Path):
    from pptx import Presentation
    prs = Presentation()
    prs.save(str(path))


def build_plan(sources: dict) -> dict:
    b_title = find_block(sources, "Spatially resolved metabolomics reveals")
    b_abs = find_block(sources, "Pancreatic ductal adenocarcinoma excludes")
    b_fig1 = find_block(sources, "Figure 1 | Study design")
    b_fig2 = find_block(sources, "Figure 2 | Lactate gradients")
    b_tab = find_block(sources, "Table 1 | Patient cohort")
    b_meth = find_block(sources, "MALDI-MSI at 50 µm resolution")
    b_res = find_block(sources, "Lactate concentration was 3.2-fold higher")
    b_lim = find_block(sources, "The cohort included 24 patients")
    b_con = find_block(sources, "Lactate accumulation is associated")
    title = "Spatially resolved metabolomics reveals lactate-driven immune exclusion"
    return {
        "case_id": "SELF-PPT-01",
        "title": title,
        "audience": "departmental seminar (immunology + cancer metabolism)",
        "duration_min": 8,
        "slide_count_max": 8,
        "title_pt": 32,
        "body_pt": 20,
        "min_pt": 12,
        "page_numbers": True,
        "footer_text": "Spatially Resolved Metabolomics in PDAC · Departmental Seminar",
        "narrative": {
            "problem": "Pancreatic tumours exclude cytotoxic T cells; the metabolic signals are unclear.",
            "gap": "Whether lactate gradients shape T-cell infiltration had not been tested spatially.",
            "method": "Spatial metabolomics (MALDI-MSI) + multiplex imaging in human and mouse tumours.",
            "results": "Lactate is 3.2-fold higher in the core; CD8+ T cells are 58% lower in high-lactate regions; MCT1 inhibition restores infiltration 2.1-fold in mice.",
            "limitations": "Single-centre cohort of 24 patients; causality tested only in mice.",
            "takeaway": "Blocking lactate transport can re-enable anti-tumour immunity in mice.",
        },
        "slides": [
            {"id": "s1", "role": "title", "layout": "Title Slide",
             "title": title,
             "subtitle": "Departmental Seminar (Immunology & Cancer Metabolism) · 8 min · Human & Mouse PDAC Study",
             "bullets": [],
             "evidence": [{"what": "text", "ref": b_title, "quote": title}],
             "notes": "Open by framing the clinical puzzle: pancreatic tumours are immunologically cold. Say that this talk moves from the metabolic signal to a testable intervention, and keep the audience's focus on the spatial evidence."},
            {"id": "s2", "role": "problem", "layout": "Title and Content",
             "title": "Metabolic signals behind T-cell exclusion in PDAC remain undefined",
             "bullets": [
                 {"text": "Pancreatic ductal adenocarcinoma excludes cytotoxic T cells, but the metabolic signals are poorly defined.",
                  "source": b_abs,
                  "quote": "Pancreatic ductal adenocarcinoma excludes cytotoxic T cells, but the metabolic signals that drive exclusion are poorly defined."},
                 {"text": "Hypothesis: lactate gradients shape T-cell infiltration.",
                  "source": b_abs,
                  "quote": "test whether lactate gradients shape T-cell infiltration."},
             ],
             "evidence": [{"what": "section", "label": "Abstract", "ref": b_abs,
                           "quote": "Pancreatic ductal adenocarcinoma excludes cytotoxic T cells"}],
             "notes": "Emphasise that this is a question about mechanism, not a new therapy yet. Transition: to test the gradient hypothesis we needed spatially resolved metabolites and T-cell markers in the same section."},
            {"id": "s3", "role": "method", "layout": "Title and Content",
             "title": "Spatial metabolomics and multiplex imaging in human and mouse tumours",
             "bullets": [
                 {"text": "MALDI-MSI at 50 µm resolution on 10 µm fresh-frozen sections.",
                  "source": b_meth,
                  "quote": "Tissue sections (10 µm) were analysed by MALDI-MSI at 50 µm resolution."},
                 {"text": "CD8 by multiplex immunofluorescence; lactate quantified against calibration standards.",
                  "source": b_meth,
                  "quote": "CD8 was detected by multiplex immunofluorescence. Lactate concentration was quantified against calibration standards."},
                 {"text": "MCT1 inhibitor AZD3965 given to tumour-bearing mice for 7 days.",
                  "source": b_meth,
                  "quote": "MCT1 inhibitor AZD3965 was administered to tumour-bearing mice for 7 days."},
             ],
             "evidence": [{"what": "section", "label": "Methods", "ref": b_meth},
                          {"what": "figure", "label": "Figure 1", "ref": b_fig1}],
             "callout": "**Paired readout**: Co-registered MALDI-MSI (50 µm) + multiplex CD8 IF on identical 10 µm sections, followed by 7-day mouse MCT1 blockade.",
             "citation": "Source: Methods & Figure 1 (MALDI-MSI + multiplex IF + AZD3965).",
             "notes": "If asked about resolution: 50 µm pixels can resolve tumour core versus stroma, not single cells, so T-cell density is measured in multiplex images registered to the same section. Transition: the first readout is the lactate gradient."},
            {"id": "s4", "role": "results", "layout": "Title and Content",
             "title": "Lactate is 3.2-fold higher in the tumour core",
             "bullets": [
                 {"text": "**Core-to-stroma gradient**: Quantified at 3.2-fold higher concentration in tumour core vs adjacent stroma (p < 0.001).",
                  "source": b_res,
                  "quote": "Lactate concentration was 3.2-fold higher in the tumour core than in adjacent stroma (p < 0.001)."},
                 {"text": "Gradient quantified in n = 24 patients.",
                  "source": b_fig2, "quote": "n = 24 patients"},
             ],
             "evidence": [{"what": "figure", "label": "Figure 2", "ref": b_fig2},
                          {"what": "section", "label": "Results", "ref": b_res}],
             "visuals": [{"file": "figures/fig2.png",
                          "caption": "Figure 2 | Lactate gradients across tumour regions (n = 24 patients).",
                          "source_ref": b_fig2}],
             "callout": "**Takeaway**: Steep tumour-core lactate elevation (3.2-fold, p < 0.001) establishes a robust metabolic gradient across all 24 patient tumours.",
             "citation": "Source: Results & Figure 2 (n = 24 patients).",
             "notes": "Walk the audience across the bars from stroma to core before quoting the 3.2-fold number. Mention that p < 0.001 comes from the paired regional comparison and that the cohort table lists stage distribution if asked."},
            {"id": "s5", "role": "results", "layout": "Title and Content",
             "title": "CD8+ T cells are 58% lower in high-lactate regions",
             "bullets": [
                 {"text": "**Spatial exclusion**: High-lactate regions show 58% fewer infiltrating CD8+ T cells than low-lactate zones.",
                  "source": b_res,
                  "quote": "CD8+ T cells were 58% lower in high-lactate regions than in low-lactate regions."},
                 {"text": "**Preclinical rescue**: 7-day MCT1 blockade restores intratumoural T-cell infiltration by 2.1-fold in mice.",
                  "source": b_res,
                  "quote": "In mice, MCT1 inhibition restored T-cell infiltration by 2.1-fold."},
             ],
             "evidence": [{"what": "section", "label": "Results", "ref": b_res},
                          {"what": "table", "label": "Table 1", "ref": b_tab}, {"what": "section", "label": "Methods", "ref": b_meth}],
             "table": {
                 "headers": ["Readout", "Model", "Effect Size"],
                 "rows": [
                     ["Tumour-core lactate", "Human PDAC (n = 24)", "3.2-fold higher (p < 0.001)"],
                     ["CD8+ T-cell density", "High vs low lactate", "58% lower"],
                     ["MCT1 inhibition (AZD3965)", "Mouse tumour (7 d)", "2.1-fold T-cell restoration"]
                 ],
                 "caption": "Summary of spatial association (human) and causal rescue (mouse).",
                 "source_ref": b_res
             },
             "callout": "**Mechanistic distinction**: Human spatial data establish association; mouse MCT1 blockade provides causal rescue evidence.",
             "citation": "Source: Results & Table 1 (n = 24 human cohort; 7-day mouse AZD3965).",
             "notes": "Separate association from intervention: the human data show spatial association, while the rescue experiment in mice is causal evidence. Pause before the MCT1 result and flag that it is preclinical."},
            {"id": "s6", "role": "limitations", "layout": "Title and Content",
             "title": "Small single-centre cohort and mouse-only causality limit clinical transfer",
             "bullets": [
                 {"text": "Cohort: 24 patients from a single centre.",
                  "source": b_lim, "quote": "The cohort included 24 patients from a single centre"},
                 {"text": "Causality tested only in mouse models; clinical benefit of MCT1 inhibition untested.",
                  "source": b_lim,
                  "quote": "causality was tested only in mouse models; clinical benefit of MCT1 inhibition remains untested."},
             ],
             "evidence": [{"what": "section", "label": "Limitations", "ref": b_lim}],
             "callout": "**Boundary**: Multi-centre human validation and clinical MCT1-blockade trials are required before therapeutic translation.",
             "citation": "Source: Limitations (n = 24 single-centre cohort; preclinical mouse model).",
             "notes": "Anticipate the reviewer question about generalisability: a single centre and a small cohort limit external validity, and the rescue is preclinical. Transition to what would be needed for a clinical test."},
            {"id": "s7", "role": "conclusion", "layout": "Title and Content",
             "title": "Blocking lactate transport can re-enable anti-tumour immunity",
             "bullets": [
                 {"text": "Lactate accumulation is associated with T-cell exclusion in pancreatic cancer.",
                  "source": b_con,
                  "quote": "Lactate accumulation is associated with T-cell exclusion in pancreatic cancer"},
                 {"text": "**Preclinical proof of concept**: Pharmacological MCT1 inhibition restores anti-tumour T-cell entry in mice.",
                  "source": b_con,
                  "quote": "blocking lactate transport can re-enable anti-tumour immunity in mice."},
             ],
             "evidence": [{"what": "section", "label": "Conclusion", "ref": b_con}],
             "callout": "**Take-home**: Tumour lactate gradients mark T-cell exclusion in human PDAC, and MCT1 inhibition causally restores infiltration in mice.",
             "citation": "Source: Conclusion & Results (human spatial association + mouse causal rescue).",
             "notes": "Close on the two-part take-home: spatial association in patients plus a causal rescue in mice. Offer the next step as a biomarker-stratified trial of MCT1 inhibition and invite questions about the cohort."},
        ],
        "uncertainty": [
            {"text": "Mouse-only causality; clinical benefit untested.", "ref": b_lim},
        ],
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
    (case_dir / "figures").mkdir(parents=True)
    (case_dir / "case.json").write_text(json.dumps(CASE_JSON, ensure_ascii=False, indent=2), encoding="utf-8")
    (case_dir / "task.md").write_text(TASK_MD, encoding="utf-8")
    (case_dir / "paper.md").write_text(PAPER_MD, encoding="utf-8")
    make_figure(case_dir / "figures" / "fig2.png")
    make_template(case_dir / "template.pptx")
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
    check("read_case: case_id", summary["case_id"] == "SELF-PPT-01", summary["case_id"])
    check("read_case: contract fields", len(summary["output_contract_fields"]) == 7,
          str([f["field"] for f in summary["output_contract_fields"]]))
    dc = summary.get("deck_constraints", {})
    check("read_case: deck constraints found",
          str(dc.get("duration_min")) == "8" or "8" in str(dc.get("duration_min", "")),
          json.dumps(dc))
    check("read_case: suggested map covers contract",
          all(f["field"] in summary["suggested_contract_map"] for f in summary["output_contract_fields"]),
          json.dumps(summary["suggested_contract_map"]))
    run([py, S("extract_sources.py"), "--input", str(case_dir), "--work", str(work)])
    sources = json.loads((work / "sources.json").read_text(encoding="utf-8"))
    pi = sources["paper_index"]
    check("extract: blocks", len(sources["refs"]) >= 8, f"{len(sources['refs'])} refs")
    check("extract: figures indexed", len(pi["figures"]) >= 2, str([f["label"] for f in pi["figures"]]))
    check("extract: tables indexed", len(pi["tables"]) >= 1, str([t["label"] for t in pi["tables"]]))
    check("extract: sections indexed", len(pi["sections"]) >= 5, str([s["label"] for s in pi["sections"]]))

    # 3 template
    run([py, S("inspect_template.py"), "--input", str(case_dir), "--work", str(work)])
    tprof = json.loads((work / "template_profile.json").read_text(encoding="utf-8"))
    lnames = [l["name"] for m in tprof["masters"] for l in m["layouts"]]
    check("template: layouts discovered", len(lnames) >= 5, str(lnames))
    check("template: theme fonts", bool(tprof["masters"][0]["theme"]["fonts"].get("major")),
          json.dumps(tprof["masters"][0]["theme"]["fonts"]))
    check("template: slide size", tprof["size"]["cx"] > 0 and tprof["size"]["cy"] > 0,
          f"{tprof['size']['width_in']}x{tprof['size']['height_in']}in")

    # 4 plan + validate
    plan = build_plan(sources)
    (work / "deck_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    r = run([py, S("validate_plan.py"), "--work", str(work), "--input", str(case_dir)])
    check("validate_plan: PASS", "RESULT: PASS" in r.stdout, r.stdout.strip().splitlines()[-1])

    # 5 build
    r = run([py, S("build_deck.py"), "--input", str(case_dir), "--work", str(work), "--out", str(out)])
    build = json.loads((work / "build_report.json").read_text(encoding="utf-8"))
    deck = out / "presentation.pptx"
    check("build: deck exists", deck.exists() and deck.stat().st_size > 10000, f"{deck.stat().st_size if deck.exists() else 0} bytes")
    check("build: python-pptx builder", build.get("builder") == "python-pptx", str(build.get("builder")))
    check("build: slide count", build.get("slide_count") == 7, str(build.get("slide_count")))
    check("build: template sample slides removed", build.get("removed_template_slides", 0) == 0,
          str(build.get("removed_template_slides")))
    check("build: notes written", all(s["notes"] for s in build["slides"]), "")
    check("build: title slide subtitle in placeholder", "subtitle" in build["slides"][0]["placeholders_filled"],
          str(build["slides"][0]["placeholders_filled"]))
    check("build: no fallback textbox on content slides",
          all(not s["fallback_textbox"] for s in build["slides"][1:]),
          str([s["index"] for s in build["slides"] if s["fallback_textbox"]]))
    check("build: picture aspect preserved",
          build["slides"][3]["pictures"] and build["slides"][3]["pictures"][0]["aspect_preserved"],
          str(build["slides"][3]["pictures"]))
    # inspect built deck independently
    sys.path.insert(0, str(SCRIPTS))
    import pptxlib
    prof = pptxlib.inspect_pptx(deck)
    check("deck inspect: 7 slides + layouts from template",
          prof["slide_count"] == 7 and all(s["layout_name"] in lnames for s in prof["slides"]),
          str([s["layout_name"] for s in prof["slides"]]))
    check("deck inspect: notes present", all(s["notes"] for s in prof["slides"]),
          str([len(s["notes"]) for s in prof["slides"]]))
    check("deck inspect: theme fonts kept",
          prof["masters"][0]["theme"]["fonts"] == tprof["masters"][0]["theme"]["fonts"],
          json.dumps(prof["masters"][0]["theme"]["fonts"]))
    check("deck inspect: picture embedded",
          any(sh["kind"] == "pic" for s in prof["slides"] for sh in s["shapes"]), "")

    # 6 render (Pillow fallback locally: no LibreOffice on this machine)
    r = run([py, S("render_preview.py"), "--work", str(work), "--out", str(out)])
    render = json.loads((work / "render_report.json").read_text(encoding="utf-8"))
    check("render: PDF produced", bool(render.get("pdf")) and Path(render["pdf"]).exists(),
          str(render.get("pdf")))
    check("render: PDF pages == slides", render.get("pdf_pages") == 7, str(render.get("pdf_pages")))
    check("render: 7 PNG previews", len(render.get("pngs") or []) == 7, str(len(render.get("pngs") or [])))
    check("render: mode recorded", render.get("render_mode") in ("office_pdf", "schematic_preview"),
          str(render.get("render_mode")))

    # 7 validate deck
    r = run([py, S("validate_deck.py"), "--work", str(work), "--out", str(out), "--input", str(case_dir)])
    check("validate_deck: PASS", "RESULT: PASS" in r.stdout, r.stdout.strip().splitlines()[-1])

    # 8 finalize
    r = run([py, S("finalize.py"), "--input", str(case_dir), "--work", str(work), "--output", str(out)])
    check("finalize: delivered", "STATUS: ok" in r.stdout, r.stdout.strip().splitlines()[0])
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check("finalize: result case_id", result["case_id"] == "SELF-PPT-01", result["case_id"])
    check("finalize: all contract fields mapped",
          all(result["output_contract"].get(f["field"]) for f in summary["output_contract_fields"]),
          json.dumps(result["output_contract"]))
    emap = json.loads((out / "evidence_map.json").read_text(encoding="utf-8"))
    check("finalize: evidence map slides", len(emap["slides"]) == 7, str(len(emap["slides"])))
    check("finalize: evidence resolved", all(e["resolved"] for s in emap["slides"] for e in s["evidence"]), "")
    check("finalize: coverage flags", all(emap["coverage"].get(k) for k in
                                          ("has_title", "has_problem", "has_method", "has_results",
                                           "has_conclusion")), json.dumps(emap["coverage"]))
    notes_md = (out / "deck_notes.md").read_text(encoding="utf-8")
    check("finalize: deck_notes per slide", notes_md.count("## Slide ") == 7, str(notes_md.count("## Slide ")))
    changes = (out / "changes.md").read_text(encoding="utf-8")
    check("finalize: changes lists slide map + checks", "Slide map" in changes and "deck validation" in changes, "")

    # 9 negative tests (validate_plan)
    neg = base / "neg"
    neg.mkdir(parents=True)
    for name in ("sources.json", "case_summary.json", "template_profile.json"):
        shutil.copy(work / name, neg / name)

    def variant(name: str, mutate) -> Path:
        m = json.loads(json.dumps(plan))
        mutate(m)
        p = neg / name
        p.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return p

    def bad_quote(m):
        m["slides"][1]["bullets"][0]["quote"] = "This sentence is not in the paper."

    p = variant("plan_bad_quote.json", bad_quote)
    r = run([py, S("validate_plan.py"), "--work", str(neg), "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: non-verbatim quote rejected (E3)", "E3" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    p = variant("plan_missing_evidence.json", lambda m: m["slides"][2].__setitem__("evidence", []))
    r = run([py, S("validate_plan.py"), "--work", str(neg), "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: slide without evidence rejected (E3)", "E3" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    def repeat_notes(m):
        s = m["slides"][1]
        s["notes"] = " ".join([s["title"]] + [b["text"] for b in s["bullets"]])

    p = variant("plan_repeat_notes.json", repeat_notes)
    r = run([py, S("validate_plan.py"), "--work", str(neg), "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: notes repeating slide text rejected (E5)", "E5" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    def too_many(m):
        while len(m["slides"]) < 10:
            m["slides"].append(json.loads(json.dumps(m["slides"][-1])))

    p = variant("plan_too_many.json", too_many)
    r = run([py, S("validate_plan.py"), "--work", str(neg), "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: slide count over limit rejected (E1)", "E1" in r.stdout and "exceeds" in r.stdout,
          r.stdout.splitlines()[0] if r.stdout else "")

    p = variant("plan_bad_layout.json", lambda m: m["slides"][2].__setitem__("layout", "Fancy Grid"))
    r = run([py, S("validate_plan.py"), "--work", str(neg), "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: unknown template layout rejected (E2)", "E2" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    def fake_number(m):
        m["slides"][3]["title"] = "Lactate is 9.9-fold higher in the tumour core"

    p = variant("plan_fake_number.json", fake_number)
    r = run([py, S("validate_plan.py"), "--work", str(neg), "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: number without provenance rejected (E4)", "E4" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    def overflow(m):
        m["slides"][1]["bullets"] = [
            {"text": "This is a deliberately overlong bullet that keeps going and going to force the text "
                     "past the placeholder height even after the font has been reduced to the minimum size. " * 3,
             "source": m["slides"][1]["bullets"][0]["source"]} for _ in range(8)]

    p = variant("plan_overflow.json", overflow)
    r = run([py, S("validate_plan.py"), "--work", str(neg), "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: impossible text fit rejected (E6)", "E6" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    # negative: deck validation catches missing notes
    try:
        from pptx import Presentation
        prs = Presentation(str(deck))
        prs.slides[1].notes_slide.notes_text_frame.text = ""
        bad_deck = neg / "deck_nonotes.pptx"
        prs.save(str(bad_deck))
        r = run([py, S("validate_deck.py"), "--work", str(work), "--out", str(out), "--input", str(case_dir),
                 "--deck", str(bad_deck)], expect=1)
        check("neg: deck without notes rejected (D4)", "D4" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")
    except Exception as exc:
        check("neg: deck without notes rejected (D4)", False, f"could not build variant: {exc}")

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
