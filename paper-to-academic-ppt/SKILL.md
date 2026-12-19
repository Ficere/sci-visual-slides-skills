---
name: paper-to-academic-presentation
description: 把论文/研究材料转成结构清楚、证据可追溯、可编辑并符合给定模板的学术演示稿：抽取研究问题—方法—关键证据—结论主线，设计页级主张（一页一个 claim），按模板母版/版式/占位符生成可编辑 PPTX，写与页面文字分离的讲稿备注，逐页保留图/表/章节/页码证据映射，并产出 PDF/PNG 渲染预览。适用于「把这篇论文做成学术汇报 PPT」「组会/会议报告 slides」「按单位模板做论文汇报，每页要有出处和讲稿」等请求；不负责论文精读结论生成、科研绘图本身的美化或论文写作润色。
---

# 论文转学术 PPT：页级主张 + 证据映射 + 模板内可编辑演示

把一篇论文（或一组研究材料）与一个**母版/版式型模板**变成一套可讲、可核验、可编辑的
学术演示稿：主线（问题→方法→证据→局限→结论）、每页一个主张、页面文字尽量少而准、
讲稿备注解释过渡与补充证据、每页主张挂到论文的图/表/章节/原句，最后按模板的
母版/版式/占位符生成 PPTX 并导出 PDF/PNG 预览。

核心做法：**证据锚点 → 叙事骨架 → `deck_plan.json`（每页 claim + bullets + evidence +
notes + visuals）→ 校验门禁 → 用 python-pptx 在模板版式里建页（继承母版/主题/占位符）→
渲染 → 结构/内容校验 → 证据映射 + 变更记录**。不是把摘要段落切成行贴进幻灯片。

## 何时使用

- 「把这篇论文做成 10 分钟组会 PPT」「按这个模板做会议报告」「给非本领域听众讲清这篇论文」
  「要可编辑 pptx + 讲稿 + 每页出处」。
- 输入：`/input/case.json` + `/input/task.md` + 论文（PDF/DOCX/MD/TXT）+ 模板 `.pptx`
  （+ 可选图表文件、起始稿）。
- 输出：可编辑 `<basename>.pptx`、PDF/PNG 预览、`evidence_map.json`、`deck_notes.md`、
  `changes.md`、符合 `output_contract` 的 `result.json`。

**不适用**：论文精读结论/批判性评审（用论文阅读类 Skill）、科研绘图/美化（用绘图类 Skill）、
论文写作润色；没有模板时可退化为默认版式，但要说明。

## 不变量（任何一步都不能破）

1. **主线来自论文**：问题、方法、关键证据、局限、结论必须来自论文；区分主结论与支撑细节；
   不按段落顺序搬运，不编造论文没有的结论/数字/方法名。
2. **每页有主张、有出处**：每页一个 one-sentence claim；每页至少 1 条 `evidence`
   （`file#bNNNN` 或 `file#table`），每条内容 bullet 带 `source`；写了 `quote` 必须逐字来自
   该块。
3. **数字/单位/图表编号一致**：页面上出现的数字必须在引用的证据/来源里出现（图/表编号与
   页码引用除外）；不把示意图当实验数据；不改写单位、上下标、基因/化合物名。
4. **讲稿与页面分离**：每页有 `notes`（≥25 字），写过渡、强调点、被问到的补充证据/条件，
   **不得复述页面文字**（校验会查词重叠）。
5. **真模板、真继承**：用模板文件建稿——保留母版、版式、主题字体/主题色与占位符继承；
   模板自带的示例页移除并记录；占位符缺失时才用文本框回退并记录。
6. **版面放得下**：标题/正文在版式占位符内按字号阶梯（默认 title 32→≥16，body 20→≥12）
   自动缩字号；缩到最小仍放不下就拆页/精简，**不得压到不可读或溢出**。
7. **可编辑 + 可渲染**：交付 `.pptx`（逐页可编辑）+ 真实 PDF/PNG 预览（优先 LibreOffice
   或运行时 office-renderer；Pillow 示意预览只作最后兜底并如实标注）。
