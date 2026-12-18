---
name: academic-template-layout-adaptation
description: 把已有学术演示稿（旧 PPTX）迁移到目标模板/版式：识别源稿与目标模板的母版、版式、占位符、主题字体/主题色与画布尺寸，按目标版式重排每页内容（标题/正文/图表/备注），做字号阶梯适配与长页拆分、图片等比适配、批量一致性（页脚/页码/标题位置/字号层级），并交付可编辑 PPTX、PDF/PNG 预览、迁移报告、逐页映射与变更记录。适用于「把旧组会稿套进新模板」「按会议/单位模板统一版式」「学术 PPT 模板与格式适配」「换模板后内容不能丢、图不能变形、字号不能太小」等请求；不负责论文内容重写、科研绘图或新模板设计。
---

# 学术 PPT 模板与格式适配：内容不丢、版式继承、整册一致

把一份**已有学术演示稿**迁移到一个**母版/版式型目标模板**：识别两边的母版、版式、
占位符、主题字体/主题色、画布尺寸与字号阶梯；把每页内容（标题、副标题、正文段落、
表格文字、图片、讲稿备注）按目标版式重排；用字号阶梯适配（放不下先缩字号，缩到下限仍
放不下就拆成续页）；图片等比缩放；整册统一页码/页脚/标题位置/字号层级；最后导出 PDF/PNG
并做结构+内容校验。

核心做法：**源稿 profile + 目标模板 profile → 确定性迁移计划（每页版式/字号/拆分/图片
映射）→ 在目标模板里重建（保留母版/版式/主题/占位符继承）→ 渲染 → 迁移校验（内容保留、
版式继承、字号/溢出、图片宽高比、批量一致性、导出）→ 迁移报告 + 逐页映射 + 结果**。
不是"换个配色"或"把旧页面截图贴进新模板"。

## 何时使用

- 「把这份旧 PPT 套进新模板」「按会议/单位模板统一版式」「换模板后内容不能丢、图不能变形、
  字号不能太小」「批量把多页改成一致版式」「学术 PPT 模板与格式适配」。
- 输入：`/input/case.json` + `/input/task.md` + 源稿 `.pptx` + 目标模板 `.pptx`
  （+ 可选论文/材料、版式要求：最小字号、页数上限、页脚/页码、图片 contain/crop）。
- 输出：可编辑 `<basename>.pptx`（默认 `adapted.pptx`）、PDF/PNG 预览、
  `migration_report.md`、`slide_mapping.json`、`changes.md`、符合 `output_contract` 的
  `result.json`。

**不适用**：论文内容重写/精读结论（用论文阅读/写作类 Skill）、科研绘图美化（用绘图类
Skill）、从零设计新模板；没有源稿时退化为"按模板建稿"并说明。

## 不变量（任何一步都不能破）

1. **内容不丢**：源稿每页的标题、副标题、正文段落、表格文字、讲稿备注、图片都必须出现在
   迁移后的稿子里（图片数量一致）；**不得截断/改写/删除**内容来腾空间——放不下就缩字号到
   下限，再拆续页（续页标题加 `(cont.)`，续页备注写"承接上一页"）。
2. **真模板、真继承**：目标稿必须用目标模板文件重建——保留母版、版式、主题字体/主题色
   （theme 部件与模板字节一致）、占位符继承与画布尺寸；源稿的母版/主题/配色不得残留。
3. **版式来自模板**：每页 `layout` 必须是目标模板里存在的版式（如 `Title Slide`、
   `Title and Content`、`Two Content`、`Picture with Caption`、`Section Header`、
   `Title Only`、`Blank`）；由内容类型选择并在报告里记录理由。
4. **字号阶梯**：标题 ≥14pt、正文 ≥`min_pt`（题面/`case.json` 给定，默认 14pt）、
   标题 > 正文；按目标占位符宽高自动缩字号（fit），缩到下限仍放不下 → 拆页，**不压到
   不可读、不溢出**。
5. **图片等比**：按源图宽高比等比缩放进内容区（默认 `contain`；题面明确要求 `fill/crop`
   才裁切并记录）；不拉伸、不出界。
6. **整册一致**：每页页码（模板占位符或文本框）、页脚文字、同版式下标题位置一致、字号
   层级一致；缺版式/缺占位符时才用文本框回退并在 `build_report.json`/报告记录。
7. **可编辑 + 可渲染**：交付 `.pptx`（逐页可编辑）+ 真实 PDF/PNG（优先 LibreOffice 或
   运行时 office-renderer；Pillow 示意预览只作最后兜底并如实标注）。
