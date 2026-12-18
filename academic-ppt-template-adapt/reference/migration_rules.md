# 迁移规则：内容抽取 → 版式选择 → 字号适配 → 图片 → 一致性

## 1. 内容抽取（`plan_migration.py`）
- **标题**：优先 `title`/`ctrTitle` 占位符；否则首个 ≤160 字符的非页脚文本；否则 `Slide N`。
- **副标题**：`subTitle` 占位符；首页第二个非标题文本。
- **正文**：所有非标题/副标题/页脚/日期/页码的文本形状，按段落逐条；表格文字按行；不截断。
- **图片**：`p:pic` 的 `r:embed` → `ppt/media/*`，抽出到 `work/assets/src_s<页>_<n>.<ext>`，
  记录源像素与宽高比。
- **备注**：`notesSlide` 全文原样保留。

## 2. 版式选择（只用目标模板里存在的版式）
| 源页内容 | 优先版式 | 退化 |
|---|---|---|
| 首页 + 副标题 | Title Slide | Title and Content |
| 正文 + 图片 | Two Content | Title and Content |
| 仅正文 | Title and Content | Title Only |
| 仅图片 | Picture with Caption | Content with Caption → Title and Content |
| 仅标题 / 章节 | Title Only / Section Header | Title and Content |
| 仅副标题（首页） | Section Header | Title Slide |
| 无标题无正文 | Blank | Title Only |

## 3. 字号适配与拆页
- 标题：起始 32pt（或 `title_pt`），在标题占位符宽高内 fit，下限 ≥14pt；仍放不下记录
  limitation（不删标题）。
- 正文：起始 20pt（或 `body_pt`），fit 到正文占位符，下限 `min_pt`（题面/`case.json`，
  默认 14pt）。
- **拆页**：在 `min_pt` 下按 bullet 贪心分块（每块都 fit）；续页用同一版式，标题加
  `(cont.)`，图片只放首页，首页保留源备注，续页备注写承接说明。页数上限只记录 warning，
  **不截断内容**。
- 标题必须大于正文（校验 M4）。

## 4. 图片适配
- 默认 `contain`：`scale = min(box_w/src_w, box_h/src_h)`，等比缩放并在内容区居中；
  宽高比误差 ≤3%（校验 M5）。
- 仅当题面/`case.json` 明确要求 `fill`/`crop` 时才裁切（`image_fit: crop`，校验放行）。
- 图片框不得超出幻灯片边界。

## 5. 整册一致性
- 页码：每页一个（模板版式有 `sldNum` 占位符且被继承，或右下文本框）。
- 页脚：模板版式有 `ftr` 占位符或左下文本框（`footer_text`）。
- 标题位置：同版式的标题占位符 top 一致（误差 ≤0.02in，校验 M6）。
- 主题：目标模板的 `ppt/theme/*` 字节保留；不手改字体/配色。
- 母版/版式：目标模板的 master/layout 部件保留；模板自带示例页移除并记录。

## 6. 报告与映射
- `slide_mapping.json`：源页 → 目标页（含续页）、版式、标题、bullet 数、图片、fit、备注长度；
  以及 preserved / adapted / not_preserved 清单。
- `migration_report.md`：映射表、版式/字号/图片决策、构建决策、检查、限制、版本。
- `changes.md`：改了什么（主题/画布/字号/图片/页码），版本记录。
