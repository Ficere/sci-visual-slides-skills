#!/usr/bin/env python3
"""gfxlib.py — tiny dual-backend drawing library for editable graphical abstracts.

No third-party dependency is required for SVG output. PNG/PDF use Pillow when
available, otherwise an external SVG rasteriser (see export_artifacts()).

Scene model
-----------
Scene(width, height) -> scene.layer("layer-id").add({...primitive...})
Primitives are plain dicts:
  rect     {kind, x, y, w, h, fill, stroke, stroke_width, rx, id, ref, opacity}
  text     {kind, x, y, lines:[str], size, color, weight, anchor, id, ref, lh}
  line     {kind, x1, y1, x2, y2, color, width, dash, arrow, id, ref}
  polyline {kind, points:[[x,y],...], color, width, dash, arrow, id, ref}
  circle   {kind, cx, cy, r, fill, stroke, stroke_width, id, ref}
  polygon  {kind, points:[[x,y],...], fill, stroke, stroke_width, id, ref}
  hatch    {kind, x, y, w, h, pattern, color, id, ref}
Text primitives already contain wrapped lines; wrap_text()/estimate_width() keep
the SVG and PNG backends byte-for-byte deterministic for the same input.
"""
from __future__ import annotations

import html
import math
import os
import shutil
import subprocess
from pathlib import Path

# ---------------------------------------------------------------------------
# deterministic text metrics (CJK aware, no font dependency)
# ---------------------------------------------------------------------------

def char_width(ch: str) -> float:
    o = ord(ch)
    if o >= 0x1100 and (o <= 0x115F or 0x2E80 <= o <= 0xA4CF or 0xAC00 <= o <= 0xD7A3
                        or 0xF900 <= o <= 0xFAFF or 0xFE30 <= o <= 0xFE4F
                        or 0xFF00 <= o <= 0xFF60 or 0xFFE0 <= o <= 0xFFE6
                        or 0x20000 <= o <= 0x3FFFD):
        return 1.0
    if ch in "ilI1.,:;'|!()[]{}`-":
        return 0.32
    if ch in "mwMW@%":
        return 0.82
    if ch.isupper():
        return 0.64
    if ch == " ":
        return 0.28
    if ch.isdigit():
        return 0.56
    return 0.54


def estimate_width(text: str, size: float, bold: bool = False) -> float:
    w = sum(char_width(c) for c in text) * size
    return w * (1.04 if bold else 1.0)


def wrap_text(text: str, size: float, max_width: float, bold: bool = False,
              max_lines: int | None = None) -> list[str]:
    """Greedy word wrap that also breaks between CJK characters."""
    if not text:
        return []
    tokens: list[str] = []
    buf = ""
    for ch in text:
        if ch == "\n":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append("\n")
            continue
        if char_width(ch) >= 1.0 or ch == " ":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
        else:
            buf += ch
    if buf:
        tokens.append(buf)
    lines: list[str] = []
    cur = ""
    for tok in tokens:
        if tok == "\n":
            lines.append(cur.rstrip())
            cur = ""
            continue
        cand = cur + tok
        if estimate_width(cand.rstrip(), size, bold) <= max_width or not cur:
            cur = cand
        else:
            lines.append(cur.rstrip())
            cur = tok.lstrip() if tok == " " else tok
    if cur.strip():
        lines.append(cur.rstrip())
    if not lines:
        lines = [""]
    if max_lines is not None and len(lines) > max_lines:
        kept = lines[:max_lines]
        last = kept[-1]
        while last and estimate_width(last + "…", size, bold) > max_width:
            last = last[:-1]
        kept[-1] = last.rstrip() + "…"
        lines = kept
    return lines


def text_block_height(lines: list[str], size: float, lh: float = 1.32) -> float:
    return len(lines) * size * lh


# ---------------------------------------------------------------------------
# Scene
# ---------------------------------------------------------------------------

class Layer:
    def __init__(self, scene: "Scene", layer_id: str):
        self.scene = scene
        self.id = layer_id
        self.prims: list[dict] = []

    def add(self, prim: dict) -> dict:
        prim.setdefault("layer", self.id)
        self.prims.append(prim)
        return prim