8. **诚实**：缺页/图表无法提取/公式是图片/PDF 加密/模板缺版式/字体缺失/页数超限/渲染降级，
   都写进 `limitations` 与 `changes.md`；`status` 由 `finalize.py` 按实情填写。
9. **不预置答案、不提交**：3 个固定案例各自从真实输入运行；只交 `/app/output`。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、论文/材料（PDF/DOCX/MD/TXT/CSV/JSON）、模板 `.pptx`、可选图表/起始稿 |
| 工作目录 | `/app/work`（中间产物） |
| 输出目录 | `/app/output`（最终产物，按 `output_contract` 命名） |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；PPTX 用 python-pptx（缺失时最小 OOXML 兜底）；检查用标准库 |
| 输出 | `<basename>.pptx`、`<basename>.pdf`、`slide_NN.png`、`evidence_map.json`、`deck_notes.md`、`changes.md`、`result.json`（`basename` 默认 `presentation`，按 `output_contract` 调整） |
| result.json | **必含 `case_id` + `output_contract` 每个字段**（值为相对文件名），另含 `status`、`artifacts`、`checks`、`coverage`、`sources`、`limitations` |
| 状态 | `ok`（pptx+pdf+预览+校验通过）｜`partial`（缺预览/PNG 等）｜`failed`（门禁失败）；不手改 |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
```

记下 `pptx_build`（python-pptx 是否可用）、`render_pdf`（LibreOffice 是否可用）、`pdf_text`、
`CASE_ID`、`output_contract` 字段→产物建议映射、`deck_constraints`（audience / duration_min /
max_slides / template）。**完整读 `/input/task.md`**：听众、时长、页数上限、必须覆盖的页型、
必须交付的文件名与格式常写在这里或 `case.json`。

### Step 1 — 抽取论文证据 + 论文索引

```bash
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
```

输出 `$W/sources.txt`（`[bNNNN]` 块锚点）与 `$W/sources.json`（`refs` + `paper_index`：
图题 `Figure N`、表题 `Table N`、章节 `Abstract/Methods/Results/...` 的锚点）。
- PDF 抽不出字：用运行时 PDF 文本工具抽到 `$W/text/<文件名>.txt`，再跑
  `extract_sources.py --extra-text "$W/text"`；扫描件用 OCR 工具；仍不行标 `unreadable`。
- 图表是图片/矢量图：从材料里找到图片文件（或在 `$W/figures/` 记录来源与图号），
  作为 `visuals[].file` 引用，并在 `source_ref` 指向图题块。
- **逐字核对**：`quote` 必须是块里原文片段；数字、单位、图号、基因/化合物大小写都要对。

### Step 2 — 检查模板（母版/版式/占位符/主题）

```bash
python3 "$SKILL/scripts/inspect_template.py" --input "$I" --work "$W"
```

输出 `$W/template_profile.json` + `$W/template_summary.txt`（画布尺寸、母版、每个版式的
占位符类型/编号/几何、主题字体/主题色、字号阶梯、模板自带页数）。若存在起始稿，同时输出
`$W/source_deck_profile.json`。**把版式名抄进 `deck_plan.json` 的 `layout` 字段**（如
`Title Slide`、`Title and Content`、`Section Header`、`Two Content`、`Picture with Caption`）。

### Step 3 — 写演示计划 `$W/deck_plan.json`

按 `$SKILL/reference/deck_plan_schema.md`（模板 `$SKILL/templates/deck_plan.template.json`）：

- `title`、`audience`、`duration_min`、`slide_count_max`、`page_numbers`、`footer_text`、
  `title_pt`/`body_pt`/`min_pt`（默认 32/20/12）。
- `narrative`：`problem`/`gap`/`method`/`results`/`limitations`/`takeaway`（主线骨架）。
- `slides[]`：每页
  - `id`、`role`（`title`/`problem`/`method`/`results`/`limitations`/`conclusion`，必需页
    `title+problem+method+results+conclusion`；建议有 `limitations`）；
  - `layout`（模板版式名）；`title`（一页一个 claim，短句）；`subtitle`（标题页）；
  - `bullets[]`：`{"text": "...", "source": "paper.pdf#b0004", "quote": "..."}`（每页 ≤6 条，
    写成可讲的短语，不贴段落）；
  - `evidence[]`：`{"what": "figure|table|section|text", "label": "Figure 2",
    "ref": "paper.pdf#b0005", "quote": "..."}`（每页 ≥1 条）；
  - `visuals[]`（可选）：`{"file": "figures/fig2.png", "caption": "Figure 2 | ...",
    "source_ref": "paper.pdf#b0005"}`；
  - `notes`：讲稿备注（过渡、强调、条件、可能被问到的问题与补充证据；≥25 字；不复述页面文字）。
- 页数 ≤ 上限；时长与页数匹配（建议 ≤2.5 页/分钟）；标题尽量一行，正文 3–5 条。

### Step 4 — 计划校验（硬门禁）

```bash
python3 "$SKILL/scripts/validate_plan.py" --work "$W" --input "$I"
```

必须 `RESULT: PASS`。检查：结构/页数上限（E1）、版式存在（E2）、证据与逐字引文（E3）、
数字有出处（E4）、备注不复述页面（E5）、字号阶梯下放得下（E6）、叙事角色覆盖（E7）、
图表文件与图注（E8）。有 `ERROR` 先修计划（补来源/改 quote/删无出处数字/拆页/精简/换版式）。

### Step 5 — 在模板里建页

```bash
python3 "$SKILL/scripts/build_deck.py" --input "$I" --work "$W" --out "$O"
```

输出 `<basename>.pptx` 与 `$W/build_report.json`：移除模板示例页、按 `layout` 建页、填
title/subtitle/body 占位符（按放得下的最大字号）、等比插入图表、写讲稿备注、模板无页脚/
页码占位符时加文本框。若 `builder` 是 `minimal-standalone`（python-pptx 不可用）→ 看
"异常处理"；若某页 `fallback_textbox` 为 true，检查版式是否选错。

### Step 6 — 渲染预览

```bash
python3 "$SKILL/scripts/render_preview.py" --work "$W" --out "$O"
```

- 若环境有 LibreOffice（`probe_env.py` 显示 Y）：自动转 PDF 并用 `pdftoppm` 生成
  `slide_NN.png`。
- 若没有：脚本会用 Pillow 画**示意预览**（`render_mode: schematic_preview`）并在
  `render_report.json`/`result.json` 标注。**更好的做法**：用运行时 **office-renderer** 工具
  把 `$O/<basename>.pptx` 渲染成 PDF，存到 `$O/<basename>.pdf`，然后重跑：
  `render_preview.py --work "$W" --out "$O" --pdf "$O/<basename>.pdf"`（会把
  `render_mode` 记为 `office_pdf` 并尽量生成逐页 PNG）。
- 看一遍预览（能看图就看）：标题/正文有无溢出、图表有无变形、备注是否对应、页码是否连续。

### Step 7 — 成稿校验（结构 + 内容）

```bash
python3 "$SKILL/scripts/validate_deck.py" --work "$W" --out "$O" --input "$I"
```

必须 `RESULT: PASS`。检查：页数与计划一致（D1）、母版/版式/主题未被改（D1）、标题占位符
与主张一致（D2）、bullet 都在且实际字号下不溢出（D3）、每页有备注且不复述（D4）、图片
媒体存在且未拉伸（D5）、页码/页脚（D6）、证据可解析 + 数字有出处（D7）、PDF 页数=页数
且 PNG 齐全（D8）。`ERROR` 回到 Step 3/5 修复后重跑。

### Step 8 — 证据映射、讲稿与结果

```bash
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

