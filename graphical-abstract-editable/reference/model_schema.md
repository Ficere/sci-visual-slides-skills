# 内容模型 schema — `work/graphical_abstract.json`

单一事实源。渲染器只读这个文件 + `chart_values.json`；校验器只查这个文件 + `sources.json`。
模板见 `templates/graphical_abstract.template.json`。所有 `source` 均为**证据引用**：

| 引用形式 | 含义 |
|---|---|
| `paper.pdf#b0007` | 该文件第 7 个文本块（`sources.txt` 里 `[b0007]`） |
| `data/values.csv#table` | CSV/TSV/JSON 表格全文（含 `[row:N]`） |
| `data/values.csv#row:3` | 第 3 行（0-based，不含表头） |
| `case.json#/research_question` | JSON 文件里的值（RFC6901 指针） |
| `figure.png#image` | 图片材料（需自行看图核对后写 quote） |

## 顶层字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `case_id` | 是 | 与 `case.json` 的 `case_id` 一致 |
| `version` | 否 | 模型版本（默认 1），写进 `edit_log.md`/`result.json` |
| `title` / `subtitle` | 是 / 否 | 图稿标题/副标题；标题过长自动缩字号 |
| `canvas` | 建议 | `{width, height, orientation}`；必须符合 `case.json` 的显式约束（校验 E7） |
| `narrative` | 是* | `question` / `methods[]` / `results[]` / `conclusion`；*或提供覆盖这些角色的 `panels` |
| `panels[]` | 否 | 面板定义；缺省按角色自动生成五面板 |
| `entities[]` | 否 | 机制/方法中的科学实体（有 `relations` 时必填） |
| `relations[]` | 否 | 实体间关系（方向 + 语义 + 线型） |
| `charts[]` | 否 | 真实数据图表 |
| `color_map` | 否 | `{"legend":[{"label","color","pattern"}]}`；分类数据建议加 |
| `chart_series` | 否 | `[{"label","color","pattern"}]`（多 series 时） |
| `scale_bar` | 否 | `{"label":"10 µm","source":"..."}`（材料给出尺度时） |
| `caption` | 建议 | `{"text","source"}`；自动图注会写数据文件与聚合方式 |
| `uncertainty[]` | 否 | `{"text","source","quote"}`；材料里的局限/条件 |
| `sources[]` | 建议 | 用到的证据引用清单 |
| `limitations[]` | 否 | 运行层面的限制（如导出降级） |

## `narrative`

```json
{
  "question":   {"text": "研究问题一句话", "source": "paper.pdf#b0002", "quote": "原文逐字片段"},
  "methods":    [{"label": "步骤名", "detail": "参数/条件", "source": "paper.pdf#b0003", "quote": "..."}],
  "results":    [{"label": "指标名", "value": "62", "unit": "%", "source": "paper.pdf#b0004", "quote": "..."}],
  "conclusion": {"text": "结论一句话（保留条件）", "source": "paper.pdf#b0005", "quote": "..."}
}
```

- `results[].value` 必须**逐字出现在**它的 `source` 块里（校验 E4）；单位写在 `unit`，不要
  把单位塞进 `value`。示意性/定性结果不要写数字。
- `quote` 会与来源块做空白归一化后的逐字比对（E3）；不确定就省略 `quote`，只写 `source`。

## `panels[]`

```json
{"id": "p1", "role": "question|method|diagram|results|conclusion|generic",
 "title": "面板标题", "weight": 0.24, "source": "paper.pdf#b0002"}
```

- `weight` 是相对宽/高比例（横版按宽、竖版按高分配）。
- 面板角色决定内容来源：`question` 用 `narrative.question`；`method` 用 `narrative.methods`；
  `diagram` 用 `entities`/`relations`；`results` 用 `narrative.results` + `charts`；
  `conclusion` 用 `narrative.conclusion` + `uncertainty`。
- 也可在面板内直接给 `text`/`bullets`/`steps`/`callouts`/`charts`/`entities`/`relations`
  （实体/关系 id 列表）覆盖默认。

## `entities[]` / `relations[]`

```json
{"id": "k1", "label": "Kinase K1", "kind": "protein", "panel": "p3",
 "source": "paper.pdf#b0002", "quote": "kinase K1"}
```

```json
{"id": "r1", "from": "c1", "to": "k1", "label": "inhibits", "effect": "inhibit",
 "style": "inhibit", "panel": "p3", "source": "paper.pdf#b0002", "quote": "..."}
```

- **`source` 永远是证据引用**；关系端点用 `from`/`to`（实体 id），不要写 `source`/`target`。
- `effect`：`activate` / `inhibit` / `bind` / `translocate` / `produce` / `associate` …
  `style`：`arrow`（→）/ `inhibit`（⊣）/ `dashed`（间接）/ `both`（双向）。未写 `style` 时
  `inhibit` 语义自动画 T 形头。
- 关系方向必须与来源句子的因果/作用方向一致；不要画材料里没有的边。

## `charts[]`

```json
{"id": "c_ca", "panel": "p4", "type": "bar|dot|line", "title": "Ca2+ influx vs dose (mean ± SD, n=3)",
 "data_file": "data/calcium.csv", "x": "dose_uM", "y": "calcium_ratio",
 "series": null, "aggregate": "mean", "error": "sd", "sort": "x",
 "unit": "fold vs vehicle", "source": "data/calcium.csv#table"}
```

- `data_file` 相对 `/input`；支持 CSV/TSV（首行表头）与 JSON（list of dict 或 dict of lists）。
- 分组键 = `x`（+ `series`）；每组按 `aggregate` 聚合；`error` 为 `sd`/`sem`/`none`。
- `sort`: `x`（数值标签按数值排序）、`value`（降序）、`none`（首次出现顺序）。
- **不要手写 `values`**；如写了，`chart_data.py` 会与重算值比对，不一致即校验失败（E5）。
- 数据缺失/列名不符时脚本报错——回去改映射，不要改数据文件或手填数字。

## 颜色与图例

- 颜色必须 `#RRGGBB`（校验 E8）。分类色板建议 Okabe–Ito：
  `#0072B2 #E69F00 #009E73 #CC79A7 #56B4E9 #D55E00 #F0E442 #666666`。
- 每个分类同时给 `pattern`（`solid`/`hatch`/`dots`/`cross`），灰度与色觉差异下仍可区分。
- `color_map.legend` 或 `chart_series` 会渲染在底部图例；多 series 图表必须给图例（警告）。
