---
name: editable-graphical-abstract
description: 从科研材料（论文/实验记录/数据表）生成单页、可编辑、可追溯的图形摘要（graphical abstract / 机制示意图 / figure 重绘）：抽取研究问题—方法—实体关系—核心结果—结论四要素，用真实数据重绘图表，交付分层且文字可编辑的 SVG 源文件 + PNG/PDF 导出 + 逐元素来源映射（source_map.json）与版本记录。适用于「做一张 graphical abstract」「把 figure03 重绘成可编辑图稿」「机制图/流程图排版」「科研单页视觉摘要，要有可编辑源文件和来源可核验」等请求；不适用于论文正文写作、统计分析、实验方案设计或像素级局部修图。
---

# 可编辑科研图形摘要：从来源材料到可核验的单页图稿

把一组科研材料（论文段落、实验记录、数据表）变成**一张单页、分层、文字可编辑、每个元素
都能追到来源**的图形摘要：研究问题 → 方法/机制 → 核心结果 → 结论，用真实数据画图，交付
`SVG`（可编辑源文件）+ `PNG`/`PDF` 导出 + `source_map.json` + `edit_log.md` + `result.json`。

核心做法：**先把材料抽成带锚点的证据块 → Agent 写一份结构化内容模型（每个实体/关系/结果
都带 `source` 与逐字 `quote`）→ 脚本从真实数据文件重算图表数值 → 确定性渲染分层 SVG →
校验门禁 → 导出并记录**。不靠生图模型"凭印象画图"，也不把正文图表简单缩排在一起。

## 何时使用

- 「根据这篇论文/这份材料做一张 graphical abstract」「把 figure03 画成可编辑的图稿」
  「画一张机制示意图/流程图，标出来源」「把核心结果做成单页视觉摘要，要能回到原文核对」。
- 输入：`/input/case.json` + `/input/task.md` + 材料（PDF/DOCX/MD/TXT/CSV/TSV/JSON/图片）。
- 输出：可编辑源文件（分层 SVG，文字保持 `<text>`）、PNG/PDF 导出、来源映射、版本记录、
  符合 `output_contract` 的 `result.json`。

**不适用**：论文正文/基金写作、统计建模、实验方案设计、对已有位图做像素级局部修图
（那是图像编辑类 Skill）；需要把示意图当实验数据展示（示意图必须明确标注 "schematic"）。

## 不变量（任何一步都不能破）

1. **科学内容只来自输入**：实体、关系方向、数值、单位、结论必须能在材料里找到出处；
   不新增材料没有的实体/通路/数字，不把示意图当实验数据。
2. **每个图元有来源**：`entities`/`relations`/`results`/`methods`/`question`/`conclusion`/
   `charts` 都要带 `source`（`文件#bNNNN` 块锚点或 `文件#table`）；写了 `quote` 就必须是
   来源块里的**逐字**片段（校验脚本会查）。
3. **数字必须可复算**：图上所有数值结果要么是来源块里逐字出现的数字（`results[].value`），
   要么由 `chart_data.py` 从 `data_file` 重算（均值/总和/中位数/计数 + SD/SEM）；不手填
   图表数值。
4. **可编辑源文件**：SVG 必须保留 `<text>`（不转曲）、有命名图层（`data-layer`）、每个
   元素带 `data-ref`；同时导出 PNG 与 PDF。
5. **四要素齐全**：研究问题、方法（或机制/实体关系）、核心结果、结论；再加图例、单位、
   比例尺（如材料给出）、图注、不确定性与限制。
6. **诚实**：材料缺关键数值、实体有歧义、PDF 无法抽取、字体缺失、导出降级（PDF 为栅格
   回退）都要在 `result.json` 的 `limitations`/`uncertainty` 与 `edit_log.md` 写清；
   未读到的内容不写"已核对"。
7. **不预置答案、不提交**：3 个固定案例各自从真实输入运行；只交 `/app/output`；不把示例
   当正式结果。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下材料（PDF/DOCX/MD/TXT/CSV/TSV/JSON/图片） |
