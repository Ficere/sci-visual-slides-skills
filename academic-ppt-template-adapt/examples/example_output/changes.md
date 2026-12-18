# Change log — SELF-MIG-01

- template: `/Users/dp/Coding/Arena/batch/harbor_sweep/ppt-710fbc72/work/selfcheck/case/target_template.pptx`
- source deck: `/Users/dp/Coding/Arena/batch/harbor_sweep/ppt-710fbc72/work/selfcheck/case/source_deck.pptx`
- builder: python-pptx · template sample slides removed: 0
- slides: 7 (from 6 source slides)

## What changed

- master/layout/theme: replaced by the target template (theme parts byte-identical to the template)
- slide size: target template size
- text: same content; font sizes chosen by fit to target placeholders; long slides split into continuations
- pictures: extracted from the source deck and re-inserted aspect-preserving into the content area
- notes: preserved from the source deck; continuation slides get a short continuation note
- footer/page numbers: inherited from the target layout when present, otherwise added as textboxes

## Slide mapping

- `t1` ← source [1] — layout `Title Slide` — "Lactate and T-cell exclusion in pancreatic cancer"
- `t2` ← source [2] — layout `Title and Content` — "Background: T-cell exclusion in pancreatic cancer"
- `t3` ← source [3] — layout `Title and Content` — "Methods: spatial metabolomics workflow"
- `t4` ← source [4] — layout `Two Content` — "Results: lactate is higher in the tumour core"
- `t5` ← source [5] — layout `Title and Content` — "Conclusions"
- `t6` ← source [6] — layout `Title and Content` — "Detailed results: spatial and immune readouts"
- `t7` ← source [6] — layout `Title and Content` — "Detailed results: spatial and immune readouts (cont.)" (continuation)

## Warnings / limitations

- W PDF/PNG are a schematic Pillow preview, not a real Office render; call the runtime office-renderer on the .pptx and rerun render_preview.py --pdf
- render is a schematic Pillow preview (not a real Office render); use the runtime office-renderer on the .pptx for the final PDF/PNG

## Version

- v1: initial template adaptation.
