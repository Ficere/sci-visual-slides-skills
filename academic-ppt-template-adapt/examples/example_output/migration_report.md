# Migration report — SELF-MIG-01

- Source deck: `/Users/dp/Coding/Arena/batch/harbor_sweep/ppt-710fbc72/work/selfcheck/case/source_deck.pptx` (6 slides, 10.0 x 7.5 in)
- Target template: `/Users/dp/Coding/Arena/batch/harbor_sweep/ppt-710fbc72/work/selfcheck/case/target_template.pptx` (13.33 x 7.5 in, theme fonts {"major": "Georgia", "minor": "Arial"})
- Adapted deck: `adapted.pptx` — 7 slides built from 6 source slides
- Constraints: min_pt=14.0, max_slides=12, page_numbers=True, footer='Adapted deck | self-check', image_fit=contain

## Source → target slide map

| source slide | source layout | target slide(s) | target layout | title | bullets | pictures | notes |
|---:|---|---|---|---|---:|---:|---|
| 1 | Title Slide | t1 | `t1` (Title Slide) | Lactate and T-cell exclusion in pancreatic cancer | 0 | 0 | kept |
| 2 | Title and Content | t2 | `t2` (Title and Content) | Background: T-cell exclusion in pancreatic cancer | 3 | 0 | kept |
| 3 | Title and Content | t3 | `t3` (Title and Content) | Methods: spatial metabolomics workflow | 2 | 0 | kept |
| 4 | Title and Content | t4 | `t4` (Two Content) | Results: lactate is higher in the tumour core | 3 | 1 | kept |
| 5 | Title and Content | t5 | `t5` (Title and Content) | Conclusions | 2 | 0 | kept |
| 6 | Title and Content | t6, t7 | `t6` (Title and Content), `t7` (Title and Content) | Detailed results: spatial and immune readouts | 8 | 0 | kept |

## Layout & fit decisions

- `t1` (source [1]) → layout `Title Slide`; title 32.0pt (fits=True), body 20.0pt (fits=True, 0 lines); bullets=0; pictures=[]
- `t2` (source [2]) → layout `Title and Content`; title 32.0pt (fits=True), body 20.0pt (fits=True, 4 lines); bullets=3; pictures=[]
- `t3` (source [3]) → layout `Title and Content`; title 32.0pt (fits=True), body 20.0pt (fits=True, 3 lines); bullets=2; pictures=[]
- `t4` (source [4]) → layout `Two Content`; title 32.0pt (fits=True), body 20.0pt (fits=True, 7 lines); bullets=3; pictures=['src_s4_1.png']; image_fit=contain
- `t5` (source [5]) → layout `Title and Content`; title 32.0pt (fits=True), body 20.0pt (fits=True, 4 lines); bullets=2; pictures=[]
- `t6` (source [6]) → layout `Title and Content`; title 32.0pt (fits=True), body 16.0pt (fits=True, 15 lines); bullets=5; pictures=[]
- `t7` (source [6]) → layout `Title and Content`; title 32.0pt (fits=True), body 20.0pt (fits=True, 12 lines); bullets=3; pictures=[]; continuation slide

## Build decisions

- slide 1 (`Title Slide`): title 32.0pt, body 20.0pt, placeholders filled: title, subtitle, page number textbox
- slide 2 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body, page number textbox
- slide 3 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body, page number textbox
- slide 4 (`Two Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body, pictures: 1, page number textbox
- slide 5 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body, page number textbox
- slide 6 (`Title and Content`): title 32.0pt, body 16.0pt, placeholders filled: title, body, page number textbox
- slide 7 (`Title and Content`): title 32.0pt, body 20.0pt, placeholders filled: title, body, page number textbox

## Checks

- migration validation: PASS (0 errors, 1 warnings)
- render: pillow-schematic-preview (schematic_preview), PDF pages 7, PNGs 7
- pictures checked: 1 (aspect errors: [0.0])
- source slides covered: 6

## Warnings / limitations

- W PDF/PNG are a schematic Pillow preview, not a real Office render; call the runtime office-renderer on the .pptx and rerun render_preview.py --pdf
- render is a schematic Pillow preview (not a real Office render); use the runtime office-renderer on the .pptx for the final PDF/PNG

## Change record

- v1: content extracted from the source deck, rebuilt on the target template layouts, font sizes fitted to the target placeholders, pictures aspect-fitted, notes preserved.
