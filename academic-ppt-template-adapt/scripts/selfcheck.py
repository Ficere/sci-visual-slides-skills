#!/usr/bin/env python3
"""selfcheck.py — end-to-end run on a SYNTHETIC source deck + target template.

Builds in <work>/selfcheck/case:
  case.json, task.md, source_deck.pptx (6 slides, old theme, notes, 1 picture,
  one long slide that must be split), target_template.pptx (16:9, different theme
  fonts, master + layouts), figures/fig2.png.
Then runs: probe_env -> read_case -> extract_sources -> inspect_pptx ->
plan_migration -> migrate_deck -> render_preview -> validate_migration -> finalize
plus negative tests that must be rejected.

Usage: python3 scripts/selfcheck.py --work work
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"

CASE_JSON = {
    "case_id": "SELF-MIG-01",
    "template": "target_template.pptx",
    "source_deck": "source_deck.pptx",
    "min_pt": 14,
    "max_slides": 12,
    "page_numbers": True,
    "footer_text": "Adapted deck | self-check",
    "output_contract": {
        "adapted_deck": "editable PPTX rebuilt on the target template",
        "pdf_export": "PDF render of the adapted deck",
        "preview_png": "PNG preview of the first slide",
        "migration_report": "migration report: mapping, fit decisions, checks",
        "slide_mapping": "source-to-target slide mapping",
        "change_log": "change log",
        "result": "structured result with case_id and output_contract fields",
    },
}

TASK_MD = """# Synthetic case (self-check only)

