# SUBMISSION — 可编辑科研图形摘要：从来源材料到可核验的单页图稿

## 好任务

**真实问题**：图形摘要要在单页内说清「研究问题—方法/机制—核心结果—结论」，但现有 AI 的
失败点通常不是"画不出来"，而是画出来的东西进不了科研流程：实体张冠李戴、通路方向与因果
相反、图例颜色与数据编码不对应；同一份材料两次运行得到两套版式；只留最终 PNG，说不清某个
箭头/数值标签从何而来；图上出现的数字在来源里找不到；文字溢出、字体被替换后只能整张重画。

**为什么值得做**：图形摘要会被同行、评审和读者"一眼读完"，它必须同时满足三件事——
图中的每个实体、关系与数值能追到来源材料；同样输入能稳定复现结构一致的图稿；交付的是可
继续编辑的源文件（分层、文字可编辑）而不是一张位图。把「证据锚点 → 结构化内容模型 → 真实
数据重算图表 → 确定性分层渲染 → 来源映射/校验门禁」固化成可重复流程，才能让图稿进入真实
科研与出版流程，也才能被公平比较（平台用固定 3 案例、基础 Agent vs Skill Agent 对照评分）。

**边界**：不做论文正文写作、统计检验、实验方案设计、位图像素级修图；只对图形中的科学内容
表达、版式、可编辑性与导出质量负责。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、不变量、运行契约、
Step 0–7 可复制命令、版式规则、异常表、限制）。

**文件清单**（文本文件，无二进制/符号链接；≤50 文件、≤2MB）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、不变量、命令、异常处理、限制 |
| `scripts/probe_env.py` | 探测 Python 模块/Pillow/转换器/字体/PDF 文本路线 |
| `scripts/read_case.py` | 读 `case.json`/`task.md`：`case_id`、`output_contract` 字段→产物映射建议、约束、材料清单 |
| `scripts/extract_sources.py` | 全部材料（PDF/DOCX/PPTX/XLSX/MD/TXT/CSV/TSV/JSON/图片）→ `[bNNNN]` 块锚点 + 表格/JSON 引用 + `sources.txt`；`resolve_ref()` 供校验 |
| `scripts/chart_data.py` | 从真实数据文件重算每组数值/误差（mean/sum/median/min/max/count/first；SD/SEM），与手写 `values` 比对 |
| `scripts/validate_model.py` | 硬门禁 E1–E8：四要素/面板、来源可解析、`quote` 逐字、结果数值有出处、图表值=重算值、画布符合约束、颜色格式 |
| `scripts/render_ga.py` | 五角色面板布局、自动换行/缩字号、机制关系行（→/⊣/虚线/双向）、条形/点/折线图（含误差线）、图例/图注/来源标签；输出 SVG+PNG+PDF |
| `scripts/gfxlib.py` | 双后端绘图库：SVG 纯标准库（`<text>` 活文字、命名图层、`data-ref`）；PNG 用 Pillow；PDF 优先矢量转换器、否则栅格回退并记录路线 |
| `scripts/finalize.py` | `source_map.json`（元素→来源→引用/数值 + 图表 provenance）、`edit_log.md`、`result.json`（`case_id`+契约字段+检查+限制）、交付门禁 |
| `scripts/selfcheck.py` | 合成案例端到端自检（38 条断言，含 7 条负例） |
| `reference/*.md` | 内容模型 schema、视觉/版式规则、质量清单、失败与处置 |
| `templates/graphical_abstract.template.json` | 内容模型模板 |
| `examples/` | 合成输入 + 示例输出（明确标注示例，非正式答案） |

**关键设计（逐条对应评分点）**：

- **实际效果·完成度**：四要素齐全（question/method/diagram/results/conclusion 面板）+ 图例/
  单位/来源标签/图注/不确定性；交付可编辑 SVG + PNG + PDF + 来源映射 + 版本记录。
- **实际效果·正确性**：所有科学元素带 `source`；`quote` 逐字校验；结果数值必须在来源块中
  出现（E4）；图表数值只来自 `chart_data.py` 对真实数据文件的重算（E5），手写值不一致直接
  失败；关系方向/线型由 `from`/`to` + `effect`/`style` 显式声明。
- **实际效果·完整性**：五面板覆盖问题→方法→机制→结果→结论；图表支持误差线、图例、
  聚合方式与 n；`source_map.json` 列出每个元素与每个图表的数据映射。
- **实际效果·可核验性**：SVG 每个元素带 `data-ref`；`source_map.json` 给出 `source`/`quote`/
  解析预览/数值；`edit_log.md` 记录来源、决策、检查与版本。
- **使用增益**：把"读材料→定结构→画图→导出→记录"固化为 7 步可复制命令；确定性渲染
  （同模型同数据→同 SVG）避免版式漂移；校验门禁把"图上数字无出处/箭头方向错/引文编造"在
  交付前拦住；来源标签与来源映射让复核从"翻原文"变成"看映射"。
