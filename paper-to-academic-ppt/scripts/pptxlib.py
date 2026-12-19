#!/usr/bin/env python3
"""pptxlib.py — dependency-light PPTX inspection, text fitting and deck building.

* Inspection / validation use only the Python standard library (zipfile + XML).
* Building uses python-pptx when importable (preserves the template's master,
  layouts, theme, notes master and placeholder inheritance); if python-pptx is
  missing the module tries a quiet pip install, and as a last resort writes a
  minimal standalone OOXML deck (no template inheritance; reported honestly).

All geometry is in EMU (1 inch = 914400 EMU, 1 pt = 12700 EMU).
"""
from __future__ import annotations

import io
import json
import math
import re
import struct
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

EMU_IN = 914400
EMU_PT = 12700
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


# ---------------------------------------------------------------------------
# text metrics (CJK aware; deterministic)
# ---------------------------------------------------------------------------

def char_width_em(ch: str) -> float:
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


def text_width_pt(text: str, pt: float, bold: bool = False) -> float:
    w = sum(char_width_em(c) for c in text) * pt
    return w * (1.05 if bold else 1.0)


def wrap_pt(text: str, pt: float, width_pt: float, bold: bool = False) -> list[str]:
    if not text:
        return [""]
    tokens: list[str] = []
    buf = ""
    for ch in text:
        if ch == "\n":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append("\n")
            continue
        if char_width_em(ch) >= 1.0 or ch == " ":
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
        if text_width_pt(cand.rstrip(), pt, bold) <= width_pt or not cur:
            cur = cand
        else:
            lines.append(cur.rstrip())
            cur = tok.lstrip() if tok == " " else tok
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [""]


def fit_paragraphs(paragraphs: list[str], width_emu: float, height_emu: float,
                   start_pt: float = 20, min_pt: float = 12,
                   bold: bool = False, space_after: float = 6.0,
                   line_factor: float = 1.22, inset_pt: float = 7.2) -> dict:
    """Largest font size in [min_pt, start_pt] whose wrapped text fits the box."""
    width_pt = width_emu / EMU_PT - 2 * inset_pt
    height_pt = height_emu / EMU_PT - 2 * inset_pt
    size = float(start_pt)
    while size >= min_pt - 1e-6:
        total = 0.0
        lines = []
        for para in paragraphs:
            ll = wrap_pt(para, size, max(20.0, width_pt), bold)
            lines.append(len(ll))
            total += len(ll) * size * line_factor + space_after
        if total <= height_pt:
            return {"pt": round(size, 1), "fits": True, "height_pt": round(total, 1),
                    "available_pt": round(height_pt, 1), "lines": lines}
        size -= 1.0
    total = 0.0
    lines = []
    for para in paragraphs:
        ll = wrap_pt(para, min_pt, max(20.0, width_pt), bold)
        lines.append(len(ll))
        total += len(ll) * min_pt * line_factor + space_after
    return {"pt": min_pt, "fits": False, "height_pt": round(total, 1),
            "available_pt": round(height_pt, 1), "lines": lines}


def fit_title(title: str, width_emu: float, height_emu: float,
              start_pt: float = 32, min_pt: float = 18, bold: bool = True) -> dict:
    return fit_paragraphs([title], width_emu, height_emu, start_pt=start_pt, min_pt=min_pt,
                          bold=bold, space_after=0.0, line_factor=1.15)


def find_fonts() -> dict:
    """Locate a Latin + CJK font for Pillow previews."""
    import os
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
    env_cjk = os.environ.get("PPT_CJK_FONT")
    env_latin = os.environ.get("PPT_LATIN_FONT")
    cjk = env_cjk if env_cjk and Path(env_cjk).exists() else None
    latin = env_latin if env_latin and Path(env_latin).exists() else None
    for p in cands_cjk:
        if cjk is None and Path(p).exists():
            cjk = p
    for p in cands_latin:
        if latin is None and Path(p).exists():
            latin = p
    return {"latin": latin, "cjk": cjk}


# ---------------------------------------------------------------------------
# image size / aspect fit
# ---------------------------------------------------------------------------

def image_size(path: str | Path) -> tuple[int, int] | None:
    try:
        p = Path(path)
        with p.open("rb") as f:
            head = f.read(32)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", head[16:24])
                return int(w), int(h)
            if head[:2] == b"\xff\xd8":
                f.seek(2)
                data = f.read()
                i = 0
                while i < len(data) - 9:
                    if data[i] != 0xFF:
                        i += 1
                        continue
                    marker = data[i + 1]
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                        h, w = struct.unpack(">HH", data[i + 5:i + 9])
                        return int(w), int(h)
                    if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                        i += 2
                    else:
                        seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
                        i += 2 + seg_len
    except Exception:
        pass
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None


def aspect_fit(src_w: float, src_h: float, box_w: float, box_h: float) -> tuple[float, float, float]:
    if src_w <= 0 or src_h <= 0:
        return box_w, box_h, 1.0
    scale = min(box_w / src_w, box_h / src_h)
    return src_w * scale, src_h * scale, scale


# ---------------------------------------------------------------------------
# inspection (stdlib only)
# ---------------------------------------------------------------------------

def _rels(z: zipfile.ZipFile, part: str) -> dict:
    """part='ppt/slides/slide1.xml' -> {rId: {'type':..., 'target':...}}"""
    p = Path(part)
    rels_name = str(p.parent / "_rels" / (p.name + ".rels"))
    out: dict = {}
    if rels_name not in z.namelist():
        return out
    root = ET.fromstring(z.read(rels_name))
    for rel in root.findall(REL + "Relationship"):
        out[rel.get("Id")] = {"type": rel.get("Type", ""), "target": rel.get("Target", ""),
                              "mode": rel.get("TargetMode", "")}
    return out


