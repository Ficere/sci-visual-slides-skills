#!/usr/bin/env python3
"""validate_plan.py — hard gate on work/deck_plan.json before building the deck.

E1 structure: case_id, title, audience, duration, slides[] (count within limit)
E2 template: every slide's layout exists in template_profile.json; title present
E3 evidence: every slide has >=1 evidence ref that resolves; quotes are verbatim;
             content bullets carry a source ref (title/outline/closing may omit)
E4 numbers: numeric tokens on slides must appear in cited evidence/quote/source
             (figure/table reference numbers and slide numbers are exempt)
E5 notes: every slide has speaker notes that are NOT a repeat of the slide text
E6 fit: title/body text fits the layout placeholder at >= min_pt (else split/shorten)
E7 coverage: title + problem + method + results + conclusion roles present
E8 visuals: referenced figure files exist and have a caption + source ref
W* slide density, duration sanity, limitations slide missing, distinct layouts

Exit 0 = PASS. Report: <work>/validation_report.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_sources import resolve_ref  # noqa: E402
import pptxlib  # noqa: E402

ROLE_SYNONYMS = {
    "question": "problem", "background": "problem", "motivation": "problem", "gap": "problem",
    "approach": "method", "methods": "method", "methodology": "method", "experiment": "method",
    "finding": "results", "result": "results", "key results": "results", "data": "results",
    "takeaway": "conclusion", "summary": "conclusion", "conclusions": "conclusion",
    "limits": "limitations", "limitation": "limitations", "caveats": "limitations",
    "outline": "outline", "agenda": "outline", "closing": "closing", "thanks": "closing",
    "title": "title", "cover": "title",
}
REQUIRED_ROLES = ["title", "problem", "method", "results", "conclusion"]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def norm_role(r: str) -> str:
    r = norm(r)
    return ROLE_SYNONYMS.get(r, r)


def num_candidates(raw: str) -> list[str]:
    s = raw.strip().replace("−", "-").replace("–", "-")
    cands = {s, s.replace(",", ""), s.replace(",", "").rstrip("%")}
    try:
        f = float(s.replace(",", "").rstrip("%"))
        cands.add(f"{f:g}")
    except Exception:
        pass
    return [c for c in cands if c]


def number_in_text(raw: str, text: str) -> bool:
    t = (text or "").replace(",", "").replace("−", "-").replace("–", "-")
    return any(c in t for c in num_candidates(raw))


NUM_RE = re.compile(r"(?<![\w./-])(\d[\d,]*(?:\.\d+)?%?)(?![\w])")
EXEMPT_PREFIX = re.compile(r"(figure|fig\.?|table|tab\.?|step|section|slide|eq\.?|equation|图|表|第)\s*$", re.I)


LEAK_RE = re.compile(
    r"(\[b\d{3,5}\]|\bself[-_ ]?check\b|\.(?:md|txt|json|pdf)#b\d+|\bTODO\b|\bTBD\b|\u25a1)",
    re.I,
)
BARE_HEADING_RE = re.compile(
    r"^(introduction|background|methods?|methodology|results?|discussion|conclusions?|limitations?|summary|overview|references|引言|背景|方法|结果|讨论|结论|局限)$",
    re.I,
)
UNIT_UM_RE = re.compile(r"\b\d+(?:\.\d+)?\s*um\b")

def slide_numbers(text: str) -> list[str]:
    out = []
    for m in NUM_RE.finditer(text or ""):
        prefix = (text[:m.start()])[-14:]
        if EXEMPT_PREFIX.search(prefix):
            continue
        out.append(m.group(1))
    return out


def layout_by_name(profile: dict, name: str | None) -> dict | None:
    if not name:
        return None
    for m in profile.get("masters", []):
        for l in m.get("layouts", []):
            if l["name"].strip().lower() == name.strip().lower():
                return l
    return None


def ph_geom(layout: dict | None, types: tuple[str, ...], fallback: tuple[float, float, float, float]) -> tuple:
    """Return (w,h) in EMU for the first placeholder matching types, else fallback (inches)."""
    if layout:
        for ph in layout.get("placeholders", []):
            if ph.get("type") in types and ph.get("w"):
                return ph["w"], ph["h"], ph.get("x"), ph.get("y")
    w, h, x, y = fallback
    return int(w * pptxlib.EMU_IN), int(h * pptxlib.EMU_IN), int(x * pptxlib.EMU_IN), int(y * pptxlib.EMU_IN)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--input", default="/input")
    ap.add_argument("--plan", default=None)
    a = ap.parse_args()
    work = Path(a.work)
    input_dir = Path(a.input)
    plan_path = Path(a.plan) if a.plan else work / "deck_plan.json"
    errors: list[str] = []
    warnings: list[str] = []
    if not plan_path.exists():
        print(f"ERROR: plan not found: {plan_path} (see reference/deck_plan_schema.md)")
        return 1
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    sources = json.loads((work / "sources.json").read_text(encoding="utf-8")) \
        if (work / "sources.json").exists() else {"files": [], "refs": {}}
    profile = json.loads((work / "template_profile.json").read_text(encoding="utf-8")) \
        if (work / "template_profile.json").exists() else {}
    summary = json.loads((work / "case_summary.json").read_text(encoding="utf-8")) \
        if (work / "case_summary.json").exists() else {}
    if not profile:
        errors.append("template_profile.json missing — run inspect_template.py first")

    slides = plan.get("slides") or []
    if not plan.get("case_id"):
        errors.append("E1 missing case_id")
    if not plan.get("title"):
        errors.append("E1 missing deck title")
    if len(slides) < 3:
        errors.append(f"E1 too few slides ({len(slides)}); a talk needs at least title + content + conclusion")
    if not plan.get("audience"):
        warnings.append("E1 plan.audience missing (audience adaptation is part of the task)")
    if not plan.get("duration_min"):
        warnings.append("E1 plan.duration_min missing")

    # slide-count limit: plan > case constraints > task.md
    dc = summary.get("deck_constraints") or {}
    limits = []
    if plan.get("slide_count_max"):
        limits.append(int(plan["slide_count_max"]))
    for k, v in dc.items():
        if "max_slides" in k or k.endswith("slide_limit") or k.endswith("slides_max") or k.endswith("slide_count"):
            try:
                limits.append(int(v))
            except Exception:
                pass
    max_slides = min(limits) if limits else None
    if max_slides is not None and len(slides) > max_slides:
        errors.append(f"E1 slide count {len(slides)} exceeds limit {max_slides}")
    if plan.get("duration_min"):
        try:
            if len(slides) > float(plan["duration_min"]) * 2.5 + 1:
                warnings.append(f"W {len(slides)} slides for {plan['duration_min']} min is dense (>2.5 slides/min)")
        except Exception:
            pass

    title_start = float(plan.get("title_pt") or 32)
    body_start = float(plan.get("body_pt") or 20)
    min_pt = float(plan.get("min_pt") or 12)
    title_ph = ("title", "ctrTitle")
    body_ph = ("body", "obj", "pic", "chart", "tbl", "dt")
    roles_seen: set[str] = set()
    layouts_used: set[str] = set()
    bullet_total = 0

    for i, s in enumerate(slides, start=1):
        sid = s.get("id") or f"s{i}"
        role = norm_role(s.get("role") or "")
        roles_seen.add(role)
        title = s.get("title") or ""
        if not title:
            errors.append(f"E2 slide {sid}: missing title (one-sentence claim)")
        layout = layout_by_name(profile, s.get("layout"))
        if profile and s.get("layout") and layout is None:
            errors.append(f"E2 slide {sid}: layout {s.get('layout')!r} not in template "
                          f"(available: {sorted(profile.get('layout_names', {}).values())})")
        if layout is not None:
            layouts_used.add(layout["name"])
        # evidence
        ev = s.get("evidence") or []
        if not ev:
            errors.append(f"E3 slide {sid}: no evidence refs (each slide needs >=1 source anchor)")
        ev_texts = []
        for j, e in enumerate(ev):
            if isinstance(e, str):
                e = {"ref": e}
            ref = e.get("ref")
            if not ref:
                errors.append(f"E3 slide {sid}: evidence[{j}] has no ref")
                continue
            text = resolve_ref(sources, ref)
            if text is None:
                errors.append(f"E3 slide {sid}: evidence ref does not resolve: {ref!r}")
                continue
            if e.get("quote") and norm(e["quote"]) not in norm(text):
                errors.append(f"E3 slide {sid}: evidence quote not verbatim in {ref}: {e['quote'][:70]!r}")
            ev_texts.append(text)
        # bullets
        bullets = s.get("bullets") or []
        bullet_texts = []
        bullet_src_texts = []
        for j, b in enumerate(bullets):
            if isinstance(b, str):
                b = {"text": b}
            bt = b.get("text") or ""
            bullet_texts.append(bt)
            if b.get("source"):
                text = resolve_ref(sources, b["source"])
                if text is None:
                    errors.append(f"E3 slide {sid}: bullet[{j}] source does not resolve: {b['source']!r}")
                else:
                    if b.get("quote") and norm(b["quote"]) not in norm(text):
                        errors.append(f"E3 slide {sid}: bullet[{j}] quote not verbatim in {b['source']}: "
                                      f"{b['quote'][:70]!r}")
                    bullet_src_texts.append(text)
            elif role in ("problem", "method", "results", "limitations", "conclusion", "result", "finding"):
                errors.append(f"E3 slide {sid}: bullet[{j}] has no source ref (traceability required)")
        bullet_total += len(bullets)
        if len(bullets) > 6:
            warnings.append(f"W slide {sid}: {len(bullets)} bullets (>6 is dense)")
        # numbers (including native table cells if present)
        tbl_spec = s.get("table") if isinstance(s.get("table"), dict) else None
        tbl_texts = []
        if tbl_spec:
            if tbl_spec.get("source_ref"):
                t_ref = resolve_ref(sources, tbl_spec["source_ref"])
                if t_ref is None:
                    errors.append(f"E8 slide {sid}: table.source_ref does not resolve: {tbl_spec['source_ref']!r}")
                else:
                    bullet_src_texts.append(t_ref)
            for h in tbl_spec.get("headers") or []:
                tbl_texts.append(str(h))
            for row in tbl_spec.get("rows") or []:
                tbl_texts.extend(str(c) for c in row)
        slide_text = title + "\n" + "\n".join(bullet_texts) + ("\n" + "\n".join(tbl_texts) if tbl_texts else "")
        all_texts = ev_texts + bullet_src_texts
        for n in slide_numbers(slide_text):
            if not any(number_in_text(n, t) for t in all_texts):
                errors.append(f"E4 slide {sid}: number {n!r} on the slide is not in any cited evidence/source")
        for num in s.get("numbers") or []:
            ref = num.get("ref")
            if ref:
                text = resolve_ref(sources, ref)
                if text is None:
                    errors.append(f"E4 slide {sid}: numbers ref does not resolve: {ref!r}")
                elif not number_in_text(str(num.get("value")), text):
                    errors.append(f"E4 slide {sid}: number {num.get('value')!r} not in {ref}")
        # notes
        notes = (s.get("notes") or "").strip()
        if len(notes) < 25:
            errors.append(f"E5 slide {sid}: speaker notes missing/too short ({len(notes)} chars)")
        else:
            slide_words = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", slide_text.lower()))
            note_words = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", notes.lower()))
            if slide_words:
                cover = len(slide_words & note_words) / len(slide_words)
                if cover > 0.85:
                    errors.append(f"E5 slide {sid}: speaker notes repeat the slide text "
                                  f"(word overlap {cover:.0%}); notes must add transitions/evidence/backup")
        # fit
        lname = s.get("layout") or (layout["name"] if layout else "")
        tbox = ph_geom(layout, title_ph, (11.3, 1.1, 0.6, 0.3))
        bbox = ph_geom(layout, body_ph, (11.3, 4.6, 0.6, 1.7))
        if title:
            tf = pptxlib.fit_title(title, tbox[0], tbox[1], start_pt=title_start, min_pt=max(16, min_pt))
            if not tf["fits"]:
                errors.append(f"E6 slide {sid}: title does not fit at {tf['pt']}pt "
                              f"(needs {tf['height_pt']}pt > {tf['available_pt']}pt); shorten the claim")
        if bullet_texts:
            bf = pptxlib.fit_paragraphs(bullet_texts, bbox[0], bbox[1], start_pt=body_start, min_pt=min_pt)
            if not bf["fits"]:
                errors.append(f"E6 slide {sid}: body does not fit at {bf['pt']}pt "
                              f"(needs {bf['height_pt']}pt > {bf['available_pt']}pt); split the slide or shorten bullets")
        # visuals
        for j, vis in enumerate(s.get("visuals") or []):
            f = vis.get("file")
            if not f:
                errors.append(f"E8 slide {sid}: visual[{j}] has no file")
                continue
            p = input_dir / f
            pw = work / f
            if not p.exists() and not pw.exists() and not Path(f).exists():
                errors.append(f"E8 slide {sid}: visual file not found: {f}")
            if not vis.get("caption"):
                warnings.append(f"W slide {sid}: visual[{j}] has no caption (figure number/citation)")
            if vis.get("source_ref"):
                if resolve_ref(sources, vis["source_ref"]) is None:
                    errors.append(f"E8 slide {sid}: visual[{j}] source_ref does not resolve: {vis['source_ref']!r}")

        # E9 internal-marker leakage + academic quality hygiene
        visible_chunks = [
            ("title", title),
            ("subtitle", s.get("subtitle") or ""),
            ("callout", s.get("callout") or ""),
            ("citation", s.get("citation") or ""),
        ]
        for bi, bt in enumerate(bullet_texts):
            visible_chunks.append((f"bullet[{bi}]", bt))
        for vi, vis in enumerate(s.get("visuals") or []):
            visible_chunks.append((f"visual[{vi}].caption", vis.get("caption") or ""))
        if tbl_spec:
            visible_chunks.append(("table.caption", tbl_spec.get("caption") or ""))
            for hi, htxt in enumerate(tbl_spec.get("headers") or []):
                visible_chunks.append((f"table.header[{hi}]", str(htxt)))
            for ri, row in enumerate(tbl_spec.get("rows") or []):
                visible_chunks.append((f"table.row[{ri}]", " ".join(str(c) for c in row)))
        for fld, txt_val in visible_chunks:
            if not txt_val:
                continue
            lm = LEAK_RE.search(txt_val)
            if lm:
                errors.append(f"E9 slide {sid}: internal marker/placeholder {lm.group(0)!r} leaked in {fld}")
            if UNIT_UM_RE.search(txt_val):
                warnings.append(f"W slide {sid}: ASCII 'um' unit in {fld} — use proper 'µm'")
        if role not in ("title", "outline", "closing"):
            if BARE_HEADING_RE.match((title or "").strip()):
                warnings.append(f"W slide {sid}: title {title!r} is a bare section heading, not a slide-level claim")
            if bullet_texts:
                tw = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", (title or "").lower()))
                b0w = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]+", bullet_texts[0].lower()))
                if len(tw) >= 4 and len(tw & b0w) / len(tw) > 0.78:
                    warnings.append(f"W slide {sid}: bullet[0] largely repeats the slide title; make bullet add new evidence")

    # E9 deck-level footer check
    if plan.get("footer_text"):
        lm = LEAK_RE.search(str(plan.get("footer_text")))
        if lm:
            errors.append(f"E9 footer_text: internal marker/placeholder {lm.group(0)!r} leaked in footer")

    # coverage
    missing_roles = [r for r in REQUIRED_ROLES if r not in roles_seen]
    if missing_roles:
        errors.append(f"E7 narrative roles missing from slides: {missing_roles} (roles present: {sorted(roles_seen)})")
    if "limitations" not in roles_seen:
        warnings.append("W no slide with role=limitations (paper limitations/conditions should be stated)")
    if len(layouts_used) < 2 and len(slides) >= 3:
        warnings.append("W only one template layout used across the deck")
    if plan.get("narrative"):
        for k in ("problem", "method", "results", "takeaway"):
            if not plan["narrative"].get(k):
                warnings.append(f"W plan.narrative.{k} missing (narrative backbone)")

    report = {"status": "PASS" if not errors else "FAIL", "errors": errors, "warnings": warnings,
              "counts": {"slides": len(slides), "max_slides": max_slides,
                         "bullets": bullet_total, "layouts_used": sorted(layouts_used),
                         "roles": sorted(roles_seen)},
              "fits": {"title_start_pt": title_start, "body_start_pt": body_start, "min_pt": min_pt}}
    (work / "validation_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                 encoding="utf-8")
    for e in errors:
        print("ERROR:", e)
    for w in warnings:
        print("WARN:", w)
    print(f"RESULT: {report['status']} ({len(errors)} errors, {len(warnings)} warnings, "
          f"{len(slides)} slides, {bullet_total} bullets)")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
