# 演示计划 schema — `work/deck_plan.json`

单一事实源：`validate_plan.py` 校验它，`build_deck.py` 按它建页，`finalize.py` 从它生成
证据映射与讲稿。模板见 `templates/deck_plan.template.json`。

## 证据引用（所有 `source` / `ref` / `source_ref` 都用它）

| 形式 | 含义 |
|---|---|
| `paper.pdf#b0007` | 该文件第 7 个文本块（`sources.txt` 的 `[b0007]`） |
| `paper.pdf#table` / `data.csv#row:3` | 表格全文 / 第 3 行 |
| `case.json#/research_question` | JSON 值（RFC6901 指针） |
| `figures/fig2.png#image` | 图片材料（看图核对后写 `caption`/`quote`） |

## 顶层字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `case_id` | 是 | 与 `case.json` 一致 |
| `title` | 是 | 演示标题 |
| `audience` | 是* | 听众（校验缺失只警告，但评分看听众适配） |
| `duration_min` | 是* | 时长（分钟）；用于页数密度检查 |
| `slide_count_max` | 否 | 页数上限（也会从 `case.json`/`task.md` 解析） |
| `title_pt` / `body_pt` / `min_pt` | 否 | 起始字号与最小字号（默认 32 / 20 / 12） |
| `page_numbers` | 否 | 是否加页码（默认 true；模板有页码占位符时继承） |
| `footer_text` | 否 | 页脚文字（模板有页脚占位符时继承） |
| `narrative` | 建议 | `problem`/`gap`/`method`/`results`/`limitations`/`takeaway` |
| `slides[]` | 是 | 页列表（见下） |
| `uncertainty[]` | 否 | `{"text","ref"}`；论文局限/条件 |
| `limitations[]` | 否 | 运行层面限制（如渲染降级） |

## `slides[]`

```json
{
  "id": "s4",
  "role": "results",
  "layout": "Title and Content",
  "title": "Lactate is 3.2-fold higher in the tumour core",
  "subtitle": "仅标题页使用",
  "bullets": [
    {"text": "Lactate concentration was 3.2-fold higher in the tumour core than in adjacent stroma (p < 0.001).",
     "source": "paper.md#b0007",
     "quote": "Lactate concentration was 3.2-fold higher in the tumour core than in adjacent stroma (p < 0.001)."}
  ],
  "evidence": [
    {"what": "figure", "label": "Figure 2", "ref": "paper.md#b0004",
     "quote": "Lactate signal is highest in the tumour core"}
  ],
  "visuals": [
    {"file": "figures/fig2.png", "caption": "Figure 2 | Lactate gradients across tumour regions (n = 24 patients).",
     "source_ref": "paper.md#b0004"}
  ],
  "notes": "过渡/强调/预判问题（≥25 字，不复述页面文字）"
}
```

- `role`：`title` / `problem` / `method` / `results` / `limitations` / `conclusion`（同义词
  `question`/`approach`/`findings`/`takeaway`/`caveats` 等会被归一）。必需覆盖
  `title+problem+method+results+conclusion`；建议有 `limitations`。
- `layout`：必须是 `template_summary.txt` 里的版式名（如 `Title Slide`、
  `Title and Content`、`Section Header`、`Two Content`、`Picture with Caption`、`Blank`）。
- `title`：一页一个 claim，短句（放不下会 E6 报错；缩到最小字号仍放不下就改写）。
- `bullets`：≤6 条；每条必须有 `source`（标题/目录/致谢页可空）；写成可讲的短语而不是
  整段粘贴；`quote` 可选，写了必须逐字。
- `evidence`：每页 ≥1 条；`what` 取 `figure`/`table`/`section`/`text`；`label` 写图号/表号/
  章节名；`quote` 可选但写了必须逐字。
- `visuals`：`file` 相对 `/input`（或绝对路径）；`caption` 写图号与说明；`source_ref`
  指向图题块；图片按等比缩放插入（不拉伸）。
- `notes`：讲稿备注；≥25 字；**不得复述页面文字**（词重叠 >85% 会被 E5 拒绝）；写过渡、
  强调点、条件/n、可能被问到的问题与补充证据。
- `numbers`（可选）：`[{"value":"62","unit":"%","ref":"paper.md#b0007"}]`；页面数字已在
  证据文本里时可省略。

## 数字溯源规则（E4）

页面标题/正文里的数字必须出现在该页任一 `evidence` 或其 bullet 的 `source` 文本里。
以下视为引用编号而豁免：紧跟在 `Figure/Fig./Table/Step/Section/Slide/Eq./图/表/第` 之后的
数字（如 `Figure 2`、`Table 1`）。所以"2.4-fold""58%""n = 24"必须有出处；图号不算数字结论。

## v2 可选版面与学术视觉字段（每页 `slides[]` 元素）

- `layout_mode`（可选，默认 "auto"）："auto" | "two_column" | "stacked" | "single"。auto 在同时存在 bullets 与 visuals/table 时自动左右双栏（超宽图自动上下分栏并同步缩放正文框），确保零重叠。
- `bullets[].text`：支持 **粗体导语**：简洁要点 写法，渲染为加粗关键词 + 正文；可选 level: 0 | 1 控制次级缩进。
- `table`（可选）：headers + rows + caption + source_ref，渲染为原生可编辑 PPTX 表格，表内数字同步受 E4/D7 核验。
- `callout`（可选）：页底高亮结论条（1 句话，≤120 字），带模板主题色竖条，自动位于正文/图表下方、页脚上方。
- `citation`（可选）：页底人类可读出处行（如 Source: Fig. 2 (p. 4); Table 1 (p. 3)）；禁止出现 [b0001] 等内部锚点 ID。