def _resolve_target(base_part: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    base = Path(base_part).parent
    parts = []
    for seg in (str(base) + "/" + target).split("/"):
        if seg == "..":
            if parts:
                parts.pop()
        elif seg in ("", "."):
            continue
        else:
            parts.append(seg)
    return "/".join(parts)


def _xfrm(el) -> dict | None:
    xfrm = el.find(P + "spPr/" + A + "xfrm")
    if xfrm is None:
        xfrm = el.find(A + "xfrm")
    if xfrm is None:
        xfrm = el.find(P + "xfrm")  # graphicFrame (native tables) stores p:xfrm directly
    if xfrm is None:
        return None
    off = xfrm.find(A + "off")
    ext = xfrm.find(A + "ext")
    if off is None or ext is None:
        return None
    try:
        return {"x": int(off.get("x")), "y": int(off.get("y")),
                "w": int(ext.get("cx")), "h": int(ext.get("cy")),
                "rot": int(xfrm.get("rot", "0"))}
    except Exception:
        return None


def _placeholders(sp_tree) -> list[dict]:
    out = []
    for sp in sp_tree.findall(P + "sp"):
        nv = sp.find(P + "nvSpPr")
        if nv is None:
            continue
        ph = nv.find(P + "nvPr/" + P + "ph")
        if ph is None:
            continue
        cnv = nv.find(P + "cNvPr")
        geom = _xfrm(sp) or {}
        body = sp.find(P + "txBody")
        empty = body is not None and len(body.findall(A + "p")) <= 1 and not "".join(
            t.text or "" for t in body.iter(A + "t")).strip()
        out.append({"name": cnv.get("name") if cnv is not None else "",
                    "type": ph.get("type", "body"), "idx": str(ph.get("idx", "0")),
                    "x": geom.get("x"), "y": geom.get("y"), "w": geom.get("w"), "h": geom.get("h"),
                    "empty": empty})
    return out


def _font_sizes(el) -> dict:
    """Extract first-level default font sizes (pt) from a txStyles-ish element."""
    out = {}
    for tag, key in (("titleStyle", "title"), ("bodyStyle", "body"), ("otherStyle", "other")):
        st = el.find(P + tag)
        if st is None:
            continue
        lvl = st.find(A + "lvl1pPr")
        if lvl is None:
            continue
        d = lvl.find(A + "defRPr")
        if d is not None and d.get("sz"):
            out[key] = int(d.get("sz")) / 100.0
    return out


def _theme(z: zipfile.ZipFile, theme_part: str) -> dict:
    out = {"fonts": {}, "colors": {}, "part": theme_part}
    if theme_part not in z.namelist():
        return out
    root = ET.fromstring(z.read(theme_part))
    fs = root.find(A + "themeElements/" + A + "fontScheme")
    if fs is not None:
        for tag, key in (("majorFont", "major"), ("minorFont", "minor")):
            f = fs.find(A + tag + "/" + A + "latin")
            if f is not None:
                out["fonts"][key] = f.get("typeface")
    cs = root.find(A + "themeElements/" + A + "clrScheme")
    if cs is not None:
        for child in cs:
            name = child.tag.split("}")[-1]
            v = None
            for sub in child:
                v = sub.get("val") or sub.get("lastClr")
                if v:
                    break
            out["colors"][name] = v
    return out


def inspect_pptx(path: str | Path) -> dict:
    """Return a profile of a pptx: size, masters, layouts, theme, slides, notes."""
    path = Path(path)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        pres = ET.fromstring(z.read("ppt/presentation.xml"))
        sld_sz = pres.find(P + "sldSz")
        size = {"cx": int(sld_sz.get("cx")), "cy": int(sld_sz.get("cy")),
                "width_in": round(int(sld_sz.get("cx")) / EMU_IN, 2),
                "height_in": round(int(sld_sz.get("cy")) / EMU_IN, 2)}
        pres_rels = _rels(z, "ppt/presentation.xml")
        masters = []
        for mid in pres.findall(P + "sldMasterIdLst/" + P + "sldMasterId"):
            rid = mid.get(R + "id")
            target = pres_rels.get(rid, {}).get("target", "")
            mpart = _resolve_target("ppt/presentation.xml", target)
            if mpart not in names:
                continue
            mroot = ET.fromstring(z.read(mpart))
            mrels = _rels(z, mpart)
            theme_part = None
            for r in mrels.values():
                if r["type"].endswith("/theme"):
                    theme_part = _resolve_target(mpart, r["target"])
            layouts = []
            for lid in mroot.findall(P + "sldLayoutIdLst/" + P + "sldLayoutId"):
                lrid = lid.get(R + "id")
                ltarget = mrels.get(lrid, {}).get("target", "")
                lpart = _resolve_target(mpart, ltarget)
                if lpart not in names:
                    continue
                lroot = ET.fromstring(z.read(lpart))
                csld = lroot.find(P + "cSld")
                sp_tree = csld.find(P + "spTree") if csld is not None else None
                layouts.append({"part": lpart, "name": csld.get("name") if csld is not None else "",
                                "type": lroot.get("type", ""),
                                "placeholders": _placeholders(sp_tree) if sp_tree is not None else []})
            csld = mroot.find(P + "cSld")
            sp_tree = csld.find(P + "spTree") if csld is not None else None
            master_entry = {"part": mpart,
                            "placeholders": _placeholders(sp_tree) if sp_tree is not None else [],
                            "layouts": layouts,
                            "font_sizes": _font_sizes(mroot.find(P + "txStyles")) if mroot.find(P + "txStyles") is not None else {},
                            "theme": _theme(z, theme_part) if theme_part else {}}
            _fill_layout_geometry(master_entry)
            masters.append(master_entry)
        # slides
        layout_ph_geom = {l["part"]: l.get("placeholders", [])
                          for m in masters for l in m["layouts"]}
        slides = []
        for sid in pres.findall(P + "sldIdLst/" + P + "sldId"):
            rid = sid.get(R + "id")
            target = pres_rels.get(rid, {}).get("target", "")
            spart = _resolve_target("ppt/presentation.xml", target)
            if spart not in names:
                continue
            sroot = ET.fromstring(z.read(spart))
            srels = _rels(z, spart)
            layout_part = None
            notes_part = None
            for r in srels.values():
                if r["type"].endswith("/slideLayout"):
                    layout_part = _resolve_target(spart, r["target"])
                elif r["type"].endswith("/notesSlide"):
                    notes_part = _resolve_target(spart, r["target"])
            csld = sroot.find(P + "cSld")
            sp_tree = csld.find(P + "spTree") if csld is not None else None
            shapes = []
            if sp_tree is not None:
                for sp in sp_tree.findall(P + "sp"):
                    nv = sp.find(P + "nvSpPr")
                    cnv = nv.find(P + "cNvPr") if nv is not None else None
                    ph = nv.find(P + "nvPr/" + P + "ph") if nv is not None else None
                    geom = _xfrm(sp) or {}
                    if ph is not None and not all(geom.get(k) is not None
                                                  for k in ("x", "y", "w", "h")):
                        lphs = layout_ph_geom.get(layout_part, [])
                        match = next((lp for lp in lphs if lp.get("idx") == str(ph.get("idx", ""))
                                      and lp.get("w")), None)
                        if match is None:
                            match = next((lp for lp in lphs if lp.get("type") == ph.get("type", "body")
                                          and lp.get("w")), None)
                        if match:
                            geom = {k: (geom.get(k) if geom.get(k) is not None else match.get(k))
                                    for k in ("x", "y", "w", "h", "rot")}
                    body = sp.find(P + "txBody")
                    text = ""
                    paras: list[str] = []
                    sizes: list[float] = []
                    if body is not None:
                        for para in body.findall(A + "p"):
                            ptxt = "".join(t.text or "" for t in para.iter(A + "t"))
                            paras.append(ptxt)
                            for rpr in para.iter(A + "rPr"):
                                if rpr.get("sz"):
                                    sizes.append(int(rpr.get("sz")) / 100.0)
                        text = "\n".join(p for p in paras if p)
                    shapes.append({"kind": "sp", "name": cnv.get("name") if cnv is not None else "",
                                   "ph_type": ph.get("type") if ph is not None else None,
                                   "ph_idx": str(ph.get("idx", "")) if ph is not None else None,
                                   "text": text, "paragraphs": paras,
                                   "font_sizes": sorted(set(sizes)),
                                   "x": geom.get("x"), "y": geom.get("y"),
                                   "w": geom.get("w"), "h": geom.get("h")})
                for pic in sp_tree.findall(P + "pic"):
                    nv = pic.find(P + "nvPicPr")
                    cnv = nv.find(P + "cNvPr") if nv is not None else None
                    blip = pic.find(P + "blipFill/" + A + "blip")
                    embed = blip.get(R + "embed") if blip is not None else None
                    media = None
                    if embed and embed in srels:
                        media = _resolve_target(spart, srels[embed]["target"])
                    geom = _xfrm(pic) or {}
                    shapes.append({"kind": "pic", "name": cnv.get("name") if cnv is not None else "",
                                   "media": media, "x": geom.get("x"), "y": geom.get("y"),
                                   "w": geom.get("w"), "h": geom.get("h"),
                                   "crop": _pic_crop(pic)})
                for gf in sp_tree.findall(P + "graphicFrame"):
                    nv = gf.find(P + "nvGraphicFramePr")
                    cnv = nv.find(P + "cNvPr") if nv is not None else None
                    text = "\n".join(t.text or "" for t in gf.iter(A + "t"))
                    geom = _xfrm(gf) or {}
                    shapes.append({"kind": "table", "name": cnv.get("name") if cnv is not None else "",
                                   "text": text, "x": geom.get("x"), "y": geom.get("y"),
                                   "w": geom.get("w"), "h": geom.get("h")})
            notes = ""
            if notes_part and notes_part in names:
                nroot = ET.fromstring(z.read(notes_part))
                notes = "\n".join(t.text or "" for t in nroot.iter(A + "t")).strip()
            slides.append({"part": spart, "layout_part": layout_part, "notes": notes,
                           "shapes": shapes})
        # layout name map
        layout_names = {}
        for m in masters:
            for l in m["layouts"]:
                layout_names[l["part"]] = l["name"]
        for s in slides:
            s["layout_name"] = layout_names.get(s["layout_part"], "")
        return {"file": str(path), "size": size, "masters": masters, "slides": slides,
                "slide_count": len(slides),
                "layout_names": layout_names,
                "theme_parts": [m["theme"].get("part") for m in masters if m.get("theme")],
                "notes_slides": sum(1 for s in slides if s["notes"])}


def _fill_layout_geometry(master: dict) -> None:
    """Layout placeholders often inherit position/size from the master placeholder."""
    by_type = {}
    for ph in master.get("placeholders", []):
        if ph.get("w"):
            by_type.setdefault(ph["type"], ph)
    alias = {"ctrTitle": "title", "title": "title", "subTitle": "body", "body": "body",
             "obj": "body", "pic": "body", "chart": "body", "tbl": "body", "dt": "dt",
             "ftr": "ftr", "sldNum": "sldNum"}
    for l in master.get("layouts", []):
        for ph in l.get("placeholders", []):
            if ph.get("w"):
                continue
            src = by_type.get(ph["type"]) or by_type.get(alias.get(ph["type"], ""))
            if src and src.get("w"):
                for k in ("x", "y", "w", "h"):
                    ph[k] = src.get(k)


def _pic_crop(pic) -> dict | None:
    src = pic.find(P + "blipFill/" + A + "srcRect")
    if src is None:
        return None
    return {k: int(src.get(k, "0")) for k in ("l", "t", "r", "b")}


# ---------------------------------------------------------------------------
# building with python-pptx
# ---------------------------------------------------------------------------

def _import_pptx():
    try:
        import pptx  # noqa: F401
        from pptx import Presentation  # noqa: F401
        from pptx.util import Pt, Emu  # noqa: F401
        from pptx.enum.text import PP_ALIGN  # noqa: F401
        return True
    except Exception:
        return False


def _try_install_pptx() -> bool:
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                            "python-pptx"], capture_output=True, timeout=180)
        return r.returncode == 0 and _import_pptx()
    except Exception:
        return False


