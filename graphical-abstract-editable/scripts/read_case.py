#!/usr/bin/env python3
"""read_case.py — inspect /input for a graphical-abstract case.

Writes <work>/case_summary.json with:
  case_id, task.md text, output_contract fields (raw + flattened), constraints,
  materials inventory (path, bytes, sha256), and a suggested contract -> file map.
Also writes <work>/task.md copy for quick reading.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

TEXT_EXT = {".md", ".txt", ".csv", ".tsv", ".json", ".yaml", ".yml", ".xml", ".html", ".tex"}
DOC_EXT = {".pdf", ".docx", ".doc", ".pptx", ".xlsx", ".xls"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg", ".webp", ".gif", ".bmp"}


def find_input_dir(arg: str | None = None) -> Path:
    cands = [arg] if arg else ["/input", "input"]
    for c in cands:
        p = Path(c)
        if p.exists():
            return p
    raise SystemExit("ERROR: input directory not found (looked for /input or ./input)")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_case(input_dir: Path) -> tuple[dict, Path | None]:
    """Find the case json: prefer case.json, else any *.json with case-like keys."""
    preferred = [input_dir / "case.json"]
    others = sorted(input_dir.rglob("*.json"))
    for p in preferred + others:
        if not p.exists() or p.name in ("resources.json", "manifest.json"):
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if isinstance(d, dict) and any(k in d for k in (
                "case_id", "caseId", "output_contract", "task", "objective", "materials")):
            return d, p
    return {}, None


def case_id_of(case: dict, input_dir: Path) -> str:
    for k in ("case_id", "caseId", "id", "case_name", "name"):
        v = case.get(k)
        if isinstance(v, (str, int)) and str(v).strip():
            return str(v)
    return input_dir.name or "unknown-case"


def flatten_contract(contract) -> list[dict]:
    """output_contract may be dict{field: desc}, list[str], or list[{name, ...}]."""
    out: list[dict] = []
    if isinstance(contract, dict):
        for k, v in contract.items():
            out.append({"field": str(k), "spec": v})
    elif isinstance(contract, list):
        for i, v in enumerate(contract):
            if isinstance(v, str):
                out.append({"field": v, "spec": None})
            elif isinstance(v, dict):
                name = v.get("field") or v.get("name") or v.get("key") or v.get("path") or f"item_{i}"
                out.append({"field": str(name), "spec": v})
    return out


def walk_materials(input_dir: Path) -> list[dict]:
    items = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(input_dir))
        ext = p.suffix.lower()
        kind = ("text" if ext in TEXT_EXT else "document" if ext in DOC_EXT
                else "image" if ext in IMG_EXT else "other")
        items.append({"path": rel, "bytes": p.stat().st_size, "kind": kind,
                      "sha256": sha256_file(p) if p.stat().st_size <= 64 * 1024 * 1024 else None})
    return items


def collect_constraints(case: dict) -> dict:
    """Pick out likely layout/size constraints without assuming one schema."""
    cons: dict = {}
    keys = ("constraints", "layout", "canvas", "output_constraints", "requirements",
            "format", "spec", "limits")
    for k in keys:
        if isinstance(case.get(k), dict):
            cons[k] = case[k]
    # shallow scan for size/orientation/slide hints anywhere
    flat = json.dumps(case, ensure_ascii=False)
    for pat, name in ((r'"?width"?\s*[:=]\s*(\d{2,5})', "width"),
                      (r'"?height"?\s*[:=]\s*(\d{2,5})', "height"),
                      (r'"?orientation"?\s*[:=]\s*"([a-z]+)"', "orientation")):
        m = re.search(pat, flat)
        if m:
            cons.setdefault("scan", {})[name] = m.group(1)
    return cons


def suggest_contract_map(fields: list[dict]) -> dict:
    """Suggest contract field -> produced relative file, by keyword heuristics."""
    rules = [
        (("source_map", "sources", "provenance", "evidence", "trace"), "source_map.json"),
        (("change", "edit_log", "log", "version", "record"), "edit_log.md"),
        (("result", "manifest"), "result.json"),
        (("report", "summary", "readme"), "edit_log.md"),
        (("svg", "editable", "source", "diagram", "figure"), "graphical_abstract.svg"),
        (("png", "preview", "raster"), "graphical_abstract.png"),
        (("pdf", "export", "print"), "graphical_abstract.pdf"),
    ]
    m = {}
    for f in fields:
        name = f["field"].lower()
        spec = json.dumps(f.get("spec"), ensure_ascii=False).lower() if f.get("spec") else ""
        text = name + " " + spec
        if name.endswith((".svg", ".png", ".pdf", ".json", ".md")):
            m[f["field"]] = f["field"]
            continue
        for keys, target in rules:
            if any(k in text for k in keys):
                m[f["field"]] = target
                break
    return m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=None)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    input_dir = find_input_dir(a.input)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    case, case_path = load_case(input_dir)
    task_md = input_dir / "task.md"
    task_text = task_md.read_text(encoding="utf-8", errors="replace") if task_md.exists() else ""
    if task_text:
        (work / "task.md").write_text(task_text, encoding="utf-8")
    contract_raw = None
    for k in ("output_contract", "outputContract", "contract", "deliverables"):
        if k in case:
            contract_raw = case[k]
            break
    fields = flatten_contract(contract_raw)
    cid = case_id_of(case, input_dir)
    summary = {
        "case_id": cid,
        "case_json": str(case_path) if case_path else None,
        "input_dir": str(input_dir),
        "task_md": task_text,
        "task_chars": len(task_text),
        "output_contract_raw": contract_raw,
        "output_contract_fields": fields,
        "suggested_contract_map": suggest_contract_map(fields),
        "constraints": collect_constraints(case),
        "materials": walk_materials(input_dir),
        "case_keys": sorted(case.keys()),
        "case": case,
    }
    (work / "case_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    print("CASE_ID:", cid)
    print("CASE_JSON:", case_path)
    print("TASK_CHARS:", len(task_text))
    print("CONTRACT_FIELDS:", ", ".join(f["field"] for f in fields) or "(none declared)")
    if summary["suggested_contract_map"]:
        print("SUGGESTED_MAP:", json.dumps(summary["suggested_contract_map"], ensure_ascii=False))
    print("MATERIALS:")
    for m in summary["materials"]:
        print(f"  - {m['path']}  ({m['bytes']} bytes, {m['kind']})")
    print("NEXT: python3 scripts/extract_sources.py --input <input> --work <work>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