class Scene:
    def __init__(self, width: int, height: int, background: str = "#FFFFFF",
                 title: str = "", desc: str = "", meta: dict | None = None):
        self.width = int(width)
        self.height = int(height)
        self.background = background
        self.title = title
        self.desc = desc
        self.meta = meta or {}
        self.layers: list[Layer] = []
        self._by_id: dict[str, Layer] = {}

    def layer(self, layer_id: str) -> Layer:
        if layer_id in self._by_id:
            return self._by_id[layer_id]
        lay = Layer(self, layer_id)
        self.layers.append(lay)
        self._by_id[layer_id] = lay
        return lay

    def prims(self):
        for lay in self.layers:
            for p in lay.prims:
                yield p


# ---------------------------------------------------------------------------
# helpers used by renderers
# ---------------------------------------------------------------------------

def _fmt(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s or "0"


def _arrow_geom(x1, y1, x2, y2, size=10.0):
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    bx, by = x2 - ux * size, y2 - uy * size
    return [(x2, y2), (bx + px * size * 0.42, by + py * size * 0.42),
            (bx - px * size * 0.42, by - py * size * 0.42)]


def _inhibit_geom(x1, y1, x2, y2, size=7.0):
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    return [(x2 + px * size, y2 + py * size), (x2 - px * size, y2 - py * size)]


def _line_endpoints(p: dict):
    if p["kind"] == "line":
        return p["x1"], p["y1"], p["x2"], p["y2"]
    pts = p["points"]
    return pts[-2][0], pts[-2][1], pts[-1][0], pts[-1][1]


# ---------------------------------------------------------------------------
# SVG backend
# ---------------------------------------------------------------------------

def _svg_text(p: dict) -> str:
    size = p.get("size", 16)
    lh = p.get("lh", 1.32)
    weight = p.get("weight", "normal")
    color = p.get("color", "#1A1A1A")
    anchor = p.get("anchor", "start")
    fam = p.get("font", "Helvetica Neue, Arial, Noto Sans, DejaVu Sans, sans-serif")
    attrs = [f'x="{_fmt(p["x"])}"', f'font-family="{html.escape(fam)}"',
             f'font-size="{_fmt(size)}"', f'font-weight="{weight}"',
             f'fill="{color}"', f'text-anchor="{anchor}"']
    if p.get("id"):
        attrs.append(f'id="{html.escape(p["id"])}"')
    if p.get("ref"):
        attrs.append(f'data-ref="{html.escape(p["ref"])}"')
    if p.get("opacity") is not None:
        attrs.append(f'opacity="{p["opacity"]}"')
    out = [f'<text {" ".join(attrs)}>']
    for i, line in enumerate(p["lines"]):
        y = p["y"] + i * size * lh + size * 0.82
        out.append(f'<tspan x="{_fmt(p["x"])}" y="{_fmt(y)}">{html.escape(line)}</tspan>')
    out.append("</text>")
    return "".join(out)


def _svg_prim(p: dict) -> str:
    k = p["kind"]
    idattr = f' id="{html.escape(p["id"])}"' if p.get("id") else ""
    refattr = f' data-ref="{html.escape(p["ref"])}"' if p.get("ref") else ""
    if k == "rect":
        return (f'<rect x="{_fmt(p["x"])}" y="{_fmt(p["y"])}" width="{_fmt(p["w"])}" '
                f'height="{_fmt(p["h"])}" rx="{_fmt(p.get("rx", 0))}" '
                f'fill="{p.get("fill", "none")}" stroke="{p.get("stroke", "none")}" '
                f'stroke-width="{_fmt(p.get("stroke_width", 1))}"{idattr}{refattr}'
                + (f' opacity="{p["opacity"]}"' if p.get("opacity") is not None else "") + "/>")
    if k == "text":
        return _svg_text(p)
    if k in ("line", "polyline"):
        if k == "line":
            pts = [(p["x1"], p["y1"]), (p["x2"], p["y2"])]
        else:
            pts = p["points"]
        d = " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in pts)
        dash = f' stroke-dasharray="{p["dash"]}"' if p.get("dash") else ""
        out = [f'<polyline points="{d}" fill="none" stroke="{p.get("color", "#333")}" '
               f'stroke-width="{_fmt(p.get("width", 2))}" stroke-linejoin="round" '
               f'stroke-linecap="round"{dash}{idattr}{refattr}/>']
        arrow = p.get("arrow", "none")
        if arrow in ("end", "both"):
            tri = _arrow_geom(*_line_endpoints(p))
            out.append('<polygon points="' + " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in tri)
                       + f'" fill="{p.get("color", "#333")}"/>')
        if arrow == "both":
            pts2 = list(reversed(pts))
            q = {"kind": "polyline", "points": pts2}
            tri = _arrow_geom(*_line_endpoints(q))
            out.append('<polygon points="' + " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in tri)
                       + f'" fill="{p.get("color", "#333")}"/>')
        if arrow == "inhibit":
            (ax, ay), (bx, by) = _inhibit_geom(*_line_endpoints(p))
            out.append(f'<line x1="{_fmt(ax)}" y1="{_fmt(ay)}" x2="{_fmt(bx)}" y2="{_fmt(by)}" '
                       f'stroke="{p.get("color", "#333")}" stroke-width="{_fmt(p.get("width", 2))}"/>')
        return "".join(out)
    if k == "circle":
        return (f'<circle cx="{_fmt(p["cx"])}" cy="{_fmt(p["cy"])}" r="{_fmt(p["r"])}" '
                f'fill="{p.get("fill", "none")}" stroke="{p.get("stroke", "none")}" '
                f'stroke-width="{_fmt(p.get("stroke_width", 1))}"{idattr}{refattr}/>')
    if k == "polygon":
        d = " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in p["points"])
        return (f'<polygon points="{d}" fill="{p.get("fill", "none")}" '
                f'stroke="{p.get("stroke", "none")}" stroke-width="{_fmt(p.get("stroke_width", 1))}"'
                f'{idattr}{refattr}/>')
    if k == "hatch":
        return _svg_hatch(p)
    return ""


def _svg_hatch(p: dict) -> str:
    x, y, w, h = p["x"], p["y"], p["w"], p["h"]
    pattern = p.get("pattern", "solid")
    color = p.get("color", "#333")
    out = [f'<rect x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(w)}" height="{_fmt(h)}" '
           f'fill="#FFFFFF" stroke="{color}" stroke-width="1"/>']
    if pattern in ("hatch", "cross", "diag"):
        step = 7
        i = 0
        while i * step < w + h:
            out.append(f'<line x1="{_fmt(x + min(i * step, w))}" y1="{_fmt(y + max(0, i * step - w))}" '
                       f'x2="{_fmt(x + max(0, i * step - h))}" y2="{_fmt(y + min(i * step, h))}" '
                       f'stroke="{color}" stroke-width="1.2"/>')
            i += 1
    if pattern in ("cross",):
        step = 9
        i = 0
        while i * step < w + h:
            out.append(f'<line x1="{_fmt(x + w - min(i * step, w))}" y1="{_fmt(y + max(0, i * step - w))}" '
                       f'x2="{_fmt(x + w - max(0, i * step - h))}" y2="{_fmt(y + min(i * step, h))}" '
                       f'stroke="{color}" stroke-width="1.2"/>')
            i += 1
    if pattern == "dots":
        step = 8
        yy = y + 4
        row = 0
        while yy < y + h - 2:
            xx = x + 4 + (4 if row % 2 else 0)
            while xx < x + w - 2:
                out.append(f'<circle cx="{_fmt(xx)}" cy="{_fmt(yy)}" r="1.4" fill="{color}"/>')
                xx += step
            yy += step
            row += 1
    return "".join(out)


def render_svg(scene: Scene) -> str:
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<svg xmlns="http://www.w3.org/2000/svg" width="{scene.width}" '
             f'height="{scene.height}" viewBox="0 0 {scene.width} {scene.height}" '
             'role="img" aria-labelledby="ga-title ga-desc">',
             f'<title id="ga-title">{html.escape(scene.title or "Graphical abstract")}</title>',
             f'<desc id="ga-desc">{html.escape(scene.desc or "Editable graphical abstract; text is live, layers are named, data-ref attributes map elements to sources.")}</desc>',
             '<metadata>' + html.escape(_json_meta(scene.meta)) + '</metadata>',
             f'<rect id="canvas-background" x="0" y="0" width="{scene.width}" '
             f'height="{scene.height}" fill="{scene.background}"/>']
    for lay in scene.layers:
        parts.append(f'<g id="{html.escape(lay.id)}" data-layer="{html.escape(lay.id)}">')
        for p in lay.prims:
            parts.append(_svg_prim(p))
        parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _json_meta(meta: dict) -> str:
    import json
    try:
        return json.dumps(meta, ensure_ascii=False, sort_keys=True)
    except Exception:
        return "{}"


