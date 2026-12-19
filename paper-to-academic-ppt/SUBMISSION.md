# SUBMISSION — 论文转学术 PPT：页级主张 + 证据映射 + 模板内可编辑演示

## 好任务

**真实问题**：论文是连续叙述，学术 PPT 是页级离散表达。现有 AI 生成 PPT 最常见的失败不是
"生成不出幻灯片"，而是生成一份看起来像 PPT、却进不了真实科研流程的产物：把摘要和正文段落
按顺序贴进页面，主线丢失；图号与正文引用错位；示意图被当成实验数据；数值与单位在搬运中被
改写；长句塞进窄文本框后溢出或缩成看不清的字号；模板的标题/页脚/配色被覆盖；讲稿备注缺失
或只是把页面文字重复一遍；换机器打开后字体替换、版面崩坏。

**为什么值得做**：一篇论文变成可讲的学术汇报，必须同时满足：主线与论文贡献一致（不是按
段落顺序搬运）；每一页的内容能回溯到论文的图、表、章节或原句；成品能在指定模板与软件中
打开、放映、逐页编辑，并可由他人按记录复跑。把「论文证据锚点 → 叙事骨架 → 页级计划 →
模板内建页 → 结构/内容校验 → 证据映射/讲稿/版本记录」固化为可重复流程，才能让 PPT 进入
真实的组会/会议/答辩流程，也才能被公平比较（平台固定 3 案例、基础 Agent vs Skill Agent）。

**边界**：不做论文精读结论生成、科研绘图美化、论文写作润色；只对"论文内容如何变成可讲、
可核验、可编辑的学术 PPT"负责。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、不变量、运行契约、
Step 0–9 可复制命令、讲稿写法、异常表、限制）。

**文件清单**（文本文件，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、不变量、命令、讲稿规则、异常处理、限制 |
| `scripts/probe_env.py` | 探测 python-pptx/Pillow/LibreOffice/pdftoppm/PDF 文本/字体 |
| `scripts/read_case.py` | `case_id`、`output_contract` 字段→产物映射建议、`deck_constraints`（听众/时长/页数/模板）、材料清单 |
| `scripts/extract_sources.py` | 论文/材料 → `[bNNNN]` 块 + 表格/JSON 锚点 + `paper_index`（Figure/Table/章节） |
| `scripts/inspect_template.py` | 模板 profile：画布、母版、版式、占位符几何、主题字体/色、字号阶梯、模板自带页 |
| `scripts/validate_plan.py` | 计划门禁 E1–E8：结构/页数上限、版式存在、证据与逐字引文、数字有出处、备注不复述、字号 fit、角色覆盖、图表文件 |
| `scripts/build_deck.py` | 按模板建 PPTX（python-pptx；模板示例页移除、占位符填充、等比插图、讲稿、页码/页脚、主题继承） |
| `scripts/pptxlib.py` | 纯标准库 PPTX 检查（zip+XML）+ 文字度量/fit + 等比缩放 + python-pptx 建页 + 最小 OOXML 兜底 |
| `scripts/render_preview.py` | PDF/PNG：office-renderer 提供的 PDF → LibreOffice → Pillow 示意预览（如实标注） |
| `scripts/validate_deck.py` | 成稿校验 D1–D8：页数/版式/主题哈希、标题/正文/溢出、备注、图片宽高比、页码页脚、证据/数字、PDF 页数与 PNG |
| `scripts/finalize.py` | `evidence_map.json`、`deck_notes.md`、`changes.md`、`result.json` + 交付门禁 |
| `scripts/selfcheck.py` | 合成论文+模板端到端自检（45 条断言，含 8 条负例） |
| `reference/*.md` | 演示计划 schema、页面/讲稿规则、证据规则、质量清单、失败与处置 |
| `templates/deck_plan.template.json` | 演示计划模板 |
| `examples/` | 合成输入与示例输出（明确标注示例，非正式答案） |

**关键设计（逐条对应评分点）**：

- **实际效果·完成度**：主线六要素 + 必需页型（title/problem/method/results/conclusion，
  建议 limitations）；可编辑 PPTX + PDF/PNG 预览 + 证据映射 + 讲稿 + 变更记录。
- **实际效果·正确性**：每页 `evidence` 可解析、`quote` 逐字；页面数字必须在引用证据/来源里
  出现（E4/D7）；图号/表号用 `paper_index` 锚点；讲稿区分 association vs causal；
  示意图与实验数据在 caption 区分。
- **实际效果·完整性**：六类要素（论文主线、页结构、图表引用、讲解逻辑、模板约束、导出
  渲染）逐项落点：`narrative`、`slides`、`evidence`/`visuals`、`notes`、模板版式/占位符、
  渲染与 D8 校验。
- **实际效果·可核验性**：`evidence_map.json` 逐页 claim→evidence→quote 解析；`changes.md`
  记录版式映射、字号决策、回退与检查；`deck_notes.md` 可独立使用。
- **使用增益**：7 步可复制流程；先写计划再建页，避免"边生成边排版"的返工；fit 引擎在
  建页前就决定字号（不靠事后压缩）；校验把"图号错位/数字无出处/备注复述/版式不在模板/
  图片拉伸/主题被改"在交付前拦住；模板继承 + 可编辑源文件让修改从"重做"变成"改页"。
- **创新增益**：`paper_index`（图题/表题/章节自动锚定）+ 页级 claim/evidence/notes 分离
  模型 + 字号阶梯 fit 与溢出预判 + 版式名映射 + 主题哈希保真校验 + 图片等比校验；
  讲稿与页面文字分离并由词重叠检测"复述"。