| 工作目录 | `/app/work`（中间产物） |
| 输出目录 | `/app/output`（最终产物，按 `output_contract` 命名） |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；SVG 用纯标准库，PNG/PDF 用 Pillow 或外部转换器 |
| 输出 | `<basename>.svg`、`<basename>.png`、`<basename>.pdf`、`source_map.json`、`edit_log.md`、`result.json`（`basename` 默认 `graphical_abstract`，按 `output_contract` 调整） |
| result.json | **必含 `case_id` + `output_contract` 每个字段**（值为相对文件名），另含 `status`、`artifacts`、`checks`、`validation`、`layout`、`sources`、`uncertainty`、`limitations` |
| 状态 | `ok`（全部产出且无警告）｜`partial`（有产出但缺导出或有溢出/降级）｜`failed`（门禁失败）；由 `finalize.py` 按实情填写，不手改 |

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

记下 `png/pdf/pdf_text` 路线、`CASE_ID`、`output_contract` 字段与建议映射、材料清单。
**完整读 `/input/task.md`**：画布尺寸/方向、目标 figure、必须覆盖的要素、必须交付的文件名
往往写在这里或 `case.json` 的 `constraints`/`output_contract` 里。

### Step 1 — 抽取带锚点的证据

```bash
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
```

输出 `$W/sources.txt`（每段带 `[bNNNN]` 锚点）与 `$W/sources.json`（`refs` 索引）。
- PDF 优先 `pdftotext`/PyMuPDF/pdfplumber/pypdf；若 `ERRORS` 报 PDF 无法抽取，用运行时
  **PDF 文本工具**抽取文本，存为 `$W/text/<文件名>.txt`，再跑
  `extract_sources.py --input "$I" --work "$W" --extra-text "$W/text"`。
- CSV/JSON 会生成 `#table` 与 `#row:N` 锚点；JSON 可用 `case.json#/路径`。
- 图片材料只有元数据；用你的看图能力（或 OCR 工具）核对图中文字，并在模型里写 `quote`。

**逐字核对**：`quote` 必须是块里的原文片段（空白归一化后包含即可）；数字、单位、上下标、
希腊字母、基因/化合物大小写都要对。

### Step 2 — 写内容模型 `$W/graphical_abstract.json`

按 `$SKILL/reference/model_schema.md`（模板 `$SKILL/templates/graphical_abstract.template.json`）：

- `narrative`：`question` / `methods[]` / `results[]`（`label`+`value`+`unit`+`source`+`quote`）/
  `conclusion`，全部带 `source`（+ 能写就写 `quote`）。
- `panels[]`：面板与角色（`question`/`method`/`diagram`/`results`/`conclusion`），可给
  `weight` 调宽度；默认按角色自动生成五面板。
- `entities[]`：`id`、`label`、`kind`、`panel`、`source`、`quote`（`source` 是证据引用）。
- `relations[]`：`from`、`to`（实体 id）、`label`、`effect`（`activate`/`inhibit`/…）、
  `style`（`arrow`/`inhibit`/`dashed`/`both`）、`panel`、`source`、`quote`。
- `charts[]`：`id`、`type`（`bar`/`dot`/`line`）、`data_file`、`x`、`y`、`series`（可选）、
  `aggregate`（`mean`/`sum`/`median`/`min`/`max`/`count`/`first`）、`error`（`sd`/`sem`/`none`）、
  `sort`（`x`/`value`/`none`）、`unit`、`title`、`panel`、`source`。
- `color_map.legend[]`（颜色+图案，色觉友好）、`caption`、`uncertainty[]`、`sources[]`、
  `limitations[]`、`canvas{width,height,orientation}`（以题面/`constraints` 为准）。
- **只写材料支持的内容**；材料没有的结果不要凑；缺失就写进 `uncertainty`/`limitations`。

### Step 3 — 从真实数据重算图表数值

```bash
python3 "$SKILL/scripts/chart_data.py" --input "$I" --work "$W"
```

输出 `$W/chart_values.json`（每组标签/数值/误差、`n_rows_used`、跳过行数）。报错（列名不存在、
文件不存在、无数字）就回去改 `charts[]` 的 `data_file`/`x`/`y`，**不要手填 `values`**。
若模型里写了 `values`，脚本会与重算值比对，不一致会在校验阶段报错。