# ---------------------------------------------------------------------------
# Pillow backend
# ---------------------------------------------------------------------------

def _rgb(color: str | None):
    if not color or color == "none":
        return None
    color = color.strip()
    if color.startswith("#"):
        c = color[1:]
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        if len(c) >= 6:
            return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
    named = {"white": (255, 255, 255), "black": (0, 0, 0), "red": (220, 50, 50),
             "gray": (128, 128, 128), "grey": (128, 128, 128)}
    return named.get(color.lower())


def find_fonts() -> dict:
    """Locate a Latin + CJK font. Returns {'latin': path|None, 'cjk': path|None}."""
    cands_cjk = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ]
    cands_latin = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
    ]
    env_cjk = os.environ.get("GA_CJK_FONT")
    env_latin = os.environ.get("GA_LATIN_FONT")
    cjk = env_cjk if env_cjk and Path(env_cjk).exists() else None
    latin = env_latin if env_latin and Path(env_latin).exists() else None
    for p in cands_cjk:
        if cjk is None and Path(p).exists():
            cjk = p
    for p in cands_latin:
        if latin is None and Path(p).exists():
            latin = p
    return {"latin": latin, "cjk": cjk}


def _load_font(path: str | None, size: int, bold: bool = False):
    from PIL import ImageFont
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def _has_cjk(text: str) -> bool:
    return any(char_width(c) >= 1.0 for c in text)