- **可靠体验**：Step 0 先探测环境再选构建/渲染路线；异常表覆盖 python-pptx 缺失、无
  LibreOffice、PDF 抽不出字、图表是图片、模板缺版式、字体缺失、文字放不下、页数超限、
  契约字段不匹配、超时；`status` 由脚本按实情填写。
- **生态贡献**：schema/模板/规则/清单/示例/自检齐全；脚本无案例硬编码；公开 GitHub 目录。
- **GitHub 公开链接（5 分）**：`GITHUB_URL.txt` 指向公开仓库目录。

**流程**：`probe_env` → `read_case` → `extract_sources` → `inspect_template` →（读
`sources.txt`+`template_summary.txt`）写 `deck_plan.json` → `validate_plan` → `build_deck`
→ `render_preview`（office-renderer/LibreOffice；兜底示意预览）→ `validate_deck` →
`finalize`。无案例硬编码、无预置答案；所有内容来自输入论文与模板。

**最小调用示例**（合成，非正式案例）：`examples/synthetic_case/`（`SELF-PPT-01`），输出
`examples/example_output/`；复现：`python3 scripts/selfcheck.py --work work`。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 scripts/selfcheck.py --work work` → **`RESULT: PASS (45/45 checks)`**：
   - 输入：合成论文（Abstract/Figure 1/Figure 2/Table 1/Methods/Results/Limitations/
     Conclusion 共 13 个可引用块）+ 默认 python-pptx 模板（11 个版式、母版、主题）+ 合成
     图表 PNG（900×520）；`case.json`：8 分钟、≤8 页、7 个 `output_contract` 字段。
   - 抽取：`paper_index` 识别 Figure 1/2、Table 1、5 个章节；`read_case` 解析出
     audience/duration_min=8/max_slides=8/template 并给出契约字段→产物映射。
   - 模板：11 个版式、占位符几何、主题字体 `Calibri/Calibri`、10×7.5in。
   - 计划：7 页（title/problem/method/results×2/limitations/conclusion）、13 条 bullet、
     每页 evidence + 讲稿；`validate_plan` PASS。
   - 建页：python-pptx builder；7 页全部用模板版式（Title Slide ×1、Title and Content ×6）；
     标题页 subtitle 填入占位符；内容页无文本框回退；图片等比（scale_x = scale_y =
     4787.075，aspect_preserved=true）；7 页讲稿写入；主题字体与模板一致；模板示例页移除 0。
   - 渲染：本机无 LibreOffice → Pillow 示意预览：PDF 7 页 + 7 张 PNG（`render_mode=
     schematic_preview`，如实记录；在目标环境可改用 office-renderer 的 PDF）。
   - 成稿校验 `validate_deck` PASS（1 条警告：示意预览）；`finalize` STATUS ok：
     `evidence_map.json` 7 页全部 evidence `resolved=true`、coverage 五项 true、
     `deck_notes.md` 7 节、`changes.md` 含 slide map 与检查、`result.json` 含 `case_id` 与
     全部 7 个契约字段。
   - 负例全部被拒绝：非逐字引文（E3）、页面无 evidence（E3）、讲稿复述页面（E5，100% 词
     重叠）、页数超限 10>8（E1）、版式不在模板（E2）、数字无出处 9.9（E4）、最小字号下
     仍溢出（E6：516.5pt > 316.8pt）、成稿删掉备注（D4）。
2. **确定性**：同一模板 + 同一计划 + 同一字体环境 → 同一版式决策（字号、位置由 fit 函数
   确定）；主题/母版字节级保留（D1 哈希校验）；无随机成分。
3. **诚实降级**：python-pptx 缺失 → 最小 OOXML 兜底并在 `build_report.builder`/`limitations`
   标注；无 LibreOffice → 示意预览并标 `schematic_preview`；PDF 抽不出字 → 用 PDF 文本工具
   + `--extra-text`，仍不行标 `unreadable`。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未做本地"基础 Agent vs Skill Agent"对照——该对照由平台在固定案例 × 3 次重复上产生；
- 本机无 LibreOffice，PDF/PNG 为 Pillow 示意预览；真实 Office 渲染效果（字体回退、母版
  页脚/页码呈现）需在目标运行时用 office-renderer/LibreOffice 验证（脚本已支持 `--pdf`）；
- 隐藏案例的模板版式名/占位符结构未知：`inspect_template.py` 会列出可用版式，计划需按实际
  版式名填写；若模板把正文放在非标准占位符，`_body_ph` 可能走文本框回退并记录；
- 图表只做等比插入与图注，不重绘论文图；公式为图片时只作为 visual 引用；
- 讲稿由 Agent 撰写，脚本只校验长度/不复述/事实出处，不评价表达质量；
- 模板缺失时（隐藏案例若未给模板）会退化为默认版式或最小兜底，并在 `limitations` 写明。

### v2 重点升级（针对真实科研 PDF 与学术 PPT 视觉短板）

- **PDF 页码锚点与内嵌图表自动提取**：`extract_sources.py` 自动保留 [page:N] 并将 PDF 内嵌实验图提取到 extracted_figures/，避免纯 PDF 案例退化为纯文字幻灯片。
- **零重叠学术排版引擎（`pptxlib.py`）**：支持双占位符与自动左右双栏、多图网格独立图注、原生可编辑 PPTX 表格（继承模板主题色）、要点粗体导语、页底 callout 结论条、人类可读 citation 出处行、自动清除空占位符残影、15% 跨字体换行安全余量。
- **E9 / D9 视觉与防泄露硬门禁**：`validate_plan.py` 与 `validate_deck.py` 新增内部锚点/占位标签泄露拦截（[b000x]/self-check/TODO/□）、成稿全形状 EMU 包围盒几何碰撞检测（零重叠）、标题与首条要点重复预警、单位规范检查（µm）。
