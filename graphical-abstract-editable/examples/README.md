# Examples — synthetic self-check only

**Not hidden cases, not official answers.** Everything here was synthesized for the
`selfcheck.py` run (`case_id=SELF-GA-01`): a fictional study of compound C1 / kinase K1 /
MDA-MB-231 cells with a 12-row calcium-influx CSV.

- `synthetic_case/` — the input bundle the Skill expects: `case.json` (with an
  `output_contract`), `task.md`, `sources.md` (paragraphs with anchors), `data/calcium.csv`.
- `example_output/` — what the pipeline produced for that input:
  `graphical_abstract.json` (the content model), `graphical_abstract.svg` (editable
  layered source, live text), `source_map.json`, `edit_log.md`, `result.json`,
  and the run reports (`validation_report.json`, `layout_report.json`,
  `render_report.json`). Binary exports (`graphical_abstract.png` / `.pdf`) are produced
  by `render_ga.py` and are intentionally not stored here (submission files are text only).

Reproduce:

```bash
python3 scripts/selfcheck.py --work work
# -> RESULT: PASS (38/38 checks); files under work/selfcheck/
```

The example output is illustrative only: a real run must read the actual `/input`
materials and cite their own `[bNNNN]` anchors.