def remove_all_slides(prs) -> int:
    sldIdLst = prs.slides._sldIdLst
    n = 0
    for sldId in list(sldIdLst):
        rId = sldId.rId
        prs.part.drop_rel(rId)
        sldIdLst.remove(sldId)
        n += 1
    return n


def find_layout(prs, name: str | None, type_hint: str | None = None):
    layouts = list(prs.slide_layouts)
    if name:
        for l in layouts:
            if l.name.strip().lower() == name.strip().lower():
                return l
        for l in layouts:
            if name.strip().lower() in l.name.strip().lower() or l.name.strip().lower() in name.strip().lower():
                return l
    hints = {
        "title": ["title slide", "title"],
        "section": ["section header", "section"],
        "content": ["title and content", "content"],
        "two": ["two content", "comparison"],
        "image": ["picture with caption", "content with caption", "image"],
        "blank": ["blank"],
        "closing": ["title slide", "title only", "section header"],
    }
    for h in hints.get(type_hint or "", []):
        for l in layouts:
            if h in l.name.strip().lower():
                return l
    return layouts[0] if layouts else None


def _ph(slide, ph_type=None, idx=None):
    for sh in slide.placeholders:
        try:
            t = str(sh.placeholder_format.type).split(".")[-1].split(" ")[0].upper()
            i = str(sh.placeholder_format.idx)
        except Exception:
            continue
        if ph_type is not None and t == ph_type.upper() and (idx is None or i == str(idx)):
            return sh
        if ph_type is None and idx is not None and i == str(idx):
            return sh
    return None