8. **诚实**：图表/SmartArt/嵌入对象的文字可迁移、图形本身不重建；动画/切换不迁移；
   模板缺版式、字体缺失、渲染降级、页数超上限都写进 `limitations` 与报告。
9. **不预置答案、不提交**：3 个固定案例各自从真实输入运行；只交 `/app/output`。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、源稿 `.pptx`、目标模板 `.pptx`、可选材料 |
| 工作目录 | `/app/work`（中间产物；图片抽取到 `/app/work/assets/`） |
| 输出目录 | `/app/output`（最终产物，按 `output_contract` 命名） |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；PPTX 用 python-pptx（缺失时最小 OOXML 兜底）；检查用标准库 |
| 输出 | `<basename>.pptx`、`<basename>.pdf`、`slide_NN.png`、`migration_report.md`、`slide_mapping.json`、`changes.md`、`result.json` |
| result.json | **必含 `case_id` + `output_contract` 每个字段**（值为相对文件名），另含 `status`、`artifacts`、`checks`、`coverage`、`sources`、`limitations` |
| 状态 | `ok`（pptx+pdf+预览+校验通过）｜`partial`（缺预览/PNG）｜`failed`（门禁失败）；不手改 |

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

记下 `pptx_build`、`render_pdf`、`CASE_ID`、`output_contract` 字段→产物建议映射、
`deck_constraints`（`template` / `source_deck` / `min_pt` / `max_slides` / `page_numbers` /
`footer_text` / `crop` 等）。**完整读 `/input/task.md`**：版式要求、最小字号、页数上限、
必须保留的要素、必须交付的文件名。

### Step 1 — 抽取文本材料（可选，供报告引用）

```bash
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
```

PDF 抽不出字时用运行时 PDF 文本工具抽到 `$W/text/<name>.txt` 后 `--extra-text "$W/text"`；
源稿/模板的文字也会被 `pptx_text` 抽取为锚点。若没有论文材料，此步只建索引。

### Step 2 — 检查源稿与目标模板

```bash
python3 "$SKILL/scripts/inspect_pptx.py" --input "$I" --work "$W"
```

输出：
- `$W/template_profile.json` + `template_summary.txt`：画布尺寸、母版、**每个版式及占位符
  几何**（含从母版继承的位置）、主题字体/主题色、字号阶梯、模板自带页数。
- `$W/source_deck_profile.json` + `source_deck_summary.txt`：源稿逐页的形状、文本、
  字号、图片媒体、表格文字、讲稿备注、版式名。

**核对**：源稿页数、每页标题/正文/图片/备注是否识别到；目标模板有哪些版式可用；两边画布
比例（如 4:3 → 16:9）与主题字体差异。若源稿未识别到，用 `source_deck_summary.txt` 检查
是否用了非标准占位符/文本框。

### Step 3 — 生成迁移计划

```bash
python3 "$SKILL/scripts/plan_migration.py" --input "$I" --work "$W"
```

输出 `$W/migration_plan.json` 与 `$W/slide_mapping.json`：
- 每页内容抽取：标题（title/ctrTitle 占位符，否则首个短文本）、副标题（subTitle 或首页
  第二文本）、正文段落（非标题/非页脚文本 + 表格文字逐行）、图片（从源稿 `ppt/media`
  抽取到 `$W/assets/src_s<页>_<n>.<ext>`，记录源像素与宽高比）、讲稿备注。
- 版式选择：首页+副标题 → `Title Slide`；正文+图片 → `Two Content`（或 `Title and Content`）；
  仅正文 → `Title and Content`；仅图片 → `Picture with Caption`；仅标题/章节 → `Title Only`/
  `Section Header`；仅当模板没有该版式才退化到最接近的版式。
- 字号 fit：标题在标题占位符内 fit（起始 `title_pt`=32，下限 ≥14）；正文在正文占位符内
  fit（起始 `body_pt`=20，下限 `min_pt`）；**缩到 `min_pt` 仍放不下 → 按 bullet 贪心拆成
  续页**（标题加 `(cont.)`，图片只放首页，备注：首页保留原文，续页写承接说明）。
- 图片：`contain`（默认）或题面要求的 `crop`；记录 `image_fit`。
- 约束：`max_slides`（超限时保留内容并记 limitation）、`page_numbers`、`footer_text`。
- `source_coverage`：每个源页 → 目标页列表、标题、bullet 数、图片数、备注是否保留。

**核对输出表**：每个源页都有 target；长页是否拆成续页；字号是否 ≥ 下限；图片是否各只
出现一次；若 `WARN` 说某页标题/正文放不下，回 Step 3 前先精简（但不得删内容——拆页）。

### Step 4 — 在目标模板里重建

```bash
python3 "$SKILL/scripts/migrate_deck.py" --input "$I" --work "$W" --out "$O"
```

