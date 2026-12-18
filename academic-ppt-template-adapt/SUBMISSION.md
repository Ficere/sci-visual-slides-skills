# SUBMISSION — 学术 PPT 模板与格式适配：内容不丢、版式继承、整册一致

## 好任务

**真实问题**：把一套学术演示稿迁到新模板，并不是"换配色"就结束。母版、版式、占位符、
字号层级、主题字体/色、画布比例（如 4:3→16:9）和页内空间变化会同时影响阅读：论文原文被
整段粘进默认模板、母版与版式没有真正继承；文本框溢出后靠把字号压到不可读来硬塞；图表图片
被拉伸变形、图号与正文引用错位；只把封面和前三页修好，其余页面仍是旧模板；导出 PDF 后
字体被替换、图片丢失。结果"看起来像一份 PPT"，却难以进入真实科研流程。

**为什么值得做**：模板适配必须同时满足三点：目标模板被真实套用（母版、版式、占位符继承
关系可查）；页内内容与源稿对得上、一个字都不丢、图不变形；整册版式与导出结果能被他人按
记录复跑并逐页核对。把「源稿/模板 profile → 确定性迁移计划（版式选择、字号 fit、长页拆分、
图片等比）→ 在目标模板里重建 → 迁移校验（内容保留/模板保真/字号溢出/图片/一致性/渲染）→
迁移报告+逐页映射」固化成可重复流程，才能把"手工排版 + 返工"变成"可验证的迁移"，也才能
被公平比较（平台固定 3 案例、基础 Agent vs Skill Agent）。

**边界**：不做论文内容重写/精读结论、科研绘图美化、新模板设计；只对"已有演示稿如何变成
符合目标模板、内容完整、可编辑、可复跑核对的学术 PPT"负责。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、不变量、运行契约、
Step 0–8 可复制命令、版式适配决策表、异常表、限制）。

**文件清单**（文本文件，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、不变量、命令、决策表、异常处理、限制 |
| `scripts/probe_env.py` | 探测 python-pptx/Pillow/LibreOffice/pdftoppm/PDF 文本/字体 |
| `scripts/read_case.py` | `case_id`、`output_contract` 字段→产物映射建议、`deck_constraints`（template/source/min_pt/max_slides/page/footer/crop）、材料清单 |
| `scripts/extract_sources.py` | 文本材料 → `[bNNNN]` 锚点 + `paper_index`（可选）；源稿文字也可作锚点 |
| `scripts/inspect_pptx.py` | 源稿 + 目标模板 profile：画布、母版、版式与占位符几何（含从母版继承）、主题字体/色、字号阶梯、逐页形状/文本/图片/备注 |
| `scripts/plan_migration.py` | 内容抽取（标题/副标题/正文/表格文字/图片/备注）、版式选择、字号 fit、长页拆续页、图片等比映射、`source_coverage` → `migration_plan.json` + `slide_mapping.json` |
| `scripts/migrate_deck.py` | 在目标模板里重建 PPTX（python-pptx；模板示例页移除、占位符填充、等比插图、备注、页码/页脚、主题继承） |
| `scripts/pptxlib.py` | 纯标准库 PPTX 检查（zip+XML）+ 占位符继承几何 + 文字度量/fit + 等比缩放 + python-pptx 建页 + 最小 OOXML 兜底 |
| `scripts/render_preview.py` | PDF/PNG：office-renderer 提供的 PDF → LibreOffice → Pillow 示意预览（如实标注） |
| `scripts/validate_migration.py` | 迁移校验 M1–M8：模板保真/内容保留/占位符/字号溢出/图片宽高比与出界/页码页脚与标题位置/渲染/备注 |
| `scripts/finalize.py` | `migration_report.md`、`slide_mapping.json`、`changes.md`、`result.json` + 交付门禁 |
| `scripts/selfcheck.py` | 合成源稿+模板端到端自检（41 条断言，含 8 条负例） |
| `reference/*.md` | 迁移规则、质量清单、失败与处置 |
| `templates/migration_plan.template.json` | 迁移计划模板 |
| `examples/` | 合成输入与示例输出（明确标注示例，非正式答案） |

**关键设计（逐条对应评分点）**：

- **实际效果·完成度**：源稿每页 → 目标页全覆盖（含续页）；标题/副标题/正文/表格文字/
  图片/备注全部保留；可编辑 PPTX + PDF/PNG + 迁移报告 + 逐页映射 + 变更记录。
- **实际效果·正确性**：模板母版/版式/主题字节保留（M1）；计划版式=成稿版式；源标题与每个
  段落同时出现在计划与成稿（M2）；标题 ≥14pt、正文 ≥`min_pt`、标题>正文且按实际字号不
  溢出（M4）；图片宽高比误差 ≤3% 且不出界（M5）；页码/页脚每页都有、同版式标题 top 一致（M6）。
- **实际效果·完整性**：六类要素（论文主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染）
  在迁移语境下逐项落点：内容抽取与映射、版式选择、图片适配、备注保留、模板继承、渲染校验。
- **实际效果·可核验性**：`migration_report.md` 的源→目标映射表 + 版式/字号/图片决策 +
  构建决策 + 检查；`slide_mapping.json` 逐页映射与 preserved/adapted/not_preserved 清单；
  `build_report.json` 记录每页字号、占位符填充、回退与图片比例。