Migrate `source_deck.pptx` into `target_template.pptx`: keep all slide text, speaker
notes and pictures; use the target master/layouts/theme; fit text with a 14pt minimum;
keep page numbers and the footer; at most 12 slides. Deliver the adapted PPTX, a PDF
render, PNG previews, the migration report and the slide mapping.
"""

LONG_BULLETS = [
    "Primary tumours showed a lactate gradient from the core to the adjacent stroma in every patient analysed, "
    "and the gradient was stable across independent tissue sections from the same resection specimen.",
    "CD8-positive T cells were excluded from high-lactate regions, whereas regulatory T cells were enriched in the same "
    "regions, suggesting that the metabolic niche shapes the immune composition rather than cell density alone.",
    "MCT1 inhibition with AZD3965 restored T-cell infiltration in the mouse model and reduced tumour growth by 41% "
    "relative to vehicle, with no change in animal weight over the 14-day treatment window.",
    "Spatial resolution of the metabolomics readout was 50 um, which limits single-cell attribution; multiplex imaging "
    "was therefore used to measure T-cell density in registered regions rather than in individual cells.",
    "Calibration standards were run on every slide and lactate concentrations are reported as fold changes relative to "
    "adjacent stroma, not as absolute concentrations, to avoid batch effects between imaging runs.",
    "The mouse experiment used a single syngeneic model and a fixed dosing schedule, so dose-response relationships "
    "and generalisability to other pancreatic cancer models remain to be established in future work.",
    "Potential confounding by hypoxia was assessed with a pimonidazole stain and the lactate gradient persisted in "
    "normoxic regions, arguing against hypoxia alone explaining the observed spatial pattern.",
    "Together these data support a model in which tumour-cell lactate export suppresses T-cell infiltration and "
    "identify MCT1 as a candidate target for combination immunotherapy in pancreatic cancer.",
]


def run(cmd: list[str], expect: int = 0) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != expect:
        print("CMD FAILED:", " ".join(cmd))
        print("EXIT:", r.returncode, "expected", expect)
        print(r.stdout[-4000:])
        print(r.stderr[-4000:])
        raise SystemExit(1)
    return r


def make_figure(path: Path):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (900, 520), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 0, 900, 46], fill=(47, 109, 179))
    dr.text((20, 14), "Figure 2 | Lactate signal across tumour regions (source deck)", fill=(255, 255, 255))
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


def make_source_deck(path: Path, fig: Path):
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    layouts = {l.name: l for l in prs.slide_layouts}

    def add(layout_name, title, bullets, notes, subtitle=None, picture=None):
        sl = prs.slides.add_slide(layouts[layout_name])
        sl.shapes.title.text = title
        if subtitle is not None:
            for ph in sl.placeholders:
                if ph.placeholder_format.idx == 1:
                    ph.text = subtitle
        elif bullets:
            body = None
            for ph in sl.placeholders:
                if ph.placeholder_format.idx == 1:
                    body = ph
            if body is not None:
                tf = body.text_frame
                tf.text = bullets[0]
                for b in bullets[1:]:
                    p = tf.add_paragraph()
                    p.text = b
        if picture is not None:
            sl.shapes.add_picture(str(picture), Inches(5.3), Inches(3.0), width=Inches(4.2))
        sl.notes_slide.notes_text_frame.text = notes

    add("Title Slide", "Lactate and T-cell exclusion in pancreatic cancer",
        [], "Lab meeting draft. Start with the clinical problem and the question of why T cells are excluded.",
        subtitle="Lab meeting draft — 2026")
    add("Title and Content", "Background: T-cell exclusion in pancreatic cancer",
        ["Pancreatic tumours are immunologically cold with few cytotoxic T cells.",
         "Metabolic signals that drive exclusion remain poorly defined.",
         "Lactate is abundant in the tumour microenvironment."],
        "Set up the gap: we know T cells are absent, but not which metabolic signal keeps them out. Transition to the spatial approach.")
    add("Title and Content", "Methods: spatial metabolomics workflow",
        ["MALDI mass spectrometry imaging at 50 um resolution.",
         "Multiplex immunofluorescence for CD8 and regulatory T cells in registered sections."],
        "Explain that spatial registration lets us compare metabolite gradients and immune composition in the same tissue section.")
    add("Title and Content", "Results: lactate is higher in the tumour core",
        ["Lactate concentration was 3.2-fold higher in the tumour core than in adjacent stroma.",
         "CD8+ T cells were 58% lower in high-lactate regions.",
         "MCT1 inhibition restored T-cell infiltration by 2.1-fold in mice."],
        "Walk from the gradient to the immune composition and then to the intervention. Flag that the rescue is preclinical.",
        picture=fig)
    add("Title and Content", "Conclusions",
        ["Lactate accumulation is associated with T-cell exclusion in pancreatic cancer.",
         "Blocking lactate transport can re-enable anti-tumour immunity in mice."],
        "Close on the two-part take-home: spatial association in patients and causal rescue in mice. Invite questions.")
    add("Title and Content", "Detailed results: spatial and immune readouts", LONG_BULLETS,
        "Use this backup slide only if asked for the full set of spatial and immune readouts; summarise the eight points in two sentences.")
    prs.save(str(path))


def tweak_theme(path: Path, major="Georgia", minor="Arial"):
    """Change theme fonts in a saved pptx so the target template is visually distinct."""
    tmp = path.with_suffix(".tmp.pptx")
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "ppt/theme/theme1.xml":
                import re as _re
                s = data.decode("utf-8")
                s = _re.sub(r'(<a:majorFont>.*?<a:latin\s+typeface=")[^"]*(")',
                            lambda m: m.group(1) + major + m.group(2), s, flags=_re.S)
                s = _re.sub(r'(<a:minorFont>.*?<a:latin\s+typeface=")[^"]*(")',
                            lambda m: m.group(1) + minor + m.group(2), s, flags=_re.S)
                data = s.encode("utf-8")
            zout.writestr(item, data)
    tmp.replace(path)


def make_template(path: Path):
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    prs.save(str(path))
    tweak_theme(path, major="Georgia", minor="Arial")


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
    make_figure(case_dir / "figures" / "fig2.png")
    make_template(case_dir / "target_template.pptx")
    make_source_deck(case_dir / "source_deck.pptx", case_dir / "figures" / "fig2.png")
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
    check("read_case: case_id", summary["case_id"] == "SELF-MIG-01", summary["case_id"])
    check("read_case: contract fields", len(summary["output_contract_fields"]) == 7,
          str([f["field"] for f in summary["output_contract_fields"]]))
    dc = summary.get("deck_constraints", {})
    check("read_case: constraints (template/source/min_pt/max_slides)",
          any("template" in k for k in dc) and any("source_deck" in k for k in dc)
          and any("min_pt" in k for k in dc) and any("max_slides" in k for k in dc),
          json.dumps({k: dc[k] for k in list(dc)[:8]}))
    check("read_case: suggested map covers contract",
          all(f["field"] in summary["suggested_contract_map"] for f in summary["output_contract_fields"]),
          json.dumps(summary["suggested_contract_map"]))
    run([py, S("extract_sources.py"), "--input", str(case_dir), "--work", str(work)])
    sources = json.loads((work / "sources.json").read_text(encoding="utf-8"))
    check("extract: source deck text extracted", any("source_deck.pptx" in k for k in sources["refs"]), "")

    # 3 inspect
    r = run([py, S("inspect_pptx.py"), "--input", str(case_dir), "--work", str(work)])
    tprof = json.loads((work / "template_profile.json").read_text(encoding="utf-8"))
    sprof = json.loads((work / "source_deck_profile.json").read_text(encoding="utf-8"))
    tfonts = tprof["masters"][0]["theme"]["fonts"]
    sfonts = sprof["masters"][0]["theme"]["fonts"]
    check("inspect: template 16:9 + new theme fonts",
          abs(tprof["size"]["width_in"] - 13.33) < 0.05 and tfonts.get("major") == "Georgia"
          and tfonts.get("minor") == "Arial", f"{tprof['size']} {tfonts}")
    check("inspect: source deck 6 slides + old theme",
          sprof["slide_count"] == 6 and sfonts.get("major") == "Calibri Light" or sfonts.get("major") == "Calibri",
          f"{sprof['slide_count']} {sfonts}")
    check("inspect: source notes + picture detected",
          all(s.get("notes") for s in sprof["slides"]) and
          any(sh["kind"] == "pic" for s in sprof["slides"] for sh in s["shapes"]),
          str([len(s.get("notes") or "") for s in sprof["slides"]]))
    tnames = [l["name"] for m in tprof["masters"] for l in m["layouts"]]
    check("inspect: template layouts", len(tnames) >= 8, str(tnames))

    # 4 plan
    r = run([py, S("plan_migration.py"), "--input", str(case_dir), "--work", str(work)])
    mplan = json.loads((work / "migration_plan.json").read_text(encoding="utf-8"))
    n_target = len(mplan["slides"])
    check("plan: all 6 source slides covered", len(mplan["source_coverage"]) == 6,
          str([c["source_slide"] for c in mplan["source_coverage"]]))
    check("plan: long slide split into continuations", n_target > 6, f"{n_target} target slides")
    check("plan: layouts from template", all(s["layout"] in tnames for s in mplan["slides"]),
          str(sorted({s["layout"] for s in mplan["slides"]})))
    check("plan: fonts fitted >= min_pt", all(s["fit"]["body_pt"] >= 14 and s["fit"]["title_pt"] >= 14
                                              for s in mplan["slides"]), "")
    check("plan: pictures mapped once", sum(len(s["pictures"]) for s in mplan["slides"]) == 1,
          str([p["file"] for s in mplan["slides"] for p in s["pictures"]]))
    check("plan: notes preserved on first chunks",
          all((not c["notes_preserved"]) or any(s["notes"] for s in mplan["slides"]
                                                if s["id"] in c["target_slides"]) for c in mplan["source_coverage"]), "")
    check("plan: mapping written", (work / "slide_mapping.json").exists(), "")

    # 5 migrate
    r = run([py, S("migrate_deck.py"), "--input", str(case_dir), "--work", str(work), "--out", str(out)])
    deck = out / "adapted.pptx"
    build = json.loads((work / "build_report.json").read_text(encoding="utf-8"))
    check("migrate: deck exists", deck.exists() and deck.stat().st_size > 10000, f"{deck.stat().st_size if deck.exists() else 0} bytes")
    check("migrate: python-pptx builder", build.get("builder") == "python-pptx", str(build.get("builder")))
    check("migrate: slide count == plan", build.get("slide_count") == n_target, f"{build.get('slide_count')} vs {n_target}")
    check("migrate: notes written on all slides", all(s["notes"] for s in build["slides"]), "")
    inherited_num = any(ph.get("type") == "sldNum" for m in tprof["masters"] for l in m["layouts"]
                        for ph in l.get("placeholders", []))
    check("migrate: page numbers present (textbox or inherited)",
          all(s["page_number"] for s in build["slides"]) or inherited_num,
          str([s["page_number"] for s in build["slides"]]))
    check("migrate: picture aspect preserved", any(s["pictures"] and s["pictures"][0]["aspect_preserved"]
                                                   for s in build["slides"]),
          str([p for s in build["slides"] for p in s["pictures"]]))
    sys.path.insert(0, str(SCRIPTS))
    import pptxlib
    dprof = pptxlib.inspect_pptx(deck)
    dfonts = dprof["masters"][0]["theme"]["fonts"]
    check("migrate: target theme inherited (Georgia/Arial)", dfonts == tfonts, json.dumps(dfonts))
    check("migrate: layouts from target template", all(s["layout_name"] in tnames for s in dprof["slides"]),
          str([s["layout_name"] for s in dprof["slides"]]))
    check("migrate: slide size == target", dprof["size"]["cx"] == tprof["size"]["cx"]
          and dprof["size"]["cy"] == tprof["size"]["cy"], f"{dprof['size']['width_in']}x{dprof['size']['height_in']}")

    # 6 render
    r = run([py, S("render_preview.py"), "--input", str(case_dir), "--work", str(work), "--out", str(out)])
    render = json.loads((work / "render_report.json").read_text(encoding="utf-8"))
    check("render: PDF pages == slides", render.get("pdf") and render.get("pdf_pages") == n_target,
          f"{render.get('pdf_pages')} vs {n_target}")
    check("render: PNG previews", len(render.get("pngs") or []) == n_target, str(len(render.get("pngs") or [])))

    # 7 validate
    r = run([py, S("validate_migration.py"), "--work", str(work), "--out", str(out), "--input", str(case_dir)])
    check("validate_migration: PASS", "RESULT: PASS" in r.stdout, r.stdout.strip().splitlines()[-1])

    # 8 finalize
    r = run([py, S("finalize.py"), "--input", str(case_dir), "--work", str(work), "--output", str(out)])
    check("finalize: delivered", "STATUS: ok" in r.stdout, r.stdout.strip().splitlines()[0])
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    check("finalize: result case_id", result["case_id"] == "SELF-MIG-01", result["case_id"])
    check("finalize: all contract fields mapped",
          all(result["output_contract"].get(f["field"]) for f in summary["output_contract_fields"]),
          json.dumps(result["output_contract"]))
    smap = json.loads((out / "slide_mapping.json").read_text(encoding="utf-8"))
    check("finalize: mapping covers 6 source slides", len(smap["source_slides"]) == 6,
          str(len(smap["source_slides"])))
    report = (out / "migration_report.md").read_text(encoding="utf-8")
    check("finalize: migration report has map + checks",
          "Source → target slide map" in report and "migration validation" in report, "")
    check("finalize: changes.md", (out / "changes.md").exists() and "Slide mapping" in (out / "changes.md").read_text(encoding="utf-8"), "")

    # 9 negative tests
    neg = base / "neg"
    neg.mkdir(parents=True)
    for name in ("template_profile.json", "source_deck_profile.json", "case_summary.json",
                 "build_report.json", "render_report.json"):
        if (work / name).exists():
            shutil.copy(work / name, neg / name)

    def plan_variant(name: str, mutate) -> Path:
        m = json.loads(json.dumps(mplan))
        mutate(m)
        p = neg / name
        p.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return p

    # M2: drop a source slide from coverage
    p = plan_variant("plan_missing_coverage.json", lambda m: m["source_coverage"].pop(2))
    r = run([py, S("validate_migration.py"), "--work", str(neg), "--out", str(out),
             "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: unmapped source slide rejected (M2)", "M2" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    # M2: drop a bullet from a target slide
    def drop_bullet(m):
        s = next(s for s in m["slides"] if s["bullets"])
        s["bullets"] = s["bullets"][1:]

    p = plan_variant("plan_drop_bullet.json", drop_bullet)
    r = run([py, S("validate_migration.py"), "--work", str(neg), "--out", str(out),
             "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: dropped paragraph rejected (M2)", "M2" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    # M1: layout not in template
    p = plan_variant("plan_bad_layout.json", lambda m: m["slides"][1].__setitem__("layout", "Old Fancy Layout"))
    r = run([py, S("validate_migration.py"), "--work", str(neg), "--out", str(out),
             "--plan", str(p), "--input", str(case_dir)], expect=1)
    check("neg: non-template layout rejected (M1)", "M1" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    # deck variants
    from pptx import Presentation
    from pptx.util import Pt

    # M5: stretched picture
    prs = Presentation(str(deck))
    for sl in prs.slides:
        for sh in sl.shapes:
            if sh.shape_type == 13 or sh.__class__.__name__ == "Picture":
                sh.width = int(sh.width * 1.6)
    stretched = neg / "deck_stretched.pptx"
    prs.save(str(stretched))
    r = run([py, S("validate_migration.py"), "--work", str(work), "--out", str(out),
             "--deck", str(stretched), "--input", str(case_dir)], expect=1)
    check("neg: stretched picture rejected (M5)", "M5" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    # M4: title font below 14pt
    prs = Presentation(str(deck))
    for sh in prs.slides[1].shapes:
        if sh.has_text_frame and sh.text_frame.text.strip():
            for p in sh.text_frame.paragraphs:
                for run_ in p.runs:
                    run_.font.size = Pt(10)
            break
    small = neg / "deck_small_font.pptx"
    prs.save(str(small))
    r = run([py, S("validate_migration.py"), "--work", str(work), "--out", str(out),
             "--deck", str(small), "--input", str(case_dir)], expect=1)
    check("neg: sub-minimum font rejected (M4)", "M4" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    # M6: remove page-number textboxes
    prs = Presentation(str(deck))
    for i, sl in enumerate(prs.slides, start=1):
        for sh in list(sl.shapes):
            if sh.has_text_frame and sh.text_frame.text.strip() == str(i):
                sp = sh._element
                sp.getparent().remove(sp)
    nopage = neg / "deck_no_pagenum.pptx"
    prs.save(str(nopage))
    r = run([py, S("validate_migration.py"), "--work", str(work), "--out", str(out),
             "--deck", str(nopage), "--input", str(case_dir)], expect=1)
    check("neg: missing page numbers rejected (M6)", "M6" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

    # M8: clear notes on a slide
    prs = Presentation(str(deck))
    prs.slides[1].notes_slide.notes_text_frame.text = ""
    nonotes = neg / "deck_no_notes.pptx"
    prs.save(str(nonotes))
    r = run([py, S("validate_migration.py"), "--work", str(work), "--out", str(out),
             "--deck", str(nonotes), "--input", str(case_dir)], expect=1)
    check("neg: missing notes rejected (M8)", "M8" in r.stdout, r.stdout.splitlines()[0] if r.stdout else "")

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