生成 `evidence_map.json`（逐页 claim→evidence→quote 解析、coverage、notes）、
`deck_notes.md`（逐页讲稿 + 叙事骨架）、`changes.md`（模板/版式映射、字号决策、检查、
限制、版本）、`result.json`。若 `output_contract` 字段名与产物名对不上，写
`$W/contract_map.json`（`{"<字段>": "<产物文件名>"}`）后重跑。`STATUS: ok` 才算完成。

### Step 9 — 收尾

- `ls -l /app/output` 对照 `output_contract`；不放中间文件。
- 确认 `result.json` 含 `case_id` 与每个契约字段；`limitations` 诚实（如渲染是示意预览）。
- 不提交/上传；只交 `/app/output`。
- 可选：`python3 "$SKILL/scripts/selfcheck.py" --work "$W"`（合成论文+模板，45 条断言）。

## 讲稿备注写法（与页面文字分离）

- 开场/过渡：这一页承接上一页什么、下一张要解决什么。
- 强调/条件：数字的对照条件、n、模型/细胞系、统计口径；哪些是 association、哪些是 causal。
- 预判问题：听众可能问什么、备选证据/图表编号/局限在哪里。
- **不要**把标题与 bullet 再念一遍；备注里可以出现页面上没有的细节，但事实必须来自论文。