### Step 4 — 内容校验（硬门禁）

```bash
python3 "$SKILL/scripts/validate_model.py" --work "$W" --input "$I"
```

必须 `RESULT: PASS`。它会查：四要素/面板、每个元素的 `source` 是否可解析、`quote` 是否逐字、
结果数值是否在来源块里出现、图表数值是否由数据重算且一致、画布是否符合约束、颜色格式。
有 `ERROR` 先修模型（补来源/改 quote/删掉无出处的数字），**不要改校验脚本**。

### Step 5 — 渲染可编辑图稿并导出

```bash
python3 "$SKILL/scripts/render_ga.py" --input "$I" --work "$W" --out "$O"
```

输出：`$O/graphical_abstract.svg`（分层、活文字、`data-ref`）、`.png`、`.pdf`；
`$W/layout_report.json`（面板几何、字号缩放、溢出）与 `$W/render_report.json`（导出路线）。
- 若 `layout_report.json` 的 `overflow` 非空：精简面板文字（不是删科学内容）、拆步骤、
  调 `weight` 或字号，然后重跑；**不要靠压到不可读**（渲染器最小缩放到 0.58）。
- 若 PNG/PDF 缺失（环境无 Pillow 且无转换器）：用运行时渲染/浏览器工具把 SVG 转成
  PNG/PDF，保存到 `$O`；仍不行则在 `edit_log.md`/`limitations` 如实写。
- **目视自检**（能看图就看）：四要素顺序是否清楚、实体/箭头方向是否与关系清单一致、
  图例/单位/来源标签是否可读、有没有文字压盖或出界。发现问题改模型重跑，不要手改 PNG。

### Step 6 — 交付门禁与结果文件