def _title_ph(slide):
    try:
        if slide.shapes.title is not None:
            return slide.shapes.title
    except Exception:
        pass
    for sh in slide.placeholders:
        try:
            t = str(sh.placeholder_format.type)
            if "TITLE" in t:
                return sh
        except Exception:
            pass
    return None


def _subtitle_ph(slide):
    for sh in slide.placeholders:
        try:
            t = str(sh.placeholder_format.type)
            i = sh.placeholder_format.idx
        except Exception:
            continue
        if "SUBTITLE" in t:
            return sh
        if i == 1 and "TITLE" not in t:
            return sh
    return None


def _body_phs(slide) -> list:
    """Return all body/object/content/picture placeholders sorted left-to-right."""
    found = []
    for sh in slide.placeholders:
        try:
            t = str(sh.placeholder_format.type)
            i = sh.placeholder_format.idx
        except Exception:
            continue
        if any(k in t for k in ("BODY", "OBJECT", "CONTENT", "PICTURE", "CHART", "TABLE")):
            found.append(sh)
        elif i >= 1 and not any(k in t for k in ("TITLE", "SUBTITLE", "FOOTER", "SLIDE_NUMBER", "DATE")):
            found.append(sh)
    found.sort(key=lambda s: (int(s.left), int(s.top)))
    return found


def _body_ph(slide):
    phs = _body_phs(slide)
    return phs[0] if phs else None


def _footer_ph(slide):
    for sh in slide.placeholders:
        try:
            t = str(sh.placeholder_format.type)
        except Exception:
            continue
        if "FOOTER" in t or "FTR" in t.upper():
            return sh
    return None


def _slidenum_ph(slide):
    for sh in slide.placeholders:
        try:
            t = str(sh.placeholder_format.type)
        except Exception:
            continue
        if "SLIDE_NUMBER" in t or "SLDNUM" in t.upper():
            return sh
    return None


def _remove_unused_placeholders(slide, used_ids: set[int]) -> int:
    """Remove empty unused content/subtitle placeholders so no 'Click to add text' ghosts appear."""
    removed = 0
    for sh in list(slide.placeholders):
        if sh.shape_id in used_ids:
            continue
        try:
            t = str(sh.placeholder_format.type)
        except Exception:
            continue
        if any(k in t for k in ("FOOTER", "SLIDE_NUMBER", "DATE")):
            continue
        txt = ""
        try:
            if sh.has_text_frame:
                txt = sh.text_frame.text.strip()
        except Exception:
            pass
        if not txt:
            sp = sh._element
            parent = sp.getparent()
            if parent is not None:
                parent.remove(sp)
                removed += 1
    return removed