输出 `<basename>.pptx` 与 `$W/build_report.json`：移除模板示例页；按计划的版式建页；
填 title/subtitle/body 占位符（用 fit 字号）；把 `$W/assets` 里的图片按内容区等比插入；
写讲稿备注；模板版式无页码/页脚占位符时加文本框（位置右下/左下）。若 `builder` 是
`minimal-standalone`（python-pptx 不可用）→ 看"异常处理"。

### Step 5 — 渲染预览

```bash
python3 "$SKILL/scripts/render_preview.py" --input "$I" --work "$W" --out "$O"
```

- 有 LibreOffice：自动转 PDF + `pdftoppm` 生成 `slide_NN.png`。
- 没有：Pillow 示意预览（`render_mode: schematic_preview`）。**更好**：用运行时
  **office-renderer** 把 `$O/<basename>.pptx` 转成 PDF 存到 `$O/<basename>.pdf`，再跑
  `render_preview.py --input "$I" --work "$W" --out "$O" --pdf "$O/<basename>.pdf"`。
- 看一遍预览：标题/正文有无溢出、图片有无变形、页码/页脚是否连续、续页标题是否正确。

### Step 6 — 迁移校验（硬门禁）

```bash
python3 "$SKILL/scripts/validate_migration.py" --work "$W" --out "$O" --input "$I"
```

必须 `RESULT: PASS`：
- M1 模板保真：页数=计划、母版/版式/主题来自目标模板（theme 字节一致）、计划版式=成稿版式
- M2 内容保留：每个源页已映射；源标题+每个段落出现在目标页（计划与成稿都要有）；图片数量
  一致；源讲稿备注保留
- M3 占位符：每页标题非空；正文占位符在 bullets 存在时使用；文本框回退仅在记录处
- M4 字号/溢出：标题 ≥14pt、正文 ≥`min_pt`、标题>正文；按实际字号不溢出
- M5 图片：媒体存在、宽高比误差 ≤3%（除非记录 crop）、不出界
- M6 批量一致：每页页码/页脚、同版式标题位置一致
- M7 渲染：PDF 页数=页数、PNG 齐全、渲染模式记录
- M8 备注：源备注保留；每页备注非空
`ERROR` 回到 Step 3/4 修复后重跑（不要改校验脚本）。

### Step 7 — 迁移报告、映射与结果