```bash
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

若 `output_contract` 字段名与产物名对不上，写 `$W/contract_map.json`
（`{"<contract 字段>": "<产物文件名>"}`）后重跑。`finalize.py` 生成：
`source_map.json`（元素→来源→引用/数值，含图表重算 provenance）、`edit_log.md`、
`result.json`；并校验 SVG 有活文字/图层/`data-ref`、PNG/PDF 是合法文件、无溢出、契约字段齐全。
`STATUS: ok` 才算完成；`partial` 时把 `limitations` 读一遍，能补就补。

### Step 7 — 收尾

- `ls -l /app/output` 对照 `output_contract` 逐字段确认；不要把中间文件放进去。
- 确认 `result.json` 含 `case_id` 与每个 `output_contract` 字段；`status` 与 `limitations` 诚实。
- 不提交/上传任何东西；只交 `/app/output`。
- 可选：`python3 "$SKILL/scripts/selfcheck.py" --work "$W"` 用合成样例跑通全链路（不依赖
  隐藏案例，验证脚本完好）。

## 版式与视觉规则（渲染器内置，写模型时知道即可）

- 画布默认 1600×1000（横版）/ 1000×1400（竖版）；以题面/`constraints` 为准（校验会查）。
- 面板按 `question → method → diagram → results → conclusion` 排列；`weight` 调宽高比例；
  内容放不下时渲染器自动缩字号（≥0.58）并记录 `overflow`。
- 机制面板：实体画成命名节点；每条关系一行 `[source] --label--> [target]`，抑制画 T 形头、
  间接画虚线、双向画两端箭头；箭头语义在图内说明。
- 图表：横向条形/点图/折线；数值来自 `chart_data.py`；有误差列时画误差线；单位写在图注与
  坐标说明；`sort: "x"` 对数值标签按数值排序。
- 颜色：角色固定色板；分类数据用 Okabe–Ito 色板 + 图案（solid/hatch/dots/cross）双编码，
  保证色觉差异与灰度打印下仍可区分；图例列在底部。
- 每个关键元素带 `[bNNNN]` 来源标签；SVG 里同时写 `data-ref`，便于机器核对。
- 图注写明：这是什么图、数据来源文件、聚合方式（mean ± SD, n=…）、可编辑源文件名。

## 异常处理

| 情况 | 处置 |
|---|---|
| PDF 抽不出文字 / 扫描件 | 用 PDF 文本工具（必要时 OCR 工具）抽到 `$W/text/<name>.txt`，`extract_sources.py --extra-text`；仍不行就把该材料标为 `unreadable` 写进 `limitations`，不编造内容 |
| 材料缺关键数值/单位 | 不补造；写入 `uncertainty`，用文字描述定性结论；图上不画无出处的数字 |
| 实体有歧义/命名不一致 | 用材料里的原名并在 `quote` 标注；同一实体只用一个 id；歧义写进 `uncertainty` |
| 图表列名/数据格式不符 | 读 `sources.txt`/数据文件头，改 `charts[]` 映射；支持 CSV/TSV/JSON（list of dict / dict of lists） |
| 面板文字放不下 | 精简措辞、拆步骤、调 `weight`、减少装饰性文字；保留科学内容与来源标签 |
| 无 Pillow/转换器 | 用运行时渲染/浏览器工具把 SVG 转 PNG/PDF；仍不行则只交 SVG 并在 `result.json` 标 `partial` + `limitations` |
| 中文字体缺失 | `probe_env.py` 的 `fonts` 为空时设置 `GA_CJK_FONT=/path/to/NotoSansCJK-Regular.ttc`；PNG 字形缺失就换字体重跑；SVG 仍可用系统字体回退 |
| 输出契约字段不匹配 | 写 `$W/contract_map.json` 映射；未知字段不要乱猜，按 `task.md` 的说明映射 |
| 超时/预算 | 先跑通 `extract → 简化模型 → render → finalize` 拿到 `partial` 交付，再补全细节 |

## 限制

- 适合**单页叙述型**图形摘要（问题—方法—机制—结果—结论）；不是任意自由版式的海报设计器，
  也不做位图像素级修图。
- 图表类型为条形/点图/折线，自动聚合 mean/sum/median/min/max/count/first 与 SD/SEM；
  复杂统计（回归、显著性检验）需在来源里给出结论数值，本 Skill 不重算统计检验。
- 机制面板是"关系行"清单式表达（清晰、可核对），不是自由拓扑布局；节点很多时可能放不下。
- 布局确定性：同一模型 + 同一数据 → 同一 SVG；修改模型会改变布局。
- 未在平台隐藏案例上运行，本包不宣称任何平台分数；`selfcheck.py` 只证明脚本链路可用。

## 文件分工

| 文件 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 Python 模块、转换器、字体、PDF 文本路线 → `env_report.json` |
| `scripts/read_case.py` | 读 `case.json`/`task.md`，提取 `output_contract`、约束、材料清单 → `case_summary.json` |
| `scripts/extract_sources.py` | 材料 → `[bNNNN]` 块/表格/JSON 锚点 → `sources.json` + `sources.txt`；`resolve_ref()` |
| `scripts/chart_data.py` | 从真实数据文件重算每组数值/误差 → `chart_values.json` |
| `scripts/validate_model.py` | 硬门禁：来源/引用/数值/图表/画布/颜色（E1–E8） |
| `scripts/render_ga.py` | 构建场景、五面板布局、自动缩放、图表、图例/图注、SVG/PNG/PDF 导出 |
| `scripts/gfxlib.py` | 双后端绘图库（SVG 纯标准库；PNG 用 Pillow；PDF 多级回退）、字体查找、换行 |
| `scripts/finalize.py` | `source_map.json` + `edit_log.md` + `result.json` + 交付门禁 |
| `scripts/selfcheck.py` | 合成案例端到端自检（38 条断言，含负例） |
| `reference/*.md` | 内容模型 schema、视觉/来源规则、质量清单、异常处理 |
| `templates/graphical_abstract.template.json` | 内容模型模板 |
| `examples/` | 合成输入与示例输出（明确标注示例，非正式案例答案） |

## 最小调用示例（合成，非正式案例）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
# 读 $W/sources.txt → 写 $W/graphical_abstract.json（模板见 templates/）
python3 "$SKILL/scripts/chart_data.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/validate_model.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/render_ga.py" --input "$I" --work "$W" --out "$O"
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`（`case_id=SELF-GA-01`）与示例输出
`examples/example_output/` 仅为示例；复现：
`python3 scripts/selfcheck.py --work work` → `RESULT: PASS (38/38 checks)`。