def _parse_hex_rgb(val: str | None, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    if not val:
        return fallback
    s = re.sub(r"[^0-9A-Fa-f]", "", str(val))
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    return fallback


def _theme_colors(template_profile: dict | None) -> dict[str, tuple[int, int, int]]:
    colors = {}
    for m in (template_profile or {}).get("masters", []):
        tc = m.get("theme_colors") or m.get("colors") or {}
        if tc:
            colors = tc
            break
    accent = _parse_hex_rgb(colors.get("accent1"), (30, 58, 95))
    accent2 = _parse_hex_rgb(colors.get("accent2"), (42, 123, 136))
    dark = _parse_hex_rgb(colors.get("dk1") or colors.get("dk2"), (31, 41, 55))
    muted = (96, 108, 124)
    # soft tint of accent for callout/table alternating rows
    tint = (min(255, int(accent[0] * 0.10 + 230)),
            min(255, int(accent[1] * 0.10 + 230)),
            min(255, int(accent[2] * 0.10 + 230)))
    return {"accent": accent, "accent2": accent2, "dark": dark, "muted": muted, "tint": tint}


def _add_formatted_runs(p, text: str, pt: float, bold: bool = False, color=None):
    """Support **bold lead-in** inline segments cleanly."""
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    parts = re.split(r"(\*\*[^*]+\*\*)", text)
    for part in parts:
        if not part:
            continue
        is_b = bold or (part.startswith("**") and part.endswith("**") and len(part) > 4)
        clean = part[2:-2] if (part.startswith("**") and part.endswith("**") and len(part) > 4) else part
        run = p.add_run()
        run.text = clean
        run.font.size = Pt(pt)
        if is_b:
            run.font.bold = True
        if color is not None:
            run.font.color.rgb = RGBColor(*color)


def _set_text_frame(tf, paragraphs: list, pt: float, align=None, bold=False, color=None, space_after_pt: float = 6.0):
    from pptx.util import Pt
    tf.clear()
    for i, item in enumerate(paragraphs):
        if isinstance(item, dict):
            text = str(item.get("text", ""))
            level = int(item.get("level", 0) or 0)
        else:
            text = str(item)
            level = 0
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        _add_formatted_runs(p, text, pt=max(10.0, pt - (2.0 if level > 0 else 0.0)), bold=bold, color=color)
        p.space_after = Pt(space_after_pt)
        p.level = max(0, min(2, level))
        if align is not None:
            p.alignment = align
    tf.word_wrap = True


def profile_layout(template_profile: dict, layout_name: str) -> dict:
    for m in (template_profile or {}).get("masters", []):
        for l in m.get("layouts", []):
            if l["name"].strip().lower() == (layout_name or "").strip().lower():
                return l
    return {}


def _content_box(prs, slide, lprof, template_profile) -> tuple[int, int, int, int]:
    """Content area for a textbox fallback / picture: layout body placeholder or margins."""
    for ph in (lprof or {}).get("placeholders", []):
        if ph.get("type") in ("body", "obj", "pic", "chart", "tbl", "dt") and ph.get("w"):
            return ph["x"], ph["y"], ph["w"], ph["h"]
    W = prs.slide_width
    H = prs.slide_height
    mx = int(W * 0.06)
    return mx, int(H * 0.22), W - 2 * mx, int(H * 0.64)


def _resolve_visual_path(img: str, assets_dir: Path, work_dir: Path | None) -> Path | None:
    cands = [assets_dir / img]
    if work_dir is not None:
        cands.append(work_dir / img)
        cands.append(work_dir / "extracted_figures" / Path(img).name)
    cands.append(Path(img))
    for c in cands:
        if c.exists() and c.is_file():
            return c
    return None


def _render_native_table(slide, tbl_spec: dict, box: tuple[int, int, int, int],
                         colors: dict, min_pt: float) -> dict:
    """Render a structured table as an editable native PPTX table inside box."""
    from pptx.util import Emu, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN

    headers = [str(h) for h in (tbl_spec.get("headers") or [])]
    rows = [[str(c) for c in r] for r in (tbl_spec.get("rows") or [])]
    if not headers and not rows:
        return {}
    ncols = max(len(headers), max((len(r) for r in rows), default=0))
    if ncols == 0:
        return {}
    nrows = (1 if headers else 0) + len(rows)
    bx, by, bw, bh = box
    cap = tbl_spec.get("caption")
    cap_h = int(0.32 * EMU_IN) if cap else 0
    avail_h = max(int(0.8 * EMU_IN), bh - cap_h - int(0.06 * EMU_IN))
    # estimate row height and font size cleanly
    t_pt = max(min_pt - 1, min(13.0, 13.0 if nrows <= 6 else 11.0))
    row_h = min(int(0.62 * EMU_IN), int(avail_h / max(1, nrows)))
    th = min(avail_h, row_h * nrows)
    ty = by + max(0, int((avail_h - th) * 0.25))

    shape = slide.shapes.add_table(nrows, ncols, Emu(bx), Emu(ty), Emu(bw), Emu(th))
    tbl = shape.table
    # Content-proportional column widths (prevents cramping long metric/label columns)
    max_lens = []
    for c in range(ncols):
        lens = [len(headers[c]) if c < len(headers) else 4]
        lens += [len(r[c]) if c < len(r) else 2 for r in rows]
        max_lens.append(max(6, min(36, max(lens))))
    tot_len = sum(max_lens)
    for c in range(ncols):
        tbl.columns[c].width = Emu(int(bw * max_lens[c] / tot_len))

    r_idx = 0
    if headers:
        for c in range(ncols):
            cell = tbl.cell(0, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor(*colors["accent"])
            tf = cell.text_frame
            tf.clear()
            tf.word_wrap = True
            p = tf.paragraphs[0]
            run = p.add_run()
            run.text = headers[c] if c < len(headers) else ""
            run.font.size = Pt(t_pt)
            run.font.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
            p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER
        r_idx = 1

    for ri, row in enumerate(rows):
        fill_rgb = colors["tint"] if ri % 2 == 1 else (255, 255, 255)
        for c in range(ncols):
            cell = tbl.cell(r_idx + ri, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor(*fill_rgb)
            tf = cell.text_frame
            tf.clear()
            tf.word_wrap = True
            p = tf.paragraphs[0]
            run = p.add_run()
            run.text = row[c] if c < len(row) else ""
            run.font.size = Pt(max(10.0, t_pt - 0.5))
            run.font.color.rgb = RGBColor(*colors["dark"])
            p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER

    if cap:
        ctop = min(by + bh - cap_h, ty + th + int(0.05 * EMU_IN))
        cb = slide.shapes.add_textbox(Emu(bx), Emu(ctop), Emu(bw), Emu(cap_h))
        _set_text_frame(cb.text_frame, [cap], max(9.5, min_pt - 2), color=colors["muted"], space_after_pt=2.0)
    return {"rows": nrows, "cols": ncols, "font_pt": t_pt, "placed_emu": [bx, ty, bw, th]}


def build_deck(template_path: str | Path, plan: dict, out_pptx: str | Path,
               assets_dir: str | Path, template_profile: dict | None = None,
               build_report: dict | None = None, work_dir: str | Path | None = None) -> dict:
    """Build an academic PPTX from template + deck_plan using python-pptx (zero-overlap layout)."""
    if not _import_pptx():
        if not _try_install_pptx():
            return build_minimal_deck(plan, out_pptx, assets_dir)
    from pptx import Presentation
    from pptx.util import Emu, Pt
    from pptx.enum.text import PP_ALIGN
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.dml.color import RGBColor

    template_path = Path(template_path)
    out_pptx = Path(out_pptx)
    assets_dir = Path(assets_dir)
    wdir = Path(work_dir) if work_dir else None
    prs = Presentation(str(template_path))
    report = {"builder": "python-pptx", "template": str(template_path), "slides": [],
              "removed_template_slides": 0, "warnings": [], "fallbacks": []}
    report["removed_template_slides"] = remove_all_slides(prs)
    if template_profile is None:
        template_profile = inspect_pptx(template_path)
    colors = _theme_colors(template_profile)
    master = template_profile["masters"][0] if template_profile.get("masters") else {}
    default_title_pt = master.get("font_sizes", {}).get("title", 30) or 30
    default_body_pt = master.get("font_sizes", {}).get("body", 19) or 19
    title_pt_start = float(plan.get("title_pt") or min(default_title_pt, 30))
    body_pt_start = float(plan.get("body_pt") or min(default_body_pt, 19))
    min_pt = float(plan.get("min_pt") or 12)
    page_numbers = plan.get("page_numbers", True)
    footer_text = plan.get("footer_text")
    W, H = int(prs.slide_width), int(prs.slide_height)

    for i, spec in enumerate(plan.get("slides", []), start=1):
        role = (spec.get("role") or "").strip().lower()
        layout = find_layout(prs, spec.get("layout"), spec.get("layout_type"))
        if layout is None:
            report["warnings"].append(f"slide {i}: no layout found; using first layout")
            layout = prs.slide_layouts[0]
        slide = prs.slides.add_slide(layout)
        used_ids: set[int] = set()
        srep = {"index": i, "role": role, "layout": layout.name, "title_pt": None, "body_pt": None,
                "placeholders_filled": [], "fallback_textbox": False, "pictures": [],
                "table": None, "callout": False, "citation": False, "layout_mode": "single",
                "removed_ghost_placeholders": 0, "notes": False, "page_number": False}

        # 1. Title (with 15% safety headroom for cross-font LibreOffice rendering)
        title = spec.get("title", "")
        tph = _title_ph(slide)
        if tph is not None:
            tbox = (int(tph.left), int(tph.top), int(tph.width), int(tph.height))
        else:
            tbox = (int(W * 0.06), int(H * 0.04), int(W * 0.88), int(H * 0.13))
        tfit = fit_title(title, tbox[2], int(tbox[3] * 0.86), start_pt=title_pt_start, min_pt=max(16, min_pt))
        if tph is not None:
            tph.left, tph.top, tph.width, tph.height = [Emu(v) for v in tbox]
            _set_text_frame(tph.text_frame, [title], tfit["pt"], bold=True, space_after_pt=2.0)
            srep["placeholders_filled"].append("title")
            used_ids.add(tph.shape_id)
        else:
            tb = slide.shapes.add_textbox(Emu(tbox[0]), Emu(tbox[1]), Emu(tbox[2]), Emu(tbox[3]))
            _set_text_frame(tb.text_frame, [title], tfit["pt"], bold=True, space_after_pt=2.0)
            srep["fallback_textbox"] = True
        srep["title_pt"] = tfit["pt"]
        srep["title_fit"] = tfit

        # 2. Subtitle (title slide)
        subtitle = spec.get("subtitle", "")
        if subtitle:
            sph = _subtitle_ph(slide)
            if sph is not None:
                _set_text_frame(sph.text_frame, [subtitle], max(14, min(title_pt_start - 10, 19)),
                                color=colors["muted"], space_after_pt=4.0)
                srep["placeholders_filled"].append("subtitle")
                used_ids.add(sph.shape_id)
            else:
                sb = slide.shapes.add_textbox(Emu(int(W * 0.06)), Emu(int(H * 0.62)),
                                              Emu(int(W * 0.88)), Emu(int(0.85 * EMU_IN)))
                _set_text_frame(sb.text_frame, [subtitle], 18, color=colors["muted"], space_after_pt=4.0)
                srep["fallback_textbox"] = True

        # 3. Bottom chrome reservation (footer, citation, callout) -> guarantees zero overlap
        footer_top = int(H * 0.925)
        citation = (spec.get("citation") or "").strip()
        callout = (spec.get("callout") or "").strip()
        citation_top = int(H * 0.882) if citation else footer_top
        callout_h = int(H * 0.082)
        callout_top = (citation_top - callout_h - int(H * 0.012)) if callout else citation_top
        content_bottom = callout_top - int(H * 0.018)

        # 4. Prepare bullets + visuals + table
        lprof = profile_layout(template_profile, layout.name)
        raw_bullets = spec.get("bullets", []) or []
        bullet_items = []
        bullet_plain = []
        for b in raw_bullets:
            if isinstance(b, dict):
                txt = str(b.get("text", "")).strip()
                if txt:
                    bullet_items.append({"text": txt, "level": int(b.get("level", 0) or 0)})
                    bullet_plain.append(re.sub(r"\*\*", "", txt))
            else:
                txt = str(b).strip()
                if txt:
                    bullet_items.append({"text": txt, "level": 0})
                    bullet_plain.append(re.sub(r"\*\*", "", txt))

        valid_visuals = []
        for vis in (spec.get("visuals", []) or []):
            img = vis.get("file")
            if not img:
                continue
            img_path = _resolve_visual_path(img, assets_dir, wdir)
            if img_path is None:
                report["warnings"].append(f"slide {i}: visual file missing: {img}")
                continue
            sz = image_size(img_path)
            if sz is None:
                report["warnings"].append(f"slide {i}: cannot read image size: {img}")
                continue
            valid_visuals.append((vis, img_path, sz))

        tbl_spec = spec.get("table") if isinstance(spec.get("table"), dict) else None
        has_bullets = bool(bullet_items)
        has_media = bool(valid_visuals) or bool(tbl_spec)

        bphs = _body_phs(slide)
        if bphs:
            raw_box = (int(bphs[0].left), int(bphs[0].top), int(bphs[0].width), int(bphs[0].height))
            if len(bphs) >= 2:
                x0 = min(int(b.left) for b in bphs[:2])
                y0 = min(int(b.top) for b in bphs[:2])
                x1 = max(int(b.left) + int(b.width) for b in bphs[:2])
                y1 = max(int(b.top) + int(b.height) for b in bphs[:2])
                full_box = (x0, y0, x1 - x0, min(y1, content_bottom) - y0)
            else:
                full_box = (raw_box[0], raw_box[1], raw_box[2], min(raw_box[1] + raw_box[3], content_bottom) - raw_box[1])
        else:
            cb = _content_box(prs, slide, lprof, template_profile)
            full_box = (cb[0], cb[1], cb[2], min(cb[1] + cb[3], content_bottom) - cb[1])

        # Guarantee positive content height
        if full_box[3] < int(1.5 * EMU_IN):
            full_box = (full_box[0], full_box[1], full_box[2], max(int(1.5 * EMU_IN), content_bottom - full_box[1]))

        # Decide bullet_box and media_box with ZERO overlap
        bullet_box = full_box
        media_box = full_box
        mode = (spec.get("layout_mode") or "auto").strip().lower()
        if has_bullets and has_media:
            if len(bphs) >= 2 and mode != "stacked":
                b0, b1 = bphs[0], bphs[1]
                bullet_box = (int(b0.left), int(b0.top), int(b0.width), min(int(b0.top) + int(b0.height), content_bottom) - int(b0.top))
                media_box = (int(b1.left), int(b1.top), int(b1.width), min(int(b1.top) + int(b1.height), content_bottom) - int(b1.top))
                srep["layout_mode"] = "two_placeholder"
            else:
                single_wide = (len(valid_visuals) == 1 and not tbl_spec and (valid_visuals[0][2][0] / max(1, valid_visuals[0][2][1])) > 2.2)
                if mode == "stacked" or (mode == "auto" and single_wide):
                    gutter = int(full_box[3] * 0.04)
                    bh_top = int(full_box[3] * 0.38)
                    bullet_box = (full_box[0], full_box[1], full_box[2], bh_top)
                    media_box = (full_box[0], full_box[1] + bh_top + gutter, full_box[2], full_box[3] - bh_top - gutter)
                    srep["layout_mode"] = "stacked"
                else:
                    gutter = int(full_box[2] * 0.035)
                    bw_left = int(full_box[2] * 0.455)
                    bullet_box = (full_box[0], full_box[1], bw_left, full_box[3])
                    media_box = (full_box[0] + bw_left + gutter, full_box[1], full_box[2] - bw_left - gutter, full_box[3])
                    srep["layout_mode"] = "two_column"
        elif has_media:
            srep["layout_mode"] = "media_full"
        else:
            srep["layout_mode"] = "single"

        # 5. Fill bullets into bullet_box (actually resizing bph so geometry matches!)
        bfit = fit_paragraphs(bullet_plain, bullet_box[2], int(bullet_box[3] * 0.88),
                              start_pt=body_pt_start, min_pt=min_pt) if has_bullets else {"pt": body_pt_start, "fits": True}
        if has_bullets:
            sp_after = 9.0 if len(bullet_items) <= 4 else 5.5
            if bphs:
                bph = bphs[0]
                bph.left, bph.top, bph.width, bph.height = [Emu(v) for v in bullet_box]
                _set_text_frame(bph.text_frame, bullet_items, bfit["pt"], color=colors["dark"], space_after_pt=sp_after)
                srep["placeholders_filled"].append("body")
                used_ids.add(bph.shape_id)
            else:
                tb = slide.shapes.add_textbox(Emu(bullet_box[0]), Emu(bullet_box[1]), Emu(bullet_box[2]), Emu(bullet_box[3]))
                prefixed = [{"text": "• " + it["text"], "level": it["level"]} for it in bullet_items]
                _set_text_frame(tb.text_frame, prefixed, bfit["pt"], color=colors["dark"], space_after_pt=sp_after)
                srep["fallback_textbox"] = True
                report["fallbacks"].append(f"slide {i}: no body placeholder in layout '{layout.name}', added textbox")
        srep["body_pt"] = bfit["pt"]
        srep["body_fit"] = bfit

        # 6. Render native table (if present) and/or multi-visual grid inside media_box
        if tbl_spec and valid_visuals:
            gutter = int(media_box[3] * 0.04)
            th_h = int(media_box[3] * 0.48)
            tbl_box = (media_box[0], media_box[1], media_box[2], th_h)
            vis_box = (media_box[0], media_box[1] + th_h + gutter, media_box[2], media_box[3] - th_h - gutter)
        else:
            tbl_box = media_box
            vis_box = media_box

        if tbl_spec:
            srep["table"] = _render_native_table(slide, tbl_spec, tbl_box, colors, min_pt)

        n_vis = len(valid_visuals)
        if n_vis > 0:
            vx, vy, vw, vh = vis_box
            cols = n_vis if n_vis <= 3 else 2
            rows_g = 1 if n_vis <= 3 else (n_vis + 1) // 2
            gx = int(vw * 0.03) if cols > 1 else 0
            gy = int(vh * 0.04) if rows_g > 1 else 0
            cell_w = int((vw - gx * (cols - 1)) / cols)
            cell_h = int((vh - gy * (rows_g - 1)) / rows_g)
            for idx_v, (vis, img_path, sz) in enumerate(valid_visuals):
                r_g = idx_v // cols
                c_g = idx_v % cols
                cx = vx + c_g * (cell_w + gx)
                cy = vy + r_g * (cell_h + gy)
                cap = (vis.get("caption") or "").strip()
                cap_h = int(0.36 * EMU_IN) if cap else 0
                img_avail_h = max(int(0.6 * EMU_IN), cell_h - cap_h - int(0.05 * EMU_IN))
                w_fit, h_fit, _ = aspect_fit(sz[0], sz[1], cell_w, img_avail_h)
                left = int(cx + (cell_w - w_fit) / 2)
                top = int(cy + (img_avail_h - h_fit) / 2)
                slide.shapes.add_picture(str(img_path), Emu(left), Emu(top), Emu(int(w_fit)), Emu(int(h_fit)))
                srep["pictures"].append({"file": str(img_path.name), "source_px": list(sz),
                                         "placed_emu": [left, top, int(w_fit), int(h_fit)],
                                         "scale_x": round(w_fit / sz[0], 4), "scale_y": round(h_fit / sz[1], 4),
                                         "aspect_preserved": abs((w_fit / sz[0]) - (h_fit / sz[1])) < 1e-3})
                if cap:
                    ctop = min(cy + cell_h - cap_h, top + int(h_fit) + int(0.04 * EMU_IN))
                    cb = slide.shapes.add_textbox(Emu(cx), Emu(ctop), Emu(cell_w), Emu(cap_h))
                    _set_text_frame(cb.text_frame, [cap], max(9.5, min_pt - 2), color=colors["muted"], space_after_pt=1.0)

        # 7. Callout takeaway banner (if present)
        if callout and role != "title":
            mx = full_box[0]
            mw = full_box[2]
            bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(mx), Emu(callout_top), Emu(mw), Emu(callout_h))
            bar.fill.solid()
            bar.fill.fore_color.rgb = RGBColor(*colors["tint"])
            bar.line.fill.background()
            # left accent stripe
            stripe = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(mx), Emu(callout_top), Emu(int(0.08 * EMU_IN)), Emu(callout_h))
            stripe.fill.solid()
            stripe.fill.fore_color.rgb = RGBColor(*colors["accent"])
            stripe.line.fill.background()
            tb = slide.shapes.add_textbox(Emu(mx + int(0.16 * EMU_IN)), Emu(callout_top + int(0.05 * EMU_IN)),
                                          Emu(mw - int(0.24 * EMU_IN)), Emu(callout_h - int(0.08 * EMU_IN)))
            _set_text_frame(tb.text_frame, [callout], max(11.5, min(14.0, body_pt_start - 5)),
                            color=colors["dark"], space_after_pt=1.0)
            srep["callout"] = True

        # 8. Subtle per-slide human-readable citation line (if present)
        if citation and role != "title":
            cb = slide.shapes.add_textbox(Emu(full_box[0]), Emu(citation_top), Emu(full_box[2]), Emu(int(0.28 * EMU_IN)))
            _set_text_frame(cb.text_frame, [citation], 9.5, color=colors["muted"], space_after_pt=0.0)
            srep["citation"] = True

        # 9. Footer & page number (properly populate placeholders when present; suppress page num on title slide)
        if footer_text:
            fph = _footer_ph(slide)
            if fph is not None:
                _set_text_frame(fph.text_frame, [footer_text], 9.5, color=colors["muted"], space_after_pt=0.0)
                used_ids.add(fph.shape_id)
            else:
                fb = slide.shapes.add_textbox(Emu(int(W * 0.06)), Emu(footer_top), Emu(int(W * 0.65)), Emu(int(0.28 * EMU_IN)))
                _set_text_frame(fb.text_frame, [footer_text], 9.5, color=colors["muted"], space_after_pt=0.0)

        if page_numbers and role != "title":
            nph = _slidenum_ph(slide)
            if nph is not None:
                _set_text_frame(nph.text_frame, [str(i)], 10, align=PP_ALIGN.RIGHT, color=colors["muted"], space_after_pt=0.0)
                used_ids.add(nph.shape_id)
                srep["page_number"] = True
            else:
                nb = slide.shapes.add_textbox(Emu(int(W * 0.90)), Emu(footer_top), Emu(int(W * 0.06)), Emu(int(0.28 * EMU_IN)))
                _set_text_frame(nb.text_frame, [str(i)], 10, align=PP_ALIGN.RIGHT, color=colors["muted"], space_after_pt=0.0)
                srep["page_number"] = True
        elif role == "title":
            srep["page_number"] = True  # title slide intentionally omits slide number

        # 10. Remove unused ghost placeholders
        srep["removed_ghost_placeholders"] = _remove_unused_placeholders(slide, used_ids)

        # 11. Speaker notes
        notes = spec.get("notes", "")
        if notes:
            slide.notes_slide.notes_text_frame.text = notes
            srep["notes"] = True
        report["slides"].append(srep)

    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_pptx))
    report["out"] = str(out_pptx)
    report["slide_count"] = len(plan.get("slides", []))
    if build_report is not None:
        build_report.update(report)
    return report


