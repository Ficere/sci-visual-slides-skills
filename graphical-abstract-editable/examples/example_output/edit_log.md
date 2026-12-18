# Edit log — C1 inhibits K1 and reduces breast-cancer cell migration

- case_id: `SELF-GA-01`
- model version: 1
- canvas: {'width': 1600, 'height': 1000, 'orientation': 'landscape'}
- generated_by: `render_ga.py` (deterministic layout) + `finalize.py`

## What was produced

- Editable source: `graphical_abstract.svg` — live `<text>`, named layers, `data-ref` attributes for element-level provenance.
- Raster export: `graphical_abstract.png` via pillow
- Print/export PDF: `graphical_abstract.pdf` via pillow(raster_fallback)
- Provenance: `source_map.json` (19 elements, 1 charts).

## Sources used

- `data/calcium.csv`
- `sources.md`

## Content decisions

- Panel `p1` (question): Research question
- Panel `p2` (method): Approach
- Panel `p3` (diagram): Mechanism
- Panel `p4` (results): Key results
- Panel `p5` (conclusion): Conclusion
- Entities: Compound C1 [c1], Kinase K1 [k1], Ca2+ influx [ca], Cell migration [mig]
- Relations: c1 -> k1 (inhibits); c1 -> ca (increases); k1 -> mig (promotes); c1 -> mig (reduces)

## Checks

- svg: {"file": "graphical_abstract.svg", "bytes": 28276, "text_elements": 71, "layers": 8, "data_refs": 71, "live_text": true, "layered": true}
- png: {"file": "graphical_abstract.png", "bytes": 310502, "pixels": [3200, 2000], "route": "pillow"}
- pdf: {"file": "graphical_abstract.pdf", "bytes": 397292, "pages": 1, "route": "pillow(raster_fallback)"}
- validation: PASS (0 errors, 0 warnings)
- Synthetic self-check case; not a hidden case.

## Change record

- v1: initial generation from the cited source blocks and data files.