def render_png(scene: Scene, out_png: str | Path, scale: float = 2.0) -> dict:
    from PIL import Image, ImageDraw
    fonts = find_fonts()
    W, H = int(scene.width * scale), int(scene.height * scale)
    img = Image.new("RGB", (W, H), _rgb(scene.background) or (255, 255, 255))
    dr = ImageDraw.Draw(img)
    font_cache: dict = {}

    def font_for(text, size, bold):
        kind = "cjk" if _has_cjk(text) else "latin"
        key = (kind, int(size * scale), bold)
        if key not in font_cache:
            path = fonts["cjk"] if kind == "cjk" else fonts["latin"]
            if path is None:
                path = fonts["latin"] or fonts["cjk"]
            font_cache[key] = _load_font(path, max(6, int(size * scale)), bold)
        return font_cache[key]

    def S(v):
        return v * scale

    for lay in scene.layers:
        for p in lay.prims:
            k = p["kind"]
            if k == "rect":
                fill = _rgb(p.get("fill"))
                stroke = _rgb(p.get("stroke"))
                sw = max(1, int(round(p.get("stroke_width", 1) * scale))) if stroke else 0
                box = [S(p["x"]), S(p["y"]), S(p["x"] + p["w"]), S(p["y"] + p["h"])]
                if p.get("rx", 0) > 0:
                    dr.rounded_rectangle(box, radius=S(p["rx"]), fill=fill, outline=stroke, width=sw)
                else:
                    dr.rectangle(box, fill=fill, outline=stroke, width=sw)
            elif k == "text":
                size = p.get("size", 16)
                lh = p.get("lh", 1.32)
                color = _rgb(p.get("color", "#1A1A1A")) or (26, 26, 26)
                anchor = p.get("anchor", "start")
                for i, line in enumerate(p["lines"]):
                    f = font_for(line, size, p.get("weight") == "bold")
                    y = p["y"] + i * size * lh
                    x = p["x"]
                    if anchor == "middle":
                        x -= estimate_width(line, size, p.get("weight") == "bold") / 2
                    elif anchor == "end":
                        x -= estimate_width(line, size, p.get("weight") == "bold")
                    dr.text((S(x), S(y)), line, font=f, fill=color)
            elif k in ("line", "polyline"):
                pts = [(p["x1"], p["y1"]), (p["x2"], p["y2"])] if k == "line" else p["points"]
                color = _rgb(p.get("color", "#333")) or (51, 51, 51)
                width = max(1, int(round(p.get("width", 2) * scale)))
                if p.get("dash"):
                    _draw_dashed(dr, [(S(x), S(y)) for x, y in pts], color, width, S(6), S(4))
                else:
                    dr.line([(S(x), S(y)) for x, y in pts], fill=color, width=width, joint="curve")
                arrow = p.get("arrow", "none")
                if arrow in ("end", "both"):
                    tri = _arrow_geom(*_line_endpoints(p))
                    dr.polygon([(S(x), S(y)) for x, y in tri], fill=color)
                if arrow == "both":
                    q = {"kind": "polyline", "points": list(reversed(pts))}
                    tri = _arrow_geom(*_line_endpoints(q))
                    dr.polygon([(S(x), S(y)) for x, y in tri], fill=color)
                if arrow == "inhibit":
                    (ax, ay), (bx, by) = _inhibit_geom(*_line_endpoints(p))
                    dr.line([(S(ax), S(ay)), (S(bx), S(by))], fill=color, width=width)
            elif k == "circle":
                fill = _rgb(p.get("fill"))
                stroke = _rgb(p.get("stroke"))
                sw = max(1, int(round(p.get("stroke_width", 1) * scale))) if stroke else 0
                box = [S(p["cx"] - p["r"]), S(p["cy"] - p["r"]), S(p["cx"] + p["r"]), S(p["cy"] + p["r"])]
                dr.ellipse(box, fill=fill, outline=stroke, width=sw)
            elif k == "polygon":
                dr.polygon([(S(x), S(y)) for x, y in p["points"]], fill=_rgb(p.get("fill")),
                           outline=_rgb(p.get("stroke")))
            elif k == "hatch":
                _draw_hatch(dr, p, S)
    img.save(out_png, "PNG", optimize=True)
    return {"png": str(out_png), "width": W, "height": H, "scale": scale,
            "fonts": fonts}


