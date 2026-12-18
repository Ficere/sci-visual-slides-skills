# Change log — Spatially resolved metabolomics reveals lactate-driven immune exclusion

- case_id: `SELF-PPT-01`
- template: `/Users/dp/Coding/Arena/batch/harbor_sweep/ppt-c7b80f0d/work/selfcheck/case/template.pptx` (10.0 x 7.5 in)
- builder: python-pptx · template sample slides removed: 0
- audience: departmental seminar (immunology + cancer metabolism) · duration: 8 min

## Slide map (claim → layout → evidence)

1. **[title] Spatially resolved metabolomics reveals lactate-driven immune exclusion** — layout `Title Slide` — evidence: case.json#b0001
2. **[problem] Why do pancreatic tumours exclude cytotoxic T cells?** — layout `Title and Content` — evidence: paper.md#b0002
3. **[method] Spatial metabolomics and multiplex imaging in human and mouse tumours** — layout `Title and Content` — evidence: paper.md#b0006, paper.md#b0003
4. **[results] Lactate is 3.2-fold higher in the tumour core** — layout `Title and Content` — evidence: paper.md#b0004, paper.md#b0007
5. **[results] CD8+ T cells are 58% lower in high-lactate regions** — layout `Title and Content` — evidence: paper.md#b0007
6. **[limitations] Single-centre cohort and mouse-only causality** — layout `Title and Content` — evidence: paper.md#b0008
7. **[conclusion] Blocking lactate transport can re-enable anti-tumour immunity** — layout `Title and Content` — evidence: paper.md#b0009

## Template adaptation decisions

- slide 1 (`Title Slide`): title 29.0pt, body 20.0pt, placeholders filled: title, subtitle
- slide 2 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body
- slide 3 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body
- slide 4 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body, pictures: 1
- slide 5 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body
- slide 6 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body
- slide 7 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body

## Checks

- plan validation: PASS (0 errors, 0 warnings)
- deck validation: PASS (0 errors, 1 warnings)
- render: pillow-schematic-preview (schematic_preview), PDF pages 7, PNGs 7

## Warnings / limitations

- deck: W PDF/PNG are a schematic Pillow preview, not a real Office render; call the runtime office-renderer on the .pptx and rerun render_preview.py --pdf
- render is a schematic Pillow preview (not a real Office render); use the runtime office-renderer on the .pptx for the final PDF/PNG
- Synthetic self-check case; not a hidden case.

## Change record

- v1: deck built from the template and the source-bound deck plan; notes generated separately from slide text.
