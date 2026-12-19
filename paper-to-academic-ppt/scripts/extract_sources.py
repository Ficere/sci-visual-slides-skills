#!/usr/bin/env python3
"""extract_sources.py — turn every input material into addressable evidence + a paper index.

Outputs (in <work>):
  sources.json  {files:[{path, kind, sha256, blocks:[{id,text,chars}], table:{columns,rows},
                         json?, note?, route?}], refs:{ref:text}, errors:[]}
  sources.txt   human-readable blocks with [bNNNN] anchors

Ref format used everywhere in this Skill:
  <file>#b0003        text block (paragraph / sentence chunk)
  <file>#table        table / CSV rendered as text
  <file>#row:12       one CSV/table row (0-based, header excluded)
  <file>#/json/path   value inside a JSON file (e.g. case.json#/research_question)
  <file>              full text of a text file

PDF text route: pdftotext -> PyMuPDF(fitz) -> pdfplumber -> pypdf. If none works
(or the PDF is scanned), use the harness PDF-text tool, save the text to
<work>/text/<name>.txt and rerun this script with --extra-text <work>/text.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

TEXT_EXT = {".md", ".txt", ".csv", ".tsv", ".json", ".yaml", ".yml", ".xml", ".html", ".tex", ".bib"}
DOC_EXT = {".pdf", ".docx", ".pptx", ".xlsx", ".xls"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg", ".webp", ".gif", ".bmp"}
MAX_BLOCK = 900
MAX_INDEX_ROWS = 300


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def split_blocks(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    blocks: list[str] = []
    for p in paras:
        if len(p) <= MAX_BLOCK:
            blocks.append(p)
            continue
        # split long paragraphs at sentence boundaries, keep order
        sents = re.split(r"(?<=[.!?。！？;；])\s+", p)
        cur = ""
        for s in sents:
            if len(cur) + len(s) + 1 <= MAX_BLOCK:
                cur = (cur + " " + s).strip()
            else:
                if cur:
                    blocks.append(cur)
                if len(s) > MAX_BLOCK:
                    for i in range(0, len(s), MAX_BLOCK):
                        blocks.append(s[i:i + MAX_BLOCK])
                    cur = ""
                else:
                    cur = s
        if cur:
            blocks.append(cur)
    return blocks


def _tag_pages(pages: list[str]) -> str:
    parts = []
    for idx, pg in enumerate(pages, start=1):
        t = (pg or "").strip()
        if t:
            parts.append(f"[page:{idx}]\n{t}")
    return "\n\n".join(parts)


def pdf_text(p: Path) -> tuple[str | None, str]:
    if shutil.which("pdftotext"):
        try:
            r = subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True,
                               timeout=180)
            if r.returncode == 0 and r.stdout.strip():
                raw = r.stdout.decode("utf-8", "replace")
                pages = raw.split("\x0c")
                if len(pages) > 1:
                    return _tag_pages(pages), "pdftotext"
                return raw, "pdftotext"
        except Exception:
            pass
    for mod, route in (("fitz", "PyMuPDF"), ("pdfplumber", "pdfplumber"), ("pypdf", "pypdf")):
        try:
            if mod == "fitz":
                import fitz  # type: ignore
                doc = fitz.open(str(p))
                txt = _tag_pages([page.get_text() for page in doc])
            elif mod == "pdfplumber":
                import pdfplumber  # type: ignore
                with pdfplumber.open(str(p)) as pdf:
                    txt = _tag_pages([(pg.extract_text() or "") for pg in pdf.pages])
            else:
                from pypdf import PdfReader  # type: ignore
                rd = PdfReader(str(p))
                txt = _tag_pages([(pg.extract_text() or "") for pg in rd.pages])
            if txt.strip():
                return txt, route
        except Exception:
            continue
    return None, "unavailable"


def pdf_extract_figures(p: Path, fig_dir: Path, max_figs: int = 24) -> list[dict]:
    """Extract embedded figures from a PDF into fig_dir (filtered for real figures)."""
    fig_dir.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", p.stem)[:32]
    extracted: list[dict] = []
    seen_hashes: set[str] = set()
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(p))
        for pno, page in enumerate(doc, start=1):
            for img_idx, info in enumerate(page.get_images(full=True), start=1):
                if len(extracted) >= max_figs:
                    break
                xref = info[0]
                base = doc.extract_image(xref)
                data = base.get("image")
                w, h = int(base.get("width", 0)), int(base.get("height", 0))
                if not data or w < 120 or h < 120:
                    continue
                ar = w / max(1, h)
                if ar > 8.0 or ar < 0.12:
                    continue
                digest = hashlib.sha256(data).hexdigest()[:16]
                if digest in seen_hashes:
                    continue
                seen_hashes.add(digest)
                ext = base.get("ext", "png").lower()
                if ext not in ("png", "jpg", "jpeg"):
                    ext = "png"
                out_name = f"pdf_{stem}_p{pno:02d}_fig{img_idx:02d}.{ext}"
                (fig_dir / out_name).write_bytes(data)
                extracted.append({
                    "file": f"extracted_figures/{out_name}",
                    "source_pdf": p.name,
                    "page": pno,
                    "width": w,
                    "height": h,
                    "aspect": round(ar, 3),
                    "route": "PyMuPDF",
                })
        if extracted:
            return extracted
    except Exception:
        pass
    if shutil.which("pdfimages"):
        try:
            prefix = fig_dir / f"pdf_{stem}_img"
            subprocess.run(["pdfimages", "-png", "-p", str(p), str(prefix)],
                           capture_output=True, timeout=120)
            for fp in sorted(fig_dir.glob(f"pdf_{stem}_img*.png")):
                if len(extracted) >= max_figs:
                    break
                data = fp.read_bytes()
                digest = hashlib.sha256(data).hexdigest()[:16]
                if digest in seen_hashes:
                    fp.unlink(missing_ok=True)
                    continue
                w, h = 0, 0
                try:
                    from PIL import Image
                    with Image.open(fp) as im:
                        w, h = im.size
                except Exception:
                    if data[:8] == b"\x89PNG\r\n\x1a\n":
                        import struct
                        w, h = struct.unpack(">II", data[16:24])
                ar = w / max(1, h) if h else 0
                if w < 120 or h < 120 or ar > 8.0 or ar < 0.12:
                    fp.unlink(missing_ok=True)
                    continue
                seen_hashes.add(digest)
                m = re.search(r"-(\d+)-\d+\.png$", fp.name)
                pno = int(m.group(1)) if m else None
                extracted.append({
                    "file": f"extracted_figures/{fp.name}",
                    "source_pdf": p.name,
                    "page": pno,
                    "width": w,
                    "height": h,
                    "aspect": round(ar, 3),
                    "route": "pdfimages",
                })
            if extracted:
                return extracted
        except Exception:
            pass
    return extracted


def docx_text(p: Path) -> str:
    with zipfile.ZipFile(p) as z:
        xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    out = []
    for para in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        txt = "".join(t.text or "" for t in para.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
        if txt.strip():
            out.append(txt.strip())
    return "\n\n".join(out)


def pptx_text(p: Path) -> str:
    out = []
    with zipfile.ZipFile(p) as z:
        names = sorted(n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n))
        for n in names:
            root = ET.fromstring(z.read(n))
            texts = [t.text or "" for t in root.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}t")]
            if texts:
                out.append(f"--- {Path(n).stem} ---\n" + "\n".join(texts))
    return "\n\n".join(out)


def xlsx_text(p: Path) -> str:
    out = []
    with zipfile.ZipFile(p) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}si"):
                shared.append("".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")))
        for n in sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)):
            root = ET.fromstring(z.read(n))
            for row in root.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"):
                vals = []
                for c in row.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c"):
                    v = c.find("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v")
                    t = c.get("t")
                    if v is None:
                        vals.append("")
                    elif t == "s":
                        try:
                            vals.append(shared[int(v.text)])
                        except Exception:
                            vals.append(v.text or "")
                    else:
                        vals.append(v.text or "")
                if any(x.strip() for x in vals):
                    out.append("\t".join(vals))
            out.append("")
    return "\n".join(out)


def parse_table(p: Path) -> dict | None:
    ext = p.suffix.lower()
    text = p.read_text(encoding="utf-8", errors="replace")
    rows: list[list[str]] = []
    if ext in (".csv", ".tsv"):
        import csv
        delim = "\t" if ext == ".tsv" else ","
        try:
            reader = csv.reader(text.splitlines(), delimiter=delim)
            rows = [r for r in reader if any(c.strip() for c in r)]
        except Exception:
            return None
        if not rows:
            return None
        return {"columns": [c.strip() for c in rows[0]], "rows": rows[1:]}
    if ext == ".json":
        try:
            d = json.loads(text)
        except Exception:
            return None
        if isinstance(d, dict):
            for k in ("data", "rows", "records", "items", "values", "table"):
                if isinstance(d.get(k), list) and d[k] and isinstance(d[k][0], dict):
                    d = d[k]
                    break
        if isinstance(d, list) and d and all(isinstance(r, dict) for r in d):
            cols: list[str] = []
            for r in d:
                for k in r:
                    if k not in cols:
                        cols.append(k)
            rows = [[str(r.get(c, "")) for c in cols] for r in d]
            return {"columns": cols, "rows": rows}
        if isinstance(d, dict) and d and all(isinstance(v, list) for v in d.values()):
            cols = list(d.keys())
            n = max(len(v) for v in d.values())
            rows = [[str(d[c][i]) if i < len(d[c]) else "" for c in cols] for i in range(n)]
            return {"columns": cols, "rows": rows}
    return None


def table_to_text(table: dict, max_rows: int = MAX_INDEX_ROWS) -> str:
    cols = table["columns"]
    rows = table["rows"]
    out = ["\t".join(cols)]
    for i, r in enumerate(rows[:max_rows]):
        out.append(f"[row:{i}] " + "\t".join(str(x) for x in r))
    if len(rows) > max_rows:
        out.append(f"... ({len(rows) - max_rows} more rows)")
    return "\n".join(out)


def json_lookup(obj, pointer: str):
    """RFC6901-ish pointer: /a/b/0. Returns (found, value)."""
    cur = obj
    for part in [p for p in pointer.split("/") if p != ""]:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except Exception:
                return False, None
        elif isinstance(cur, dict):
            if part not in cur:
                return False, None
            cur = cur[part]
        else:
            return False, None
    return True, cur


def resolve_ref(sources: dict, ref: str) -> str | None:
    """Resolve a ref against sources.json. Returns text or None."""
    if not ref:
        return None
    if ref in sources.get("refs", {}):
        return sources["refs"][ref]
    if "#" not in ref:
        for f in sources.get("files", []):
            if f["path"] == ref and f.get("text") is not None:
                return f["text"]
        return None
    path, anchor = ref.split("#", 1)
    entry = None
    for f in sources.get("files", []):
        if f["path"] == path or f["path"].endswith("/" + path) or path.endswith("/" + f["path"]):
            entry = f
            break
    if entry is None:
        return None
    if anchor.startswith("b"):
        for b in entry.get("blocks", []):
            if b["id"] == anchor:
                return b["text"]
        return None
    if anchor == "table":
        if entry.get("table"):
            return table_to_text(entry["table"], max_rows=len(entry["table"]["rows"]))
        return None
    if anchor.startswith("row:"):
        try:
            i = int(anchor.split(":", 1)[1])
            if entry.get("table") and 0 <= i < len(entry["table"]["rows"]):
                cols = entry["table"]["columns"]
                row = entry["table"]["rows"][i]
                return "\t".join(f"{c}={v}" for c, v in zip(cols, row))
        except Exception:
            return None
        return None
    if anchor.startswith("/") and entry.get("json") is not None:
        found, val = json_lookup(entry["json"], anchor)
        if found:
            return val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)
    return None


FIG_RE = re.compile(r"^\s*(?:Figure|Fig\.?|图)\s*(\d+[A-Za-z]?)\b[\s.:|\-—–]*", re.I)
TAB_RE = re.compile(r"^\s*(?:Table|表)\s*(\d+[A-Za-z]?)\b[\s.:|\-—–]*", re.I)
SEC_RE = re.compile(r"^\s*(?:\d+\.?\s*)?(Abstract|Introduction|Background|Methods?|Materials and Methods|"
                    r"Results?|Discussion|Conclusions?|Limitations?|References|Acknowledg(?:e)?ments|"
                    r"摘要|引言|方法|结果|讨论|结论|局限)\b", re.I)


def build_paper_index(files: list[dict]) -> dict:
    """Index figure captions, table captions and section headings by block anchor."""
    idx = {"figures": [], "tables": [], "sections": [], "notes": []}
    for f in files:
        for b in f.get("blocks", []):
            text = b["text"].strip()
            ref = f"{f['path']}#{b['id']}"
            m = FIG_RE.match(text)
            if m:
                idx["figures"].append({"label": f"Figure {m.group(1)}", "ref": ref,
                                       "caption": text[:320]})
                continue
            m = TAB_RE.match(text)
            if m:
                idx["tables"].append({"label": f"Table {m.group(1)}", "ref": ref,
                                      "caption": text[:320]})
                continue
            m = SEC_RE.match(text)
            if m:
                idx["sections"].append({"label": m.group(1), "ref": ref, "text": text[:200]})
                continue
            if len(text) < 70 and not text.endswith((".", "。", "!", "?", ":", "：")):
                idx["sections"].append({"label": text, "ref": ref, "text": text[:200]})
    return idx


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", required=True)
    ap.add_argument("--extra-text", default=None,
                    help="directory of agent-extracted text files (name must match material file stem)")
    a = ap.parse_args()
    input_dir = Path(a.input)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    extra_dir = Path(a.extra_text) if a.extra_text else None
    files: list[dict] = []
    refs: dict[str, str] = {}
    errors: list[str] = []
    lines_out: list[str] = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(input_dir))
        if rel.startswith(".") or rel.endswith(".pyc"):
            continue
        ext = p.suffix.lower()
        if ext in (".py", ".sh"):
            continue
        entry: dict = {"path": rel, "bytes": p.stat().st_size,
                       "sha256": sha256_file(p) if p.stat().st_size <= 64 * 1024 * 1024 else None}
        text: str | None = None
        route = None
        if ext == ".pdf":
            text, route = pdf_text(p)
            figs = pdf_extract_figures(p, work / "extracted_figures")
            if figs:
                entry["extracted_figures"] = figs
            if text is None and extra_dir:
                cand = extra_dir / (p.stem + ".txt")
                if cand.exists():
                    text, route = cand.read_text(encoding="utf-8", errors="replace"), "agent-provided-text"
            if text is None:
                errors.append(f"{rel}: PDF text unavailable; use harness PDF tool and save to work/text/{p.stem}.txt")
        elif ext == ".docx":
            try:
                text, route = docx_text(p), "zip+xml"
            except Exception as exc:
                errors.append(f"{rel}: docx extract failed: {exc}")
        elif ext == ".pptx":
            try:
                text, route = pptx_text(p), "zip+xml"
            except Exception as exc:
                errors.append(f"{rel}: pptx extract failed: {exc}")
        elif ext in (".xlsx", ".xls"):
            try:
                text, route = xlsx_text(p), "zip+xml"
            except Exception as exc:
                errors.append(f"{rel}: xlsx extract failed: {exc}")
        elif ext in TEXT_EXT:
            text, route = p.read_text(encoding="utf-8", errors="replace"), "text"
        elif ext in IMG_EXT:
            entry["kind"] = "image"
            dims = None
            try:
                from PIL import Image
                with Image.open(p) as im:
                    dims = list(im.size)
            except Exception:
                pass
            entry["dimensions"] = dims
            dim_str = f" ({dims[0]}x{dims[1]}px, aspect={dims[0]/max(1,dims[1]):.2f})" if dims else ""
            entry["note"] = f"image material{dim_str}: inspect visually (or OCR) and cite as <file>#image"
            refs[f"{rel}#image"] = f"[image material: {rel}]"
        else:
            entry["kind"] = "other"

        if text is not None:
            entry["kind"] = "text" if ext in TEXT_EXT else "document"
            entry["route"] = route
            entry["chars"] = len(text)
            if ext == ".json":
                try:
                    entry["json"] = json.loads(text)
                except Exception:
                    pass
            table = parse_table(p)
            if table:
                entry["table"] = table
                entry["kind"] = "table"
                ttext = table_to_text(table, max_rows=len(table["rows"]))
                refs[f"{rel}#table"] = ttext
                lines_out.append(f"\n===== {rel}  [table: {len(table['rows'])} rows, {len(table['columns'])} cols] =====")
                lines_out.append(ttext[:6000])
                entry["text"] = text if len(text) <= 200000 else text[:200000]
                if ext != ".json":
                    files.append(entry)
                    continue
            blocks = split_blocks(text)
            entry["blocks"] = []
            lines_out.append(f"\n===== {rel}  [{len(blocks)} blocks, route={route}] =====")
            for i, b in enumerate(blocks, start=1):
                bid = f"b{i:04d}"
                entry["blocks"].append({"id": bid, "text": b, "chars": len(b)})
                refs[f"{rel}#{bid}"] = b
                lines_out.append(f"[{bid}] {b}")
            if len(text) <= 400000:
                entry["text"] = text
        files.append(entry)

    paper_index = build_paper_index(files)
    sources = {"input_dir": str(input_dir), "files": files, "refs": refs, "errors": errors,
               "paper_index": paper_index}
    (work / "sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    all_extracted = [fg for f in files for fg in f.get("extracted_figures", [])]
    if all_extracted:
        lines_out.append("\n=== EXTRACTED PDF FIGURES (ready to embed via visuals[].file) ===")
        for fg in all_extracted:
            lines_out.append(f"  {fg['file']}  (pdf={fg['source_pdf']}, page={fg.get('page')}, {fg['width']}x{fg['height']}px, aspect={fg['aspect']})")
    (work / "sources.txt").write_text("\n".join(lines_out), encoding="utf-8")
    print("FILES:", len(files), "REFS:", len(refs), "ERRORS:", len(errors))
    print("PAPER_INDEX: figures=%d tables=%d sections=%d" % (
        len(paper_index["figures"]), len(paper_index["tables"]), len(paper_index["sections"])))
    for fig in paper_index["figures"][:12]:
        print(f"  FIG {fig['label']}: {fig['ref']}  {fig['caption'][:90]}")
    for tab in paper_index["tables"][:8]:
        print(f"  TAB {tab['label']}: {tab['ref']}  {tab['caption'][:90]}")
    for sec in paper_index["sections"][:15]:
        print(f"  SEC {sec['label']}: {sec['ref']}")
    for f in files:
        extra = f" table={len(f['table']['rows'])}x{len(f['table']['columns'])}" if f.get("table") else ""
        print(f"  - {f['path']}  kind={f.get('kind')} route={f.get('route')} "
              f"blocks={len(f.get('blocks', []))}{extra} chars={f.get('chars', f.get('bytes'))}")
    for e in errors:
        print("  ERROR:", e)
    print("NEXT: run inspect_template.py, read work/sources.txt + work/template_summary.txt, then write work/deck_plan.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