def build_minimal_deck(plan: dict, out_pptx: str | Path, assets_dir: str | Path = ".") -> dict:
    """Last-resort stdlib OOXML writer: standalone 16:9 deck (no template inheritance)."""
    out_pptx = Path(out_pptx)
    slides_xml = []
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
    ]
    for i in range(1, len(plan.get("slides", [])) + 1):
        content_types.append(
            f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
    content_types.append('</Types>')

    def esc(s: str) -> str:
        return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    rels_pres = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
    sld_ids = []
    for i, spec in enumerate(plan.get("slides", []), start=1):
        rid = f"rId{100 + i}"
        rels_pres.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>')
        sld_ids.append(f'<p:sldId id="{256 + i}" r:id="{rid}"/>')
        title = esc(spec.get("title", ""))
        bullets = [b if isinstance(b, str) else b.get("text", "") for b in spec.get("bullets", [])]
        bxml = "".join(
            f'<a:p><a:pPr lvl="0"/><a:r><a:rPr lang="en-US" sz="1800"/><a:t>{esc(b)}</a:t></a:r></a:p>'
            for b in bullets)
        slide_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            '<p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="609600" y="304800"/>'
            '<a:ext cx="10972800" cy="1143000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" sz="3000" b="1"/>'
            f'<a:t>{title}</a:t></a:r></a:p></p:txBody></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Content"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            '<p:nvPr><p:ph idx="1"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="609600" y="1600200"/>'
            '<a:ext cx="10972800" cy="4572000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/>{bxml or "<a:p><a:endParaRPr lang=\"en-US\"/></a:p>"}</p:txBody></p:sp>'
            '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
        slides_xml.append((i, slide_xml))

    pres_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f'<p:sldIdLst>{"".join(sld_ids)}</p:sldIdLst>'
        '<p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    master_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr/></p:spTree></p:cSld>'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
        'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
    layout_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="titleAndContent" preserve="1">'
        '<p:cSld name="Title and Content"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr/></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    theme_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Minimal">'
        '<a:themeElements><a:clrScheme name="Minimal">'
        '<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'
        '<a:dk2><a:srgbClr val="1F2937"/></a:dk2><a:lt2><a:srgbClr val="F3F4F6"/></a:lt2>'
        '<a:accent1><a:srgbClr val="2F6DB3"/></a:accent1><a:accent2><a:srgbClr val="C8641E"/></a:accent2>'
        '<a:accent3><a:srgbClr val="3C8C5A"/></a:accent3><a:accent4><a:srgbClr val="7A5AA6"/></a:accent4>'
        '<a:accent5><a:srgbClr val="56B4E9"/></a:accent5><a:accent6><a:srgbClr val="D55E00"/></a:accent6>'
        '<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>'
        '<a:fontScheme name="Minimal"><a:majorFont><a:latin typeface="Calibri Light"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
        '<a:fmtScheme name="Minimal"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>'
        '</a:themeElements></a:theme>')
    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_pptx, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "".join(content_types))
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
                   '</Relationships>')
        z.writestr("ppt/presentation.xml", pres_xml)
        z.writestr("ppt/_rels/presentation.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(
                       f'<Relationship Id="rId{100 + i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
                       for i in range(1, len(slides_xml) + 1))
                   + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
                   '</Relationships>')
        z.writestr("ppt/slideMasters/slideMaster1.xml", master_xml)
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
                   '</Relationships>')
        z.writestr("ppt/slideLayouts/slideLayout1.xml", layout_xml)
        z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
                   '</Relationships>')
        z.writestr("ppt/theme/theme1.xml", theme_xml)
        for i, xml in slides_xml:
            z.writestr(f"ppt/slides/slide{i}.xml", xml)
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                       '</Relationships>')
    return {"builder": "minimal-standalone (python-pptx unavailable)", "out": str(out_pptx),
            "slide_count": len(slides_xml),
            "warnings": ["minimal fallback deck: no template master/layout inheritance, no notes, no pictures"],
            "fallbacks": ["minimal-standalone"], "slides": []}


# ---------------------------------------------------------------------------
# CLI helper
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="inspect a pptx (profile json to stdout)")
    ap.add_argument("pptx")
    a = ap.parse_args()
    print(json.dumps(inspect_pptx(a.pptx), ensure_ascii=False, indent=2))