## 异常处理

| 情况 | 处置 |
|---|---|
| python-pptx 不可用 | `build_deck.py` 会尝试 `pip install python-pptx`；仍不行则用最小 OOXML 兜底（无模板继承/无备注，`build_report.builder` 标注），并在 `limitations` 如实写；也可用运行时工具改走其他路径 |
| 无 LibreOffice / 无渲染器 | 用运行时 office-renderer 把 pptx 转 PDF，`render_preview.py --pdf <path>`；否则用 Pillow 示意预览并在结果里标 `render_mode=schematic_preview` |
| PDF 抽不出字 / 加密 | 用 PDF 文本工具抽到 `work/text/<name>.txt` + `--extra-text`；加密/扫描件用 OCR 工具；仍不行标 `unreadable`，不编造论文内容 |
| 图表是图片/公式是图片 | 作为 `visuals` 引用并写图注与 `source_ref`；公式/数据说明写进 bullet/notes，不假装提取了数值 |
| 模板缺所需版式 | 在 `template_summary.txt` 里选最接近的版式（如 `Title and Content`/`Two Content`/`Picture with Caption`/`Blank`），在 `changes.md` 记录；占位符缺失时用文本框回退并记录 |
| 字体缺失/主题被覆盖 | 不手动改字体名与主题色（保留主题继承）；若必须回退，在 `changes.md` 写清并检查预览是否崩版 |
| 文字放不下 | 拆页（在页数上限内）或精简 bullet/标题；不要压到 `min_pt` 以下；校验 E6 会拦 |
| 页数超限 | 合并/删减次要页，保留 title/problem/method/results/limitations/conclusion 主线 |
| 契约字段对不上 | 写 `work/contract_map.json` 映射；字段值用相对文件名 |
| 超时/预算 | 先交 `partial`（pptx + 示意 PDF + evidence_map），再补真实渲染与图表 |

## 限制

- 版式由模板决定；本 Skill 不设计新模板，也不改主题（保持模板字体/配色）。
- 讲稿备注由 Agent 撰写，本 Skill 校验"不复述页面"与长度，不评价讲稿文采。
- 图表只做等比插入与图注，不重绘论文图；PDF 文本抽取依赖环境工具，扫描件需 OCR。
- 渲染质量取决于环境渲染器；Pillow 示意预览只验证内容与版面估算，不等同 Office 渲染。
- 未在平台隐藏案例上运行，本包不宣称任何平台分数；`selfcheck.py` 只证明脚本链路可用。

## 文件分工