- **使用增益**：把"换模板"从手工逐页调整变成确定性流程：先出迁移计划（版式/字号/拆分/
  图片）再重建，避免边改边溢出；fit 引擎与拆页规则让长页不再靠压字号；校验把"内容丢/
  图拉伸/页码缺/主题被覆盖/版式不在模板"在交付前拦住；报告与映射让复核从"翻页对"变成
  "看表核"。
- **创新增益**：占位符几何从母版继承解析（否则 fit 决策会错——这是本项目自检抓到的真实
  坑）；源→目标映射与内容保留的机器校验（源段落 ⊆ 目标页，且计划与成稿双查）；长页贪心
  拆续页 + 续页备注；theme 字节哈希保真校验；同版式标题位置一致性校验；图片宽高比校验。
- **可靠体验**：Step 0 探测环境；异常表覆盖 python-pptx 缺失、无 LibreOffice、扫描稿、
  图表/SmartArt、模板缺版式、长页放不下、页数超限、图片拉伸、页码缺失、契约字段不匹配、
  超时；`status` 由脚本按实情填写。
- **生态贡献**：规则/清单/模板/示例/自检齐全；脚本无案例硬编码；公开 GitHub 目录。
- **GitHub 公开链接（5 分）**：`GITHUB_URL.txt` 指向公开仓库目录。

**流程**：`probe_env` → `read_case` → `extract_sources` → `inspect_pptx` →
`plan_migration` → `migrate_deck` → `render_preview` → `validate_migration` → `finalize`。
无案例硬编码、无预置答案；所有内容来自源稿与目标模板。

**最小调用示例**（合成，非正式案例）：`examples/synthetic_case/`（`SELF-MIG-01`），输出
`examples/example_output/`；复现：`python3 scripts/selfcheck.py --work work`。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 scripts/selfcheck.py --work work` → **`RESULT: PASS (41/41 checks)`**：
   - 输入：合成源稿 6 页（旧 Calibri 主题、4:3、每页有备注、1 张 900×520 图、第 6 页 8 条
     长 bullet）+ 目标模板（16:9、主题字体 Georgia/Arial、11 个版式、母版/占位符）；
     `case.json`：min_pt=14、max_slides=12、页码、页脚、7 个 `output_contract` 字段。
   - 检查：模板 16:9 + Georgia/Arial；源稿 6 页 + Calibri + 备注 + 1 图；版式列表 11 个。
   - 迁移计划：6 源页全部覆盖；第 6 页在 14pt 下放不下 → 拆成 2 页（共 **7 页**），续页标题
     `(cont.)`、备注写承接；版式 `Title Slide`/`Title and Content`/`Two Content` 均来自模板；
     字号全部 ≥14pt（t6 body 16pt，其余 20pt）；图片只映射一次 `src_s4_1.png`（900×520）。
   - 重建：python-pptx；7 页 = 计划；7 页都有备注与页码文本框；图片等比（scale_x=scale_y=
     4487.33，aspect_preserved=true）；成稿主题字体 = Georgia/Arial（与模板一致）；版式全部
     来自模板；画布 13.33×7.5in = 目标模板。
   - 渲染：本机无 LibreOffice → Pillow 示意预览：PDF 7 页 + 7 张 PNG（`render_mode=
     schematic_preview`，如实记录；目标环境可用 office-renderer 的 PDF）。
   - 校验 `validate_migration` PASS（1 条警告：示意预览）：M1 模板保真、M2 内容保留
     （6 源页标题+段落+备注+图片）、M3 占位符、M4 字号/溢出、M5 图片宽高比、M6 页码/页脚/
     标题位置、M7 渲染、M8 备注。
   - 交付：`finalize` STATUS ok；`result.json` 含 `case_id=SELF-MIG-01` 与全部 7 个契约
     字段；`slide_mapping.json` 覆盖 6 源页；`migration_report.md` 含映射表与检查；
     `changes.md` 有映射与版本。
   - 负例全部被拒绝：未映射源页（M2）、计划丢段落（M2）、版式不在模板（M1）、图片拉伸
     2.769 vs 1.731（M5）、标题字号 10pt（M4）、删掉页码文本框（M6）、清空备注（M8）。
2. **确定性**：同一源稿 + 同一模板 + 同一约束 → 同一版式/字号/拆分决策（fit 为确定性函数）；
   主题/母版字节保留（M1 哈希校验）；无随机成分。
3. **诚实降级**：python-pptx 缺失 → 最小 OOXML 兜底并在 `builder`/`limitations` 标注；
   无 LibreOffice → 示意预览并标 `schematic_preview`；图表/SmartArt 只迁文字并在
   `limitations` 列出；页数超上限保留内容并记 limitation。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未做本地"基础 Agent vs Skill Agent"对照——该对照由平台在固定案例 × 3 次重复上产生；
- 本机无 LibreOffice，PDF/PNG 为 Pillow 示意预览；真实 Office 渲染（母版页脚/页码呈现、
  字体回退）需在目标运行时用 office-renderer/LibreOffice 验证（脚本已支持 `--pdf`）；
- 隐藏案例的源稿/模板结构未知：非标准占位符（全文本框/图片页）会被抽取为文本/图片并记录；
  图表/SmartArt/嵌入对象的图形不重建，只迁移文字；
- 版式选择是确定性启发式（内容类型→版式），特殊版式需求（如自定义版式名）需 Agent 在计划里
  指定；`plan_migration.py` 的 `--min-pt`/`--max-slides` 可覆盖；
- 图片只做等比缩放/可选裁切，不重绘；讲稿原样保留，不润色。