def _draw_dashed(dr, pts, color, width, dash, gap):
    for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
        L = math.hypot(x2 - x1, y2 - y1) or 1.0
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        d = 0.0
        while d < L:
            e = min(d + dash, L)
            dr.line([(x1 + ux * d, y1 + uy * d), (x1 + ux * e, y1 + uy * e)], fill=color, width=width)
            d += dash + gap


def _draw_hatch(dr, p, S):
    x, y, w, h = p["x"], p["y"], p["w"], p["h"]
    color = _rgb(p.get("color", "#333")) or (51, 51, 51)
    dr.rectangle([S(x), S(y), S(x + w), S(y + h)], fill=(255, 255, 255), outline=color, width=1)
    pattern = p.get("pattern", "solid")
    if pattern in ("hatch", "cross", "diag"):
        step = 7
        i = 0
        while i * step < w + h:
            a = (x + min(i * step, w), y + max(0, i * step - w))
            b = (x + max(0, i * step - h), y + min(i * step, h))
            dr.line([S(a[0]), S(a[1]), S(b[0]), S(b[1])], fill=color, width=2)
            i += 1
    if pattern == "cross":
        step = 9
        i = 0
        while i * step < w + h:
            a = (x + w - min(i * step, w), y + max(0, i * step - w))
            b = (x + w - max(0, i * step - h), y + min(i * step, h))
            dr.line([S(a[0]), S(a[1]), S(b[0]), S(b[1])], fill=color, width=2)
            i += 1
    if pattern == "dots":
        step = 8
        yy = y + 4
        row = 0
        while yy < y + h - 2:
            xx = x + 4 + (4 if row % 2 else 0)
            while xx < x + w - 2:
                dr.ellipse([S(xx - 1.4), S(yy - 1.4), S(xx + 1.4), S(yy + 1.4)], fill=color)
                xx += step
            yy += step
            row += 1


# ---------------------------------------------------------------------------
# export: SVG -> PNG / PDF with graceful degradation
# ---------------------------------------------------------------------------

