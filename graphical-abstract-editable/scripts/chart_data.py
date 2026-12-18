#!/usr/bin/env python3
"""chart_data.py — compute chart values from the REAL source data files.

For every chart in work/graphical_abstract.json:
  {id, type: bar|line|dot, data_file, x: "<column>", y: "<column>",
   series: "<column>"|null, aggregate: mean|sum|median|min|max|count|first,
   error: sd|sem|none, sort: value|x|none, unit}
Reads the data file (CSV/TSV/JSON) from the input directory and writes
<work>/chart_values.json with the computed labels/values/errors plus the exact
aggregation metadata (n rows per group). The renderer and validator only use
these computed numbers, so no value on the figure can come from thin air.

Exit code 2 if a chart cannot be computed from its data file.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path


def read_rows(path: Path) -> list[dict]:
    ext = path.suffix.lower()
    text = path.read_text(encoding="utf-8", errors="replace")
    if ext in (".csv", ".tsv"):
        delim = "\t" if ext == ".tsv" else ","
        rows = list(csv.reader(text.splitlines(), delimiter=delim))
        rows = [r for r in rows if any(c.strip() for c in r)]
        if not rows:
            return []
        header = [c.strip() for c in rows[0]]
        return [{header[i]: (r[i].strip() if i < len(r) else "") for i in range(len(header))}
                for r in rows[1:]]
    if ext == ".json":
        d = json.loads(text)
        if isinstance(d, dict):
            for k in ("data", "rows", "records", "items", "values", "table"):
                if isinstance(d.get(k), list):
                    d = d[k]
                    break
        if isinstance(d, list) and d and isinstance(d[0], dict):
            return [{k: ("" if v is None else str(v)) for k, v in r.items()} for r in d]
    raise ValueError(f"unsupported data file for charts: {path.name}")


def to_float(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if s.endswith("%"):
        s = s[:-1]
    return float(s)


def aggregate(vals: list[float], how: str) -> float:
    how = (how or "mean").lower()
    if how == "mean":
        return sum(vals) / len(vals)
    if how == "sum":
        return sum(vals)
    if how == "median":
        return statistics.median(vals)
    if how == "min":
        return min(vals)
    if how == "max":
        return max(vals)
    if how == "count":
        return float(len(vals))
    if how == "first":
        return vals[0]
    raise ValueError(f"unknown aggregate: {how}")


def spread(vals: list[float], how: str) -> float | None:
    how = (how or "none").lower()
    if how in ("none", "", "null") or len(vals) < 2:
        return None
    if how == "sd":
        return statistics.stdev(vals)
    if how == "sem":
        return statistics.stdev(vals) / math.sqrt(len(vals))
    if how == "minmax":
        return None
    raise ValueError(f"unknown error: {how}")


def compute_chart(chart: dict, input_dir: Path) -> dict:
    df = chart.get("data_file")
    if not df:
        raise ValueError(f"chart {chart.get('id')}: missing data_file")
    p = input_dir / df
    if not p.exists():
        # allow case-relative or work-relative paths
        alt = Path(df)
        if alt.exists():
            p = alt
        else:
            raise FileNotFoundError(f"chart {chart.get('id')}: data_file not found: {df}")
    rows = read_rows(p)
    if not rows:
        raise ValueError(f"chart {chart.get('id')}: data file has no rows: {df}")
    cols = list(rows[0].keys())
    xcol = chart.get("x")
    ycol = chart.get("y")
    if xcol not in cols:
        raise ValueError(f"chart {chart.get('id')}: x column '{xcol}' not in {cols}")
    if ycol not in cols:
        raise ValueError(f"chart {chart.get('id')}: y column '{ycol}' not in {cols}")
    scol = chart.get("series")
    if scol and scol not in cols:
        raise ValueError(f"chart {chart.get('id')}: series column '{scol}' not in {cols}")
    agg = chart.get("aggregate") or "mean"
    err = chart.get("error") or "none"

    groups: dict[tuple, list[float]] = {}
    order: list[tuple] = []
    skipped = 0
    for r in rows:
        try:
            y = to_float(r.get(ycol, ""))
        except Exception:
            skipped += 1
            continue
        if not math.isfinite(y):
            skipped += 1
            continue
        key = (str(r.get(scol, "")), str(r.get(xcol, ""))) if scol else ("", str(r.get(xcol, "")))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(y)
    if not groups:
        raise ValueError(f"chart {chart.get('id')}: no numeric values in column '{ycol}'")

    labels = [k[1] for k in order]
    values = [aggregate(groups[k], agg) for k in order]
    errors = [spread(groups[k], err) for k in order] if err != "none" else [None] * len(order)
    series = [k[0] for k in order] if scol else None

    sort = chart.get("sort") or "none"
    idx = list(range(len(labels)))
    if sort == "value":
        idx.sort(key=lambda i: (-values[i], i))
    elif sort == "x":
        def xkey(i):
            try:
                return (0, float(labels[i]), labels[i])
            except Exception:
                return (1, 0.0, labels[i])
        idx.sort(key=xkey)
    labels = [labels[i] for i in idx]
    values = [values[i] for i in idx]
    errors = [errors[i] for i in idx]
    if series:
        series = [series[i] for i in idx]

    out = {
        "chart_id": chart.get("id"),
        "type": chart.get("type") or "bar",
        "data_file": df,
        "x": xcol, "y": ycol, "series": scol,
        "aggregate": agg, "error": err,
        "unit": chart.get("unit") or "",
        "labels": labels, "values": values,
        "errors": errors if err != "none" else None,
        "series_values": series,
        "n_groups": len(labels),
        "n_rows_used": sum(len(groups[k]) for k in order),
        "n_rows_skipped": skipped,
        "n_per_group": [len(groups[k]) for k in order],
        "y_min": min(values), "y_max": max(values),
        "source_ref": f"{df}#table",
    }
    # compare with declared values when the model carries them
    declared = chart.get("values")
    if isinstance(declared, list) and declared:
        try:
            dv = {str(v.get("label")): float(v.get("value")) for v in declared}
            ok = all(abs(dv.get(l, float("nan")) - v) <= max(1e-6, 1e-4 * abs(v))
                     for l, v in zip(labels, values))
            out["declared_values_match"] = bool(ok)
            if not ok:
                out["declared_values_ignored"] = True
        except Exception:
            out["declared_values_match"] = False
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", required=True)
    ap.add_argument("--model", default=None, help="default: <work>/graphical_abstract.json")
    a = ap.parse_args()
    work = Path(a.work)
    input_dir = Path(a.input)
    model_path = Path(a.model) if a.model else work / "graphical_abstract.json"
    if not model_path.exists():
        print(f"ERROR: model not found: {model_path} (write it first; see reference/model_schema.md)")
        return 2
    model = json.loads(model_path.read_text(encoding="utf-8"))
    charts = model.get("charts") or []
    values: dict = {}
    failed = 0
    for ch in charts:
        cid = ch.get("id") or f"chart{len(values) + 1}"
        ch["id"] = cid
        try:
            values[cid] = compute_chart(ch, input_dir)
        except Exception as exc:
            failed += 1
            print(f"ERROR chart {cid}: {exc}")
    (work / "chart_values.json").write_text(json.dumps(values, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    for cid, v in values.items():
        print(f"CHART {cid}: {v['n_groups']} groups from {v['data_file']} "
              f"({v['x']} x {v['y']}, agg={v['aggregate']}, err={v['error']}, n_rows={v['n_rows_used']})")
        for l, val, e in zip(v["labels"], v["values"], v["errors"] or [None] * len(v["labels"])):
            print(f"   {l}: {val:.4g}{(' ± ' + format(e, '.3g')) if e is not None else ''} {v['unit']}")
    if failed:
        print(f"RESULT: FAIL ({failed} chart(s) could not be computed)")
        return 2
    print(f"RESULT: OK ({len(values)} chart(s) computed from source data)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