```bash
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

生成 `migration_report.md`（源→目标页表、版式/字号/图片决策、构建决策、检查、限制、
版本）、`slide_mapping.json`（逐页映射 + 保留/适配/不保留清单 + 备注长度）、`changes.md`、
`result.json`。若 `output_contract` 字段名与产物名对不上，写 `$W/contract_map.json`
（`{"<字段>": "<产物文件名>"}`）后重跑。`STATUS: ok` 才算完成。

### Step 8 — 收尾

- `ls -l /app/output` 对照 `output_contract`；不放中间文件。
- 确认 `result.json` 含 `case_id` 与每个契约字段；`limitations` 诚实（图表图形未重建、
  动画未迁移、渲染模式等）。
- 不提交/上传；只交 `/app/output`。
- 可选：`python3 "$SKILL/scripts/selfcheck.py" --work "$W"`（合成源稿+模板，41 条断言）。

## 版式适配决策表（写计划/报告时用）

| 源页内容 | 目标版式（优先顺序） | 备注 |
|---|---|---|
| 首页 + 副标题 | `Title Slide` → `Title and Content` | 副标题填入 subTitle 占位符 |
| 标题 + 正文 | `Title and Content` → `Title Only` | 正文用正文占位符；超长拆续页 |
| 标题 + 正文 + 图片 | `Two Content` → `Title and Content` | 图片等比放入内容区（下半/右半） |
| 标题 + 仅图片 | `Picture with Caption` → `Content with Caption` → `Title and Content` | 图注可写进备注/报告 |
| 仅标题/章节 | `Section Header` → `Title Only` | 章节页保留 |
| 仅正文无标题 | `Title and Content`（标题取首个短文本或 `Slide N`） | 在报告记录 |

- 字号：`title_pt` 32→≥14；`body_pt` 20→`min_pt`（默认 14）；标题必须大于正文。
- 图片：`contain`（默认）等比缩放到内容区并居中；`crop` 仅当题面明确要求 fill/crop。
- 页码/页脚：优先继承模板版式；模板无占位符时加文本框（右下页码、左下页脚），并记录。

## 异常处理

| 情况 | 处置 |
|---|---|
| python-pptx 不可用 | `migrate_deck.py` 会尝试 `pip install python-pptx`；仍不行用最小 OOXML 兜底（无模板继承/无备注，`builder` 标注），在 `limitations` 如实写 |
| 无 LibreOffice / 无渲染器 | 用运行时 office-renderer 转 PDF，`render_preview.py --pdf`；否则示意预览并标 `schematic_preview` |
| 源稿是扫描图片/整页截图 | 无法抽取文本：标 `unreadable`/limitation，不编造内容；保留图片等比放入模板 |
| 源稿有图表/SmartArt/嵌入对象 | 文字可迁移（表格逐行）；图形本身不重建，在 `limitations` 列出 `unsupported_shapes` |
| 模板缺所需版式 | 选最接近的版式（见决策表），在 `migration_report.md` 记录；占位符缺失时文本框回退并记录 |
| 长页放不下 | 缩字号到 `min_pt`；仍放不下按 bullet 拆续页（标题 `(cont.)`，图片只放首页）；不删内容 |
| 页数超上限 | 保留内容（拆页）并记 limitation；或与用户确认是否允许合并——不要截断 |
| 图片被拉伸/出界 | 用计划里的等比 fit；校验 M5 会拦；不要手改宽高 |
| 字体缺失/主题被覆盖 | 不手改主题字体/主题色；保留模板 theme；预览里如字体回退，在报告记录 |
| 页码/页脚缺失 | 检查模板版式是否有占位符；无则加文本框；校验 M6 会拦 |
| 契约字段对不上 | 写 `work/contract_map.json` 映射；字段值用相对文件名 |
| 超时/预算 | 先交 `partial`（adapted.pptx + 示意 PDF + migration_report），再补真实渲染 |

## 限制

- 版式由目标模板决定；本 Skill 不设计新模板，不改主题（保持模板字体/配色/画布）。
- 图表/SmartArt/嵌入对象的图形不重建，只迁移文字；动画/切换不迁移。
- 图片只做等比缩放（可选裁切），不做重新绘制或文字重排。
- 讲稿备注原样保留（续页补承接说明），不做改写润色。
- 渲染质量取决于环境渲染器；Pillow 示意预览只验证内容与版面估算，不等同 Office 渲染。
- 未在平台隐藏案例上运行，本包不宣称任何平台分数；`selfcheck.py` 只证明脚本链路可用。

## 文件分工

| 文件 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 python-pptx/Pillow/LibreOffice/pdftoppm/PDF 文本/字体 |
| `scripts/read_case.py` | `case_id`、`output_contract`、`deck_constraints`（template/source/min_pt/max_slides/page/footer/crop） |
| `scripts/extract_sources.py` | 文本材料 → `[bNNNN]` 锚点 + `paper_index`（可选） |
| `scripts/inspect_pptx.py` | 源稿 + 模板 profile（版式/占位符几何含母版继承/主题/字号阶梯/逐页形状与备注） |
| `scripts/plan_migration.py` | 抽取内容、选版式、fit 字号、长页拆续页、图片等比映射、映射与覆盖 → `migration_plan.json`/`slide_mapping.json` |
| `scripts/migrate_deck.py` | 在目标模板里重建 PPTX（python-pptx；兜底最小 OOXML）→ `build_report.json` |
| `scripts/pptxlib.py` | PPTX 检查（zip+XML）、占位符继承几何、文字度量/fit、等比缩放、建页、兜底写入 |
| `scripts/render_preview.py` | PDF/PNG（office-renderer / LibreOffice / Pillow 示意预览） |
| `scripts/validate_migration.py` | 迁移校验 M1–M8（模板保真/内容保留/占位符/字号溢出/图片/一致性/渲染/备注） |
| `scripts/finalize.py` | `migration_report.md`、`slide_mapping.json`、`changes.md`、`result.json` + 交付门禁 |
| `scripts/selfcheck.py` | 合成源稿+模板端到端自检（41 条断言，含 8 条负例） |
| `reference/*.md` | 迁移决策规则、版式/字号/图片规则、质量清单、失败与处置 |
| `templates/migration_plan.template.json` | 迁移计划模板（字段说明） |
| `examples/` | 合成输入与示例输出（明确标注示例，非正式答案） |

## 最小调用示例（合成，非正式案例）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/inspect_pptx.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/plan_migration.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/migrate_deck.py" --input "$I" --work "$W" --out "$O"
python3 "$SKILL/scripts/render_preview.py" --input "$I" --work "$W" --out "$O"   # 或 --pdf <runtime render>
python3 "$SKILL/scripts/validate_migration.py" --work "$W" --out "$O" --input "$I"
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`（`case_id=SELF-MIG-01`）与示例输出
`examples/example_output/` 仅为示例；复现：`python3 scripts/selfcheck.py --work work` →
`RESULT: PASS (41/41 checks)`。