def export_artifacts(scene: Scene, out_dir: str | Path, basename: str = "graphical_abstract",
                     scale: float = 2.0) -> dict:
    """Write <basename>.svg (always), .png and .pdf (best effort).

    Returns a report dict; never raises for missing optional tools.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / f"{basename}.svg"
    png_path = out_dir / f"{basename}.png"
    pdf_path = out_dir / f"{basename}.pdf"
    svg = render_svg(scene)
    svg_path.write_text(svg, encoding="utf-8")
    report = {"svg": str(svg_path), "png": None, "pdf": None, "png_route": None,
              "pdf_route": None, "warnings": []}

    # 1) PNG: Pillow first (deterministic, no external tool)
    try:
        info = render_png(scene, png_path, scale=scale)
        report["png"] = str(png_path)
        report["png_route"] = "pillow"
        report["png_size"] = [info["width"], info["height"]]
    except Exception as exc:  # Pillow missing
        report["warnings"].append(f"pillow_unavailable: {exc}")

    # 2) PNG via external SVG rasteriser
    if report["png"] is None:
        for tool, cmd in (("rsvg-convert", ["rsvg-convert", "-z", "2", "-o", str(png_path), str(svg_path)]),
                          ("inkscape", ["inkscape", str(svg_path), "--export-type=png",
                                        f"--export-filename={png_path}", "--export-dpi=192"]),
                          ("magick", ["magick", str(svg_path), str(png_path)]),
                          ("convert", ["convert", str(svg_path), str(png_path)])):
            if shutil.which(tool):
                try:
                    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
                    if png_path.exists() and png_path.stat().st_size > 0:
                        report["png"] = str(png_path)
                        report["png_route"] = tool
                        break
                except Exception as exc:
                    report["warnings"].append(f"{tool}_failed: {exc}")

    # 3) PDF: vector first (cairosvg / rsvg-convert / inkscape), then raster fallback
    try:
        import cairosvg  # type: ignore
        cairosvg.svg2pdf(bytestring=svg.encode("utf-8"), write_to=str(pdf_path))
        if pdf_path.exists() and pdf_path.stat().st_size > 0:
            report["pdf"] = str(pdf_path)
            report["pdf_route"] = "cairosvg(vector)"
    except Exception:
        pass
    if report["pdf"] is None:
        for tool, cmd in (("rsvg-convert", ["rsvg-convert", "-f", "pdf", "-o", str(pdf_path), str(svg_path)]),
                          ("inkscape", ["inkscape", str(svg_path), "--export-type=pdf",
                                        f"--export-filename={pdf_path}"])):
            if shutil.which(tool):
                try:
                    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
                    if pdf_path.exists() and pdf_path.stat().st_size > 0:
                        report["pdf"] = str(pdf_path)
                        report["pdf_route"] = f"{tool}(vector)"
                        break
                except Exception as exc:
                    report["warnings"].append(f"{tool}_pdf_failed: {exc}")
    if report["pdf"] is None and report["png"]:
        try:
            from PIL import Image
            img = Image.open(report["png"]).convert("RGB")
            img.save(pdf_path, "PDF", resolution=150.0)
            report["pdf"] = str(pdf_path)
            report["pdf_route"] = "pillow(raster_fallback)"
            report["warnings"].append("pdf is a raster fallback of the PNG; vector PDF needs cairosvg/rsvg/inkscape")
        except Exception as exc:
            report["warnings"].append(f"pdf_fallback_failed: {exc}")

    # 4) text stays editable in the SVG source
    report["svg_text_elements"] = svg.count("<text ")
    report["svg_layers"] = svg.count('data-layer="')
    report["svg_data_refs"] = svg.count("data-ref=")
    report["svg_bytes"] = len(svg.encode("utf-8"))
    return report


if __name__ == "__main__":
    import argparse
    import json
    ap = argparse.ArgumentParser(description="self-test of gfxlib (draws a tiny sample scene)")
    ap.add_argument("--out", default="gfxlib_selftest")
    a = ap.parse_args()
    sc = Scene(600, 300, title="gfxlib self-test")
    L = sc.layer("layer-demo")
    L.add({"kind": "rect", "x": 20, "y": 20, "w": 260, "h": 120, "fill": "#EEF4FB",
           "stroke": "#2F6DB3", "stroke_width": 2, "rx": 10, "id": "panel-demo"})
    L.add({"kind": "text", "x": 36, "y": 34, "lines": wrap_text("Editable text stays live in SVG; PNG via Pillow.", 18, 220),
           "size": 18, "color": "#1A1A1A"})
    L.add({"kind": "line", "x1": 300, "y1": 80, "x2": 430, "y2": 80, "color": "#333", "width": 2, "arrow": "end"})
    L.add({"kind": "circle", "cx": 480, "cy": 80, "r": 20, "fill": "#E69F00", "stroke": "#333"})
    rep = export_artifacts(sc, a.out)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
