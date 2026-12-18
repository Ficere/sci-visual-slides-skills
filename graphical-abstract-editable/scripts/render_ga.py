#!/usr/bin/env python3
"""render_ga.py — deterministic single-page graphical abstract renderer.

Reads:
  <work>/graphical_abstract.json   content model (agent-authored, see reference/model_schema.md)
  <work>/chart_values.json         computed from real data files by chart_data.py
  <work>/case_summary.json         (optional) canvas constraints
Writes:
  <out>/<basename>.svg  editable layered SVG (live text, data-ref on elements)
  <out>/<basename>.png  Pillow render (or external rasteriser)
  <out>/<basename>.pdf  vector when a converter exists, else raster fallback
  <work>/layout_report.json   panel/element geometry, counts, overflow flags
  <work>/render_report.json   export routes + checks

The layout is a 4-role narrative (question -> method -> diagram -> results ->
conclusion) laid out as panels; it is deterministic: same inputs -> same SVG.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gfxlib as G  # noqa: E402

ROLE_COLORS = {
    "question": "#2F6DB3",
    "method": "#3C8C5A",
    "diagram": "#7A5AA6",
    "results": "#C8641E",
    "conclusion": "#1F7A7A",
    "generic": "#4A5568",
}
ROLE_TITLES = {
    "question": "1 · Research question",
    "method": "2 · Approach",
    "diagram": "Mechanism / entities",
    "results": "3 · Key results",
    "conclusion": "4 · Conclusion",
}
ROLE_WEIGHTS = {"question": 0.21, "method": 0.26, "diagram": 0.25,
                "results": 0.33, "conclusion": 0.21, "generic": 0.22}
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442", "#666666"]
PATTERNS = ["solid", "hatch", "dots", "cross", "diag", "solid", "hatch", "dots"]
ROLE_ORDER = ["question", "method", "diagram", "results", "conclusion"]


def tint(hex_color: str, amount: float = 0.90) -> str:
    c = hex_color.lstrip("#")
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    r = int(r + (255 - r) * amount)
    g = int(g + (255 - g) * amount)
    b = int(b + (255 - b) * amount)
    return f"#{r:02X}{g:02X}{b:02X}"


def ref_tag(ref: str | None) -> str:
    if not ref:
        return ""
    return "[" + ref.split("#")[-1] + "]"


def fmt_value(v: float) -> str:
    if v is None:
        return ""
    av = abs(v)
    if av >= 1000:
        return f"{v:,.0f}"
    if av >= 100:
        return f"{v:.1f}".rstrip("0").rstrip(".")
    if av >= 1:
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return f"{v:.3g}"


class Builder:
    def __init__(self, model: dict, chart_values: dict, summary: dict | None):
        self.model = model
        self.chart_values = chart_values
        self.summary = summary or {}
        cons = self.model.get("canvas") or {}
        self.W = int(cons.get("width") or 1600)
        self.H = int(cons.get("height") or 1000)
        self.landscape = self.W >= self.H * 1.05
        self.M = 40
        self.report = {"panels": [], "elements": {}, "overflow": [], "warnings": []}
        self.scene = G.Scene(self.W, self.H, background="#FFFFFF",
                             title=self.model.get("title") or "Graphical abstract",
                             desc=self.model.get("desc") or
                             "Editable single-page graphical abstract. Text is live; layers are named; data-ref maps elements to sources.",
                             meta={"case_id": self.model.get("case_id"),
                                   "generator": "render_ga.py",
                                   "canvas": {"width": self.W, "height": self.H},
                                   "sources": self.model.get("sources", [])})
        self.layers = {
            "bg": self.scene.layer("layer-background"),
            "panels": self.scene.layer("layer-panels"),
            "entities": self.scene.layer("layer-entities"),
            "relations": self.scene.layer("layer-relations"),
            "charts": self.scene.layer("layer-charts"),
            "labels": self.scene.layer("layer-labels"),
            "legend": self.scene.layer("layer-legend"),
            "caption": self.scene.layer("layer-caption"),
        }
        self.panel_rects: dict[str, tuple] = {}

    # -- header -----------------------------------------------------------
    def header(self):
        m = self.model
        L = self.layers["labels"]
        title = m.get("title") or "Graphical abstract"
        size = 40
        while G.estimate_width(title, size, bold=True) > self.W - 2 * self.M and size > 26:
            size -= 2
        L.add({"kind": "text", "x": self.M, "y": 30, "lines": [title], "size": size,
               "weight": "bold", "color": "#111827", "id": "ga-title", "ref": m.get("title_source")})
        y = 30 + size * 1.3
        sub = m.get("subtitle")
        if sub:
            lines = G.wrap_text(sub, 19, self.W - 2 * self.M)
            L.add({"kind": "text", "x": self.M, "y": y, "lines": lines[:2], "size": 19,
                   "color": "#4B5563", "id": "ga-subtitle"})
            y += len(lines[:2]) * 19 * 1.3
        L.add({"kind": "line", "x1": self.M, "y1": y + 6, "x2": self.W - self.M, "y2": y + 6,
               "color": "#CBD5E1", "width": 1.5, "id": "header-rule"})
        return y + 18

    # -- panels -----------------------------------------------------------
    def panel_list(self):
        panels = self.model.get("panels")
        if panels:
            out = []
            for p in panels:
                p = dict(p)
                p.setdefault("id", f"p{len(out) + 1}")
                p.setdefault("role", "generic")
                p.setdefault("title", ROLE_TITLES.get(p["role"], p["role"].title()))
                p.setdefault("weight", ROLE_WEIGHTS.get(p["role"], 0.22))
                out.append(p)
            return out
        narr = self.model.get("narrative", {})
        out = []
        if narr.get("question"):
            out.append({"id": "p1", "role": "question", "title": ROLE_TITLES["question"],
                        "weight": ROLE_WEIGHTS["question"]})
        if narr.get("methods"):
            out.append({"id": "p2", "role": "method", "title": ROLE_TITLES["method"],
                        "weight": ROLE_WEIGHTS["method"]})
        if self.model.get("entities") or self.model.get("relations"):
            out.append({"id": "p3", "role": "diagram", "title": ROLE_TITLES["diagram"],
                        "weight": ROLE_WEIGHTS["diagram"]})
        if self.model.get("charts") or narr.get("results"):
            out.append({"id": "p4", "role": "results", "title": ROLE_TITLES["results"],
                        "weight": ROLE_WEIGHTS["results"]})
        if narr.get("conclusion"):
            out.append({"id": "p5", "role": "conclusion", "title": ROLE_TITLES["conclusion"],
                        "weight": ROLE_WEIGHTS["conclusion"]})
        return out

    def geometry(self, panels, top):
        bottom = self.H - 98
        gap = 16
        rects = []
        if self.landscape:
            total_w = self.W - 2 * self.M - gap * (len(panels) - 1)
            wsum = sum(p["weight"] for p in panels) or 1.0
            x = self.M
            for p in panels:
                w = total_w * p["weight"] / wsum
                rects.append((x, top, w, bottom - top))
                x += w + gap
        else:
            total_h = bottom - top - gap * (len(panels) - 1)
            wsum = sum(p["weight"] for p in panels) or 1.0
            y = top
            for p in panels:
                h = total_h * p["weight"] / wsum
                rects.append((self.M, y, self.W - 2 * self.M, h))
                y += h + gap
        return rects

    def build(self):
        top = self.header()
        panels = self.panel_list()
        rects = self.geometry(panels, top)
        for p, (x, y, w, h) in zip(panels, rects):
            self.panel_rects[p["id"]] = (x, y, w, h)
            self.report["panels"].append({"id": p["id"], "role": p["role"],
                                          "title": p.get("title"), "x": round(x, 1), "y": round(y, 1),
                                          "w": round(w, 1), "h": round(h, 1)})
            self.draw_panel(p, x, y, w, h)
        self.legend()
        self.caption()
        return self.scene

    def draw_panel(self, p: dict, x: float, y: float, w: float, h: float):
        role = p.get("role", "generic")
        color = p.get("color") or ROLE_COLORS.get(role, ROLE_COLORS["generic"])
        self.layers["panels"].add({"kind": "rect", "x": x, "y": y, "w": w, "h": h, "rx": 14,
                                   "fill": tint(color, 0.92), "stroke": color, "stroke_width": 2,
                                   "id": f"panel-{p['id']}", "ref": p.get("source")})
        band_h = 40
        self.layers["panels"].add({"kind": "rect", "x": x, "y": y, "w": w, "h": band_h, "rx": 14,
                                   "fill": color, "stroke": color, "stroke_width": 1,
                                   "id": f"panel-{p['id']}-band"})
        self.layers["panels"].add({"kind": "rect", "x": x, "y": y + band_h / 2, "w": w,
                                   "h": band_h / 2, "fill": color, "stroke": color,
                                   "stroke_width": 0})
        title = p.get("title") or ROLE_TITLES.get(role, role)
        tsize = 20
        while G.estimate_width(title, tsize, bold=True) > w - 28 and tsize > 13:
            tsize -= 1
        self.layers["panels"].add({"kind": "text", "x": x + 14, "y": y + (band_h - tsize * 1.32) / 2,
                                   "lines": [title], "size": tsize, "weight": "bold",
                                   "color": "#FFFFFF", "id": f"panel-{p['id']}-title",
                                   "ref": p.get("source")})
        cx, cy = x + 14, y + band_h + 12
        cw, ch = w - 28, h - band_h - 22
        builders = {"question": self._question, "method": self._method,
                    "diagram": self._diagram, "results": self._results,
                    "conclusion": self._conclusion}
        fn = builders.get(role, self._generic)
        scale = 1.0
        chosen = None
        while scale >= 0.58:
            prims, used = fn(p, cx, cy, cw, ch, scale)
            if used <= ch:
                chosen = (prims, used, scale)
                break
            scale -= 0.05
        if chosen is None:
            prims, used = fn(p, cx, cy, cw, ch, 0.58)
            chosen = (prims, used, 0.58)
            self.report["overflow"].append({"panel": p["id"], "role": role,
                                            "needed": round(used, 1), "available": round(ch, 1)})
        prims, used, scale = chosen
        for pr in prims:
            layer_name = pr.pop("_layer", "labels")
            self.layers[layer_name].add(pr)
        self.report["elements"][p["id"]] = {"role": role, "font_scale": round(scale, 2),
                                            "content_height": round(used, 1),
                                            "available_height": round(ch, 1)}

    # -- role content builders -------------------------------------------
    def _question(self, p, cx, cy, cw, ch, fs):
        narr = self.model.get("narrative", {}).get("question") or {}
        text = p.get("text") or narr.get("text") or ""
        ref = p.get("source") or narr.get("source")
        prims = []
        size = 20 * fs
        lines = G.wrap_text(text, size, cw) if text else []
        y = cy
        if lines:
            prims.append({"kind": "text", "x": cx, "y": y, "lines": lines, "size": size,
                          "color": "#1F2937", "lh": 1.36, "id": f"{p['id']}-question",
                          "ref": ref, "_layer": "labels"})
            y += G.text_block_height(lines, size, 1.36)
        bullets = p.get("bullets") or self.model.get("narrative", {}).get("question_bullets") or []
        if bullets:
            y += 10
            bsize = 16 * fs
            for i, b in enumerate(bullets):
                txt = b if isinstance(b, str) else b.get("text", "")
                bref = None if isinstance(b, str) else b.get("source")
                bl = G.wrap_text("• " + txt, bsize, cw)
                prims.append({"kind": "text", "x": cx, "y": y, "lines": bl, "size": bsize,
                              "color": "#374151", "lh": 1.32, "ref": bref, "_layer": "labels"})
                y += G.text_block_height(bl, bsize, 1.32) + 6
        if ref:
            prims.append({"kind": "text", "x": cx, "y": cy + ch - 14, "lines": [ref_tag(ref)],
                          "size": 10, "color": "#6B7280", "_layer": "labels"})
        return prims, y - cy

    def _method(self, p, cx, cy, cw, ch, fs):
        steps = p.get("steps") or self.model.get("narrative", {}).get("methods") or []
        prims = []
        y = cy
        for i, s in enumerate(steps):
            if isinstance(s, str):
                s = {"label": s}
            label = s.get("label") or s.get("step") or s.get("title") or f"Step {i + 1}"
            detail = s.get("detail") or s.get("text") or ""
            ref = s.get("source")
            lsize, dsize = 18 * fs, 14 * fs
            num_r = 13 * fs
            tx = cx + 2 * num_r + 10
            tw = cw - 2 * num_r - 10
            prims.append({"kind": "circle", "cx": cx + num_r, "cy": y + num_r, "r": num_r,
                          "fill": ROLE_COLORS["method"], "stroke": "#FFFFFF", "stroke_width": 1,
                          "id": f"{p['id']}-step-{i + 1}-num", "ref": ref})
            prims.append({"kind": "text", "x": cx + num_r, "y": y + num_r - 8.5 * fs,
                          "lines": [str(i + 1)], "size": 13 * fs, "weight": "bold",
                          "color": "#FFFFFF", "anchor": "middle", "_layer": "labels"})
            llines = G.wrap_text(label, lsize, tw, bold=True)
            prims.append({"kind": "text", "x": tx, "y": y, "lines": llines, "size": lsize,
                          "weight": "bold", "color": "#14532D", "lh": 1.25,
                          "id": f"{p['id']}-step-{i + 1}-label", "ref": ref, "_layer": "labels"})
            yy = y + G.text_block_height(llines, lsize, 1.25)
            if ref:
                prims.append({"kind": "text", "x": cx + cw, "y": y + 2, "lines": [ref_tag(ref)],
                              "size": 9.5, "color": "#6B7280", "anchor": "end", "_layer": "labels"})
            if detail:
                dlines = G.wrap_text(detail, dsize, tw)
                prims.append({"kind": "text", "x": tx, "y": yy + 4, "lines": dlines, "size": dsize,
                              "color": "#374151", "lh": 1.3, "ref": ref, "_layer": "labels"})
                yy += G.text_block_height(dlines, dsize, 1.3) + 4
            y = max(yy, y + 2 * num_r) + 8
            if i < len(steps) - 1:
                prims.append({"kind": "line", "x1": cx + num_r, "y1": y - 6,
                              "x2": cx + num_r, "y2": y + 8, "color": ROLE_COLORS["method"],
                              "width": 2, "arrow": "end", "_layer": "relations"})
                y += 12
        if not steps:
            prims.append({"kind": "text", "x": cx, "y": cy, "lines": ["(no method steps provided)"],
                          "size": 14, "color": "#9CA3AF", "_layer": "labels"})
            y = cy + 24
        return prims, y - cy

    def _diagram(self, p, cx, cy, cw, ch, fs):
        pid = p["id"]
        ents = p.get("entities")
        if ents is None:
            ents = [e for e in self.model.get("entities", []) if e.get("panel") in (None, pid)]
        else:
            ids = set(ents) if all(isinstance(x, str) for x in ents) else None
            if ids is not None:
                ents = [e for e in self.model.get("entities", []) if e.get("id") in ids]
        rels = p.get("relations")
        if rels is None:
            rels = [r for r in self.model.get("relations", []) if r.get("panel") in (None, pid)]
        else:
            ids = set(rels) if all(isinstance(x, str) for x in rels) else None
            if ids is not None:
                rels = [r for r in self.model.get("relations", []) if r.get("id") in ids]
        emap = {e["id"]: e for e in ents}
        prims = []
        y = cy
        # chips for entities (all entities as named nodes)
        chip_size = 12.5 * fs
        x = cx
        row_h = 0
        for e in ents:
            label = e.get("label") or e.get("id")
            tw = G.estimate_width(label, chip_size, bold=True) + 16
            tw = min(tw, cw)
            if x + tw > cx + cw and x > cx:
                x = cx
                y += row_h + 6
                row_h = 0
            lines = G.wrap_text(label, chip_size, cw - 12, bold=True, max_lines=2)
            bh = max(26, G.text_block_height(lines, chip_size, 1.22) + 10)
            prims.append({"kind": "rect", "x": x, "y": y, "w": tw, "h": bh, "rx": 8,
                          "fill": "#FFFFFF", "stroke": ROLE_COLORS["diagram"], "stroke_width": 1.4,
                          "id": f"entity-{e['id']}", "ref": e.get("source"), "_layer": "entities"})
            prims.append({"kind": "text", "x": x + 7, "y": y + 4, "lines": lines, "size": chip_size,
                          "weight": "bold", "color": "#4C1D95", "_layer": "entities", "ref": e.get("source")})
            x += tw + 6
            row_h = max(row_h, bh)
        if ents:
            y += row_h + 10
        # relation rows: [source] --label--> [target]   (with style + effect + ref)
        rsize = 13 * fs
        for i, r in enumerate(rels):
            s = emap.get(r.get("from"), {"label": r.get("from", "?")})
            t = emap.get(r.get("to"), {"label": r.get("to", "?")})
            sl = G.wrap_text(s.get("label") or s.get("id", "?"), rsize, cw * 0.34 - 12, bold=True, max_lines=2)
            tl = G.wrap_text(t.get("label") or t.get("id", "?"), rsize, cw * 0.34 - 12, bold=True, max_lines=2)
            bh = max(28, max(G.text_block_height(sl, rsize, 1.22), G.text_block_height(tl, rsize, 1.22)) + 10)
            bw = cw * 0.34
            ax1, ax2 = cx + bw + 8, cx + cw - bw - 8
            prims.append({"kind": "rect", "x": cx, "y": y, "w": bw, "h": bh, "rx": 8, "fill": "#FFFFFF",
                          "stroke": ROLE_COLORS["diagram"], "stroke_width": 1.4,
                          "id": f"relation-{r.get('id', i)}-source", "ref": s.get("source"),
                          "_layer": "entities"})
            prims.append({"kind": "text", "x": cx + 6, "y": y + 4, "lines": sl, "size": rsize,
                          "weight": "bold", "color": "#4C1D95", "_layer": "entities",
                          "ref": s.get("source")})
            prims.append({"kind": "rect", "x": cx + cw - bw, "y": y, "w": bw, "h": bh, "rx": 8,
                          "fill": "#FFFFFF", "stroke": ROLE_COLORS["diagram"], "stroke_width": 1.4,
                          "id": f"relation-{r.get('id', i)}-target", "ref": t.get("source"),
                          "_layer": "entities"})
            prims.append({"kind": "text", "x": cx + cw - bw + 6, "y": y + 4, "lines": tl, "size": rsize,
                          "weight": "bold", "color": "#4C1D95", "_layer": "entities",
                          "ref": t.get("source")})
            style = r.get("style") or ("inhibit" if r.get("effect") in ("inhibit", "inhibition", "block")
                                       else "arrow")
            arrow = {"arrow": "end", "inhibit": "inhibit", "dashed": "end", "both": "both"}.get(style, "end")
            dash = "5 4" if style == "dashed" else None
            mid_y = y + bh / 2
            prims.append({"kind": "line", "x1": ax1, "y1": mid_y, "x2": ax2, "y2": mid_y,
                          "color": ROLE_COLORS["diagram"], "width": 2, "arrow": arrow, "dash": dash,
                          "id": f"relation-{r.get('id', i)}-edge", "ref": r.get("source"),
                          "_layer": "relations"})
            label = r.get("label") or r.get("effect") or ""
            lw = max(20, ax2 - ax1 - 6)
            ll = G.wrap_text(label, 11.5 * fs, lw, max_lines=1)
            if ll and ll[0]:
                prims.append({"kind": "text", "x": (ax1 + ax2) / 2, "y": mid_y - 22,
                              "lines": ll, "size": 11.5 * fs, "color": "#374151", "anchor": "middle",
                              "ref": r.get("source"), "_layer": "labels"})
            if r.get("source"):
                prims.append({"kind": "text", "x": cx + cw - bw + 4, "y": y + bh - 12,
                              "lines": [ref_tag(r["source"])], "size": 9, "color": "#6B7280",
                              "_layer": "labels"})
            y += bh + 12
        if rels:
            # arrow semantics legend (wrapped to the panel width)
            sem = G.wrap_text("arrow = activates / leads to;  T-bar = inhibits;  dashed = indirect", 10.5 * fs, cw)
            prims.append({"kind": "text", "x": cx, "y": y, "lines": sem, "size": 10.5 * fs,
                          "color": "#6B7280", "_layer": "labels"})
            y += G.text_block_height(sem, 10.5 * fs, 1.3)
        if not ents and not rels:
            prims.append({"kind": "text", "x": cx, "y": cy, "lines": ["(no entities/relations provided)"],
                          "size": 14, "color": "#9CA3AF", "_layer": "labels"})
            y = cy + 24
        return prims, y - cy

    def _results(self, p, cx, cy, cw, ch, fs):
        narr = self.model.get("narrative", {}).get("results") or []
        callouts = p.get("callouts") or narr
        prims = []
        y = cy
        if callouts:
            cols = 1 if len(callouts) == 1 else 2
            cell_w = (cw - 12) / cols if cols == 2 else cw
            rows = (len(callouts) + cols - 1) // cols
            # measure each cell
            cells = []
            for c in callouts:
                if isinstance(c, str):
                    c = {"label": c}
                val = c.get("value", "")
                unit = c.get("unit", "")
                label = c.get("label", "")
                vstr = str(val)
                vsize = 27 * fs
                lsize = 12.5 * fs
                ll = G.wrap_text(label, lsize, cell_w - 6)
                hh = vsize * 1.15 + G.text_block_height(ll, lsize, 1.28) + 8
                cells.append((c, vstr, unit, ll, vsize, lsize, hh))
            for ri in range(rows):
                row_cells = cells[ri * cols:(ri + 1) * cols]
                rh = max(c[6] for c in row_cells)
                for ci, (c, vstr, unit, ll, vsize, lsize, hh) in enumerate(row_cells):
                    x = cx + ci * (cell_w + 12)
                    prims.append({"kind": "text", "x": x, "y": y, "lines": [vstr], "size": vsize,
                                  "weight": "bold", "color": ROLE_COLORS["results"],
                                  "id": f"{p['id']}-callout-{ri}-{ci}", "ref": c.get("source"),
                                  "_layer": "labels"})
                    if unit:
                        uw = G.estimate_width(vstr, vsize, bold=True) + 4
                        prims.append({"kind": "text", "x": x + uw, "y": y + vsize * 0.72,
                                      "lines": [unit], "size": 13 * fs, "color": "#4B5563",
                                      "ref": c.get("source"), "_layer": "labels"})
                    prims.append({"kind": "text", "x": x, "y": y + vsize * 1.15, "lines": ll,
                                  "size": lsize, "color": "#374151", "lh": 1.28,
                                  "ref": c.get("source"), "_layer": "labels"})
                    if c.get("source"):
                        prims.append({"kind": "text", "x": x + cell_w - 6, "y": y + vsize * 1.15,
                                      "lines": [ref_tag(c["source"])], "size": 9, "color": "#6B7280",
                                      "anchor": "end", "_layer": "labels"})
                y += rh + 8
            y += 4
        # charts
        charts = p.get("charts")
        if charts is None:
            charts = [c for c in self.model.get("charts", []) if c.get("panel") in (None, p["id"])]
        else:
            ids = set(charts) if all(isinstance(x, str) for x in charts) else None
            if ids is not None:
                charts = [c for c in self.model.get("charts", []) if c.get("id") in ids]
        avail = ch - (y - cy)
        n = len(charts) or 1
        per = max(96, avail / n) if charts else 0
        for c in charts:
            cid = c.get("id")
            cv = self.chart_values.get(cid)
            if not cv:
                prims.append({"kind": "text", "x": cx, "y": y,
                              "lines": [f"(chart {cid} has no computed values — run chart_data.py)"],
                              "size": 12, "color": "#B91C1C", "_layer": "labels"})
                y += 24
                continue
            ph = self._chart(p, cv, c, cx, y, cw, per - 6, fs, prims)
            y += ph + 8
        if not callouts and not charts:
            prims.append({"kind": "text", "x": cx, "y": cy, "lines": ["(no results provided)"],
                          "size": 14, "color": "#9CA3AF", "_layer": "labels"})
            y = cy + 24
        return prims, y - cy

    def _chart(self, p, cv, chart, cx, y, cw, h, fs, prims):
        title = chart.get("title") or f"{cv['y']} by {cv['x']}"
        tsize = 14.5 * fs
        tl = G.wrap_text(title, tsize, cw, bold=True, max_lines=1)
        prims.append({"kind": "text", "x": cx, "y": y, "lines": tl, "size": tsize, "weight": "bold",
                      "color": "#7C2D12", "ref": chart.get("source") or cv["source_ref"],
                      "id": f"chart-{cv['chart_id']}-title", "_layer": "charts"})
        y0 = y + tsize * 1.3 + 2
        plot_h = max(40, h - tsize * 1.3 - 18)
        labels, values = cv["labels"], cv["values"]
        errors = cv.get("errors") or [None] * len(values)
        unit = cv.get("unit", "")
        n = len(values)
        ctype = cv.get("type", "bar")
        series = cv.get("series_values")
        legend_series = chart.get("series_legend")
        # choose color/pattern per series
        ser_names = list(dict.fromkeys(series)) if series else [None]
        ser_index = {s: i for i, s in enumerate(ser_names)}
        maxv = max(values) if values else 1.0
        minv = min(values) if values else 0.0
        if ctype in ("bar", "dot"):
            if ctype == "bar":
                row_h = min(30, plot_h / max(1, n))
                label_w = min(cw * 0.40, max(G.estimate_width(l, 11.5 * fs) for l in labels) + 8)
                bx = cx + label_w
                bw_total = max(20, cw - label_w - 52)
                top = y0
                for i in range(n):
                    ly = top + i * row_h
                    col = PALETTE[ser_index.get(series[i], 0) % len(PALETTE)] if series else ROLE_COLORS["results"]
                    prims.append({"kind": "text", "x": cx, "y": ly + row_h * 0.16,
                                  "lines": [labels[i]], "size": 11.5 * fs, "color": "#374151",
                                  "ref": cv["source_ref"], "_layer": "charts"})
                    bar_len = bw_total * (values[i] / maxv if maxv else 0)
                    bh = max(8, row_h * 0.62)
                    by = ly + (row_h - bh) / 2
                    prims.append({"kind": "rect", "x": bx, "y": by, "w": max(1.5, bar_len), "h": bh,
                                  "rx": 3, "fill": col, "stroke": col, "stroke_width": 0,
                                  "id": f"chart-{cv['chart_id']}-bar-{i}", "ref": cv["source_ref"],
                                  "_layer": "charts"})
                    vx = bx + bar_len + 5
                    vtxt = fmt_value(values[i]) + (f" {unit}" if (unit and not series) else "")
                    if G.estimate_width(vtxt, 10.5 * fs) > cw - (vx - cx) - 2:
                        vtxt = fmt_value(values[i])
                    prims.append({"kind": "text", "x": min(vx, cx + cw - G.estimate_width(vtxt, 10.5 * fs) - 2),
                                  "y": ly + row_h * 0.16,
                                  "lines": [vtxt], "size": 10.5 * fs, "color": "#111827",
                                  "ref": cv["source_ref"], "_layer": "charts"})
                    if errors[i] is not None and maxv:
                        e = errors[i]
                        x1 = bx + bw_total * ((values[i] - e) / maxv if maxv else 0)
                        x2 = bx + bw_total * ((values[i] + e) / maxv if maxv else 0)
                        cyy = by + bh / 2
                        prims.append({"kind": "line", "x1": max(bx, x1), "y1": cyy, "x2": min(bx + bw_total, x2),
                                      "y2": cyy, "color": "#111827", "width": 1.2, "_layer": "charts"})
                        for xx in (max(bx, x1), min(bx + bw_total, x2)):
                            prims.append({"kind": "line", "x1": xx, "y1": cyy - 4, "x2": xx, "y2": cyy + 4,
                                          "color": "#111827", "width": 1.2, "_layer": "charts"})
                # axis
                prims.append({"kind": "line", "x1": bx, "y1": y0, "x2": bx, "y2": y0 + n * row_h,
                              "color": "#9CA3AF", "width": 1, "_layer": "charts"})
                if unit:
                    prims.append({"kind": "text", "x": cx, "y": y0 + n * row_h + 2,
                                  "lines": [f"bar length ∝ {cv['y']} ({unit}); source: {cv['data_file']}"],
                                  "size": 9.5, "color": "#6B7280", "_layer": "charts"})
                    return n * row_h + 16
                return n * row_h + 4
            # dot / lollipop
            row_h = min(28, plot_h / max(1, n))
            label_w = min(cw * 0.40, max(G.estimate_width(l, 11.5 * fs) for l in labels) + 8)
            bx = cx + label_w
            bw_total = max(20, cw - label_w - 52)
            for i in range(n):
                ly = y0 + i * row_h + row_h / 2
                prims.append({"kind": "text", "x": cx, "y": ly - 8, "lines": [labels[i]],
                              "size": 11.5 * fs, "color": "#374151", "_layer": "charts"})
                xx = bx + bw_total * (values[i] / maxv if maxv else 0)
                prims.append({"kind": "line", "x1": bx, "y1": ly, "x2": xx, "y2": ly,
                              "color": "#D1D5DB", "width": 1.5, "_layer": "charts"})
                col = PALETTE[ser_index.get(series[i], 0) % len(PALETTE)] if series else ROLE_COLORS["results"]
                prims.append({"kind": "circle", "cx": xx, "cy": ly, "r": max(3.5, row_h * 0.2),
                              "fill": col, "stroke": col, "stroke_width": 0,
                              "id": f"chart-{cv['chart_id']}-dot-{i}", "ref": cv["source_ref"],
                              "_layer": "charts"})
                vtxt = fmt_value(values[i]) + (f" {unit}" if (unit and not series) else "")
                prims.append({"kind": "text", "x": min(xx + 8, cx + cw - G.estimate_width(vtxt, 10.5 * fs) - 2),
                              "y": ly - 8, "lines": [vtxt], "size": 10.5 * fs, "color": "#111827",
                              "_layer": "charts"})
            return n * row_h + 4
        # line chart
        ax_y = y0 + plot_h - 18
        ax_x0, ax_x1 = cx + 34, cx + cw - 6
        lo = min(0.0, minv) if minv >= 0 else minv * 1.1
        hi = maxv * 1.12 if maxv > 0 else 1.0
        prims.append({"kind": "line", "x1": ax_x0, "y1": ax_y, "x2": ax_x1, "y2": ax_y,
                      "color": "#9CA3AF", "width": 1, "_layer": "charts"})
        prims.append({"kind": "line", "x1": ax_x0, "y1": y0, "x2": ax_x0, "y2": ax_y,
                      "color": "#9CA3AF", "width": 1, "_layer": "charts"})
        pts = []
        for i, v in enumerate(values):
            xx = ax_x0 + (ax_x1 - ax_x0) * (i / max(1, n - 1))
            yy = ax_y - (ax_y - y0) * ((v - lo) / (hi - lo) if hi > lo else 0)
            pts.append((xx, yy))
        prims.append({"kind": "polyline", "points": pts, "color": ROLE_COLORS["results"],
                      "width": 2.2, "arrow": "none", "id": f"chart-{cv['chart_id']}-line",
                      "ref": cv["source_ref"], "_layer": "charts"})
        for i, (xx, yy) in enumerate(pts):
            prims.append({"kind": "circle", "cx": xx, "cy": yy, "r": 3.6, "fill": ROLE_COLORS["results"],
                          "stroke": "#FFFFFF", "stroke_width": 1, "_layer": "charts"})
            if errors[i] is not None and hi > lo:
                e = errors[i]
                y1 = ax_y - (ax_y - y0) * ((values[i] - e - lo) / (hi - lo))
                y2 = ax_y - (ax_y - y0) * ((values[i] + e - lo) / (hi - lo))
                prims.append({"kind": "line", "x1": xx, "y1": max(y0, y1), "x2": xx, "y2": min(ax_y, y2),
                              "color": "#111827", "width": 1.2, "_layer": "charts"})
            prims.append({"kind": "text", "x": xx, "y": ax_y + 3, "lines": [labels[i][:10]],
                          "size": 9.5, "color": "#4B5563", "anchor": "middle", "_layer": "charts"})
        prims.append({"kind": "text", "x": cx, "y": y0, "lines": [f"{fmt_value(maxv)} {unit}".strip()],
                      "size": 9.5, "color": "#6B7280", "_layer": "charts"})
        return plot_h + 6

    def _conclusion(self, p, cx, cy, cw, ch, fs):
        narr = self.model.get("narrative", {}).get("conclusion") or {}
        text = p.get("text") or narr.get("text") or ""
        ref = p.get("source") or narr.get("source")
        prims = []
        y = cy
        size = 19 * fs
        lines = G.wrap_text(text, size, cw, bold=True) if text else []
        if lines:
            prims.append({"kind": "text", "x": cx, "y": y, "lines": lines, "size": size,
                          "weight": "bold", "color": "#134E4A", "lh": 1.34,
                          "id": f"{p['id']}-conclusion", "ref": ref, "_layer": "labels"})
            y += G.text_block_height(lines, size, 1.34)
        if ref:
            prims.append({"kind": "text", "x": cx, "y": y - 4, "lines": [ref_tag(ref)],
                          "size": 9.5, "color": "#6B7280", "_layer": "labels"})
            y += 10
        bullets = p.get("bullets") or narr.get("bullets") or []
        if bullets:
            y += 6
            bsize = 14.5 * fs
            for b in bullets:
                txt = b if isinstance(b, str) else b.get("text", "")
                bref = None if isinstance(b, str) else b.get("source")
                bl = G.wrap_text("• " + txt, bsize, cw)
                prims.append({"kind": "text", "x": cx, "y": y, "lines": bl, "size": bsize,
                              "color": "#1F2937", "lh": 1.3, "ref": bref, "_layer": "labels"})
                y += G.text_block_height(bl, bsize, 1.3) + 5
        unc = p.get("uncertainty") or self.model.get("uncertainty") or []
        if unc:
            y += 6
            usize = 11.5 * fs
            for u in unc:
                txt = u if isinstance(u, str) else u.get("text", "")
                uref = None if isinstance(u, str) else u.get("source")
                ul = G.wrap_text("Uncertainty: " + txt, usize, cw)
                prims.append({"kind": "text", "x": cx, "y": y, "lines": ul, "size": usize,
                              "color": "#6B7280", "lh": 1.28, "ref": uref, "_layer": "labels"})
                y += G.text_block_height(ul, usize, 1.28) + 4
        if not text and not bullets:
            prims.append({"kind": "text", "x": cx, "y": cy, "lines": ["(no conclusion provided)"],
                          "size": 14, "color": "#9CA3AF", "_layer": "labels"})
            y = cy + 24
        return prims, y - cy

    def _generic(self, p, cx, cy, cw, ch, fs):
        prims = []
        y = cy
        text = p.get("text") or ""
        size = 16 * fs
        if text:
            lines = G.wrap_text(text, size, cw)
            prims.append({"kind": "text", "x": cx, "y": y, "lines": lines, "size": size,
                          "color": "#1F2937", "lh": 1.34, "ref": p.get("source"), "_layer": "labels"})
            y += G.text_block_height(lines, size, 1.34) + 6
        for b in p.get("bullets") or []:
            txt = b if isinstance(b, str) else b.get("text", "")
            bl = G.wrap_text("• " + txt, 14.5 * fs, cw)
            prims.append({"kind": "text", "x": cx, "y": y, "lines": bl, "size": 14.5 * fs,
                          "color": "#374151", "lh": 1.3, "_layer": "labels"})
            y += G.text_block_height(bl, 14.5 * fs, 1.3) + 5
        return prims, y - cy

    # -- legend / caption --------------------------------------------------
    def legend(self):
        L = self.layers["legend"]
        items = []
        cm = self.model.get("color_map") or {}
        for it in cm.get("legend") or []:
            items.append({"label": it.get("label", ""), "color": it.get("color"),
                          "pattern": it.get("pattern", "solid")})
        for i, s in enumerate(self.model.get("chart_series") or []):
            items.append({"label": s.get("label", f"series {i + 1}"),
                          "color": s.get("color") or PALETTE[i % len(PALETTE)],
                          "pattern": s.get("pattern") or PATTERNS[i % len(PATTERNS)]})
        y = self.H - 88
        x = self.M
        if items:
            L.add({"kind": "text", "x": x, "y": y + 1, "lines": ["Legend:"], "size": 11.5,
                   "weight": "bold", "color": "#374151"})
            x += 52
            for it in items:
                color = it.get("color") or PALETTE[0]
                pat = it.get("pattern") or "solid"
                if pat == "solid":
                    L.add({"kind": "rect", "x": x, "y": y + 1, "w": 14, "h": 14, "fill": color,
                           "stroke": color, "stroke_width": 0, "rx": 2})
                else:
                    L.add({"kind": "hatch", "x": x, "y": y + 1, "w": 14, "h": 14, "pattern": pat,
                           "color": color})
                L.add({"kind": "text", "x": x + 19, "y": y + 1, "lines": [it.get("label", "")],
                       "size": 11.5, "color": "#374151"})
                x += 19 + G.estimate_width(it.get("label", ""), 11.5) + 18
        sb = self.model.get("scale_bar")
        if sb:
            bx = self.W - self.M - 110
            L.add({"kind": "line", "x1": bx, "y1": y + 8, "x2": bx + 80, "y2": y + 8,
                   "color": "#111827", "width": 2})
            L.add({"kind": "line", "x1": bx, "y1": y + 3, "x2": bx, "y2": y + 13,
                   "color": "#111827", "width": 2})
            L.add({"kind": "line", "x1": bx + 80, "y1": y + 3, "x2": bx + 80, "y2": y + 13,
                   "color": "#111827", "width": 2})
            L.add({"kind": "text", "x": bx + 40, "y": y + 14, "lines": [sb.get("label", "")],
                   "size": 10.5, "color": "#374151", "anchor": "middle", "ref": sb.get("source")})

    def caption(self):
        L = self.layers["caption"]
        cap = self.model.get("caption") or {}
        text = cap.get("text") if isinstance(cap, dict) else str(cap)
        if not text:
            refs = sorted({p.get("source") for p in self.panel_list() if p.get("source")})
            text = (f"Graphical abstract: {self.model.get('title', '')}. "
                    "All elements are traceable to source blocks via data-ref attributes and source_map.json.")
        lines = G.wrap_text(text, 12, self.W - 2 * self.M, max_lines=2)
        y = self.H - 58
        L.add({"kind": "text", "x": self.M, "y": y, "lines": lines, "size": 12, "color": "#374151",
               "lh": 1.35, "id": "ga-caption",
               "ref": cap.get("source") if isinstance(cap, dict) else None})
        foot = (f"Editable source: graphical_abstract.svg (live text, named layers, data-ref) · "
                f"exports: .png / .pdf · case {self.model.get('case_id', '')} · v{self.model.get('version', 1)}")
        L.add({"kind": "text", "x": self.M, "y": self.H - 20, "lines": [foot], "size": 10,
               "color": "#9CA3AF", "id": "ga-footer"})


def load_summary(work: Path) -> dict:
    p = work / "case_summary.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--input", default="/input")
    ap.add_argument("--basename", default=None)
    ap.add_argument("--scale", type=float, default=2.0)
    a = ap.parse_args()
    work = Path(a.work)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    model_path = Path(a.model) if a.model else work / "graphical_abstract.json"
    if not model_path.exists():
        print(f"ERROR: model not found: {model_path}")
        return 2
    model = json.loads(model_path.read_text(encoding="utf-8"))
    cv_path = work / "chart_values.json"
    chart_values = json.loads(cv_path.read_text(encoding="utf-8")) if cv_path.exists() else {}
    missing = [c.get("id") for c in model.get("charts", []) if c.get("id") not in chart_values]
    if missing:
        print(f"ERROR: chart_values.json missing computed values for: {missing}. Run chart_data.py first.")
        return 2
    summary = load_summary(work)
    b = Builder(model, chart_values, summary)
    scene = b.build()
    basename = a.basename
    if not basename:
        cmap = {}
        cm_path = work / "contract_map.json"
        if cm_path.exists():
            try:
                cmap = json.loads(cm_path.read_text(encoding="utf-8"))
            except Exception:
                cmap = {}
        for f in summary.get("output_contract_fields", []):
            tgt = cmap.get(f["field"]) or summary.get("suggested_contract_map", {}).get(f["field"])
            if tgt and tgt.endswith(".svg"):
                basename = Path(tgt).stem
                break
        basename = basename or "graphical_abstract"
    export = G.export_artifacts(scene, out, basename=basename, scale=a.scale)
    layout = {"canvas": {"width": b.W, "height": b.H, "orientation": "landscape" if b.landscape else "portrait"},
              "panels": b.report["panels"], "elements": b.report["elements"],
              "overflow": b.report["overflow"], "warnings": b.report["warnings"],
              "counts": {"panels": len(b.report["panels"]),
                         "entities": len(model.get("entities", [])),
                         "relations": len(model.get("relations", [])),
                         "charts": len(model.get("charts", [])),
                         "callouts": len(model.get("narrative", {}).get("results", []))},
              "text_elements": export.get("svg_text_elements"),
              "layers": export.get("svg_layers"),
              "data_refs": export.get("svg_data_refs")}
    (work / "layout_report.json").write_text(json.dumps(layout, ensure_ascii=False, indent=2),
                                             encoding="utf-8")
    render_report = {"basename": basename, "export": export, "canvas": layout["canvas"],
                     "overflow": b.report["overflow"]}
    (work / "render_report.json").write_text(json.dumps(render_report, ensure_ascii=False, indent=2),
                                             encoding="utf-8")
    print(f"SVG: {export['svg']} ({export['svg_bytes']} bytes, {export['svg_text_elements']} text, "
          f"{export['svg_layers']} layers, {export['svg_data_refs']} data-ref)")
    print(f"PNG: {export['png']} via {export['png_route']}")
    print(f"PDF: {export['pdf']} via {export['pdf_route']}")
    for w in export["warnings"]:
        print("WARN:", w)
    for o in b.report["overflow"]:
        print(f"WARN overflow: panel {o['panel']} ({o['role']}) needs {o['needed']} > {o['available']}")
    print("NEXT: python3 scripts/validate_model.py --work <work> --input <input>; "
          "then python3 scripts/finalize.py --input <input> --work <work> --output <out>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