| 文件 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 python-pptx/Pillow/LibreOffice/pdftoppm/PDF 文本路线/字体 |
| `scripts/read_case.py` | `case_id`、`output_contract`、`deck_constraints`（听众/时长/页数/模板）、材料清单 |
| `scripts/extract_sources.py` | 材料 → `[bNNNN]` 块/表格/JSON 锚点 + `paper_index`（图题/表题/章节） |
| `scripts/inspect_template.py` | 模板 profile：画布/母版/版式/占位符几何/主题/字号阶梯/现有页 |
| `scripts/validate_plan.py` | 计划门禁 E1–E8（结构、版式、证据、数字、备注、fit、角色、图表） |
| `scripts/build_deck.py` | 按模板建 PPTX（python-pptx；兜底最小 OOXML）→ `build_report.json` |
| `scripts/pptxlib.py` | PPTX 检查（zip+XML）、文字度量/fit、等比缩放、建页、兜底写入 |
| `scripts/render_preview.py` | PDF/PNG 渲染（office-renderer / LibreOffice / Pillow 示意预览） |
| `scripts/validate_deck.py` | 成稿校验 D1–D8（版式/主题/标题/正文/备注/图片/页码/证据/渲染） |
| `scripts/finalize.py` | `evidence_map.json`、`deck_notes.md`、`changes.md`、`result.json` + 交付门禁 |
| `scripts/selfcheck.py` | 合成论文+模板端到端自检（45 条断言，含 8 条负例） |
| `reference/*.md` | deck_plan schema、页面/讲稿规则、质量清单、失败与处置 |
| `templates/deck_plan.template.json` | 演示计划模板 |
| `examples/` | 合成输入与示例输出（明确标注示例，非正式答案） |

## 最小调用示例（合成，非正式案例）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/inspect_template.py" --input "$I" --work "$W"
# 读 sources.txt + template_summary.txt → 写 $W/deck_plan.json
python3 "$SKILL/scripts/validate_plan.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/build_deck.py" --input "$I" --work "$W" --out "$O"
python3 "$SKILL/scripts/render_preview.py" --work "$W" --out "$O"   # 或 --pdf <runtime render>
python3 "$SKILL/scripts/validate_deck.py" --work "$W" --out "$O" --input "$I"
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`（`case_id=SELF-PPT-01`）与示例输出
`examples/example_output/` 仅为示例；复现：`python3 scripts/selfcheck.py --work work` →
`RESULT: PASS (45/45 checks)`。

## v2 学术版面与视觉质检增强（面向隐藏科研论文与真实模板）

1. **PDF 页码锚点与内嵌图表自动提取**：`extract_sources.py` 在抽取 PDF 文本时自动保留 `[page:N]` 页码锚点，并自动提取论文 PDF 内嵌图像到 `<work>/extracted_figures/`（过滤掉 <120×120 px 小图标与极端细条，在 `sources.txt` 列出页码与像素尺寸）。遇到纯 PDF 论文时，直接把关键实验图挂到对应结果/方法页的 `visuals[]`，不要做成纯文字 PPT。
2. **零重叠多栏布局与原生表格**：
   - 模板若含双内容占位符（如 Two Content / Comparison），`build_deck.py` 自动将要点填左栏、图表或表格填右栏，并清除未使用的空占位符（杜绝 Click to add text 残影）。
   - 单正文占位符同时包含 `bullets` 和 `visuals`/`table` 时，自动切换左右双栏（45.5% / 51%，超宽图 ar > 2.2 自动上下分栏并同步缩放正文框高度），**绝不把图片叠压在文字上**。
   - 多图同页自动按并排或 2×2 网格分配独立图注区；定量对比/队列/消融数据优先使用 `table: {headers, rows, caption, source_ref}` 渲染为原生可编辑 PPTX 表格（继承模板主题主色）。
   - 支持要点粗体导语（**关键词**：精炼证据）、页底关键结论条 `callout`（带主题色竖条）与人类可读出处行 `citation`（如 Source: Fig. 2, Table 1 (p. 4)）。
3. **E9 / D9 硬门禁（防泄露 + 几何防重叠 + 学术规范）**：
   - 严禁任何可见页面文字（标题/副标题/要点/图注/表格/callout/页脚）出现 `[b0001]` 内部锚点、`paper.md#`、`self-check`、`TODO`/`TBD` 或缺字方框 □（触发 E9/D9 硬报错）。
   - `validate_deck.py` 的 **D9 几何碰撞检测**逐页校验所有可见形状/图片/表格的 EMU 包围盒，存在非嵌套重叠（IoM > 12%）直接判 FAIL；同时核查标题不与首条要点逐字复述、不使用纯章节名做标题、单位规范（µm 而非 um）。
   - 渲染出 PNG 后，若当前环境具备视觉能力，先抽查渲染 PNG 确认无截断/大面积空洞/缺字后再执行 `finalize.py`。