- **创新增益**：证据锚点块（`file#bNNNN`）+ 内容模型 + 数据重算 + 分层可编辑 SVG + 元素级
  `data-ref` 的一体化链路；双编码（颜色+图案）色觉友好图例；机制关系行把"方向/抑制/间接"
  变成可核对的声明而不是画师的自由发挥。
- **可靠体验**：frontmatter 触发词；Step 0 先探测环境再选路线；异常表覆盖 PDF 抽取失败、
  缺数值、实体歧义、文字溢出、字体缺失、无转换器、契约字段不匹配、超时；`status`
  `ok/partial/failed` 由脚本按实情填写。
- **生态贡献**：schema/模板/规则/清单/示例/自检齐全；脚本无案例硬编码，换材料/数据即可
  复用；公开 GitHub 仓库目录。
- **GitHub 公开链接（5 分）**：`GITHUB_URL.txt` 指向公开仓库目录。

**流程**：`probe_env` → `read_case` → `extract_sources` →（读 `sources.txt`）写
`graphical_abstract.json` → `chart_data`（真实数据重算）→ `validate_model`（硬门禁）→
`render_ga`（分层 SVG+PNG+PDF）→ 目视自检 → `finalize`（来源映射+版本记录+结果+交付门禁）。
无案例硬编码、无预置答案；所有数字来自输入材料或输入数据文件。

**最小调用示例**（合成，非正式案例）：见 `examples/synthetic_case/`（`SELF-GA-01`），
输出见 `examples/example_output/`；复现：
`python3 scripts/selfcheck.py --work work`。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 scripts/selfcheck.py --work work` → **`RESULT: PASS (38/38 checks)`**：
   - 输入：合成 `case.json`（6 个 `output_contract` 字段）+ `sources.md`（6 段）+ 12 行
     `data/calcium.csv`（4 个剂量 × 3 重复）。
   - 抽取：6 个文本块 + 表格（`#table`/`#row:N`）+ `case.json#/...` 引用；`read_case` 自动
     给出契约字段→产物映射。
   - 重算：`chart_data.py` 从 CSV 重算 4 组均值 **1.0 / 1.3 / 1.8 / 2.4**（SD 0.035 / 0.044 /
     0.050 / 0.080，`n_rows_used=12`）；`sort: "x"` 对数值标签按数值排序（0,1,3,10）。
   - 门禁：模型 PASS；负例分别被拒绝——伪造结果值 77（E4）、非逐字引文（E3）、实体缺来源
     （E2）、引用不可解析（E2）、手写图表值与重算不符（E5）、数据文件缺失（chart_data 退出 2）。
   - 渲染：SVG 28 KB、**71 个活 `<text>`**、8 个命名图层、71 个 `data-ref`；图上出现
     `2.4`、`62`、`Kinase K1`、抑制边 `relation-r1-edge`；PNG 3200×2000（2×）；PDF 有效；
     `layout_report.overflow` 为空；计数 panels=5 / entities=4 / relations=4 / charts=1 /
     callouts=3。
   - 交付：`finalize.py` → `STATUS: ok`；`result.json` 含 `case_id=SELF-GA-01` 与全部 6 个
     契约字段；`source_map.json` 19 个元素全部 `resolved=true`，图表 provenance 含 12 行数据
     与重算值；`edit_log.md` 记录来源/决策/检查/版本。
2. **确定性**：同一模型 + 同一数据文件重复运行，SVG 字节一致（纯函数式布局 + 固定色板）；
   PNG 由同一场景渲染；`chart_values.json` 由数据重算，不含随机成分。
3. **诚实降级**：PDF 优先矢量转换器，缺失时用 PNG 栅格回退并在 `render_report.json` 标
   `pdf_route`；无 Pillow/转换器时只交 SVG 并在 `result.json` 标 `partial` + 限制。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未做本地"基础 Agent vs Skill Agent"对照——该对照由平台在固定案例 × 3 次重复上产生；
- 隐藏案例的材料类型/字段未知：若 PDF 为扫描件，需要运行时 PDF 文本/OCR 工具配合
  （`extract_sources.py --extra-text`）；若 `output_contract` 字段名与产物名差异大，需写
  `contract_map.json`；
- 机制面板采用"关系行"清单式表达（清晰可核对），不是自由拓扑布局；节点/关系很多时可能
  需要拆面板或精简；
- 图表只支持条形/点图/折线与常见聚合，不重算统计检验（p 值等以来源文字为准）；
- 本地自检使用合成案例；未验证所有转换器组合（cairosvg/rsvg/inkscape）在目标运行时的可用性，
  脚本按 `probe_env.py` 结果选择路线并记录降级。
