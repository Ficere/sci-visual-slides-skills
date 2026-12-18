# 质量清单（交付前逐条核对）

## 内容与来源
- [ ] 四要素齐全：研究问题、方法/机制、核心结果、结论。
- [ ] 每个实体/关系/结果/步骤/结论都有 `source`，且 `quote` 逐字来自该块。
- [ ] 关系方向与语义（激活/抑制/间接/双向）与来源句子一致；没有材料里不存在的边。
- [ ] 结果数值都能在来源块里找到；单位/量纲/上下标/大小写正确。
- [ ] 示意图与实验数据图区分标注；示意图不承载"实测数值"。
- [ ] 不确定性与限制（单细胞系、n、条件、未测项）写进图面或图注。

## 数据图表
- [ ] `charts[]` 的 `data_file`/`x`/`y`/`aggregate`/`error` 映射正确，`chart_data.py` 无报错。
- [ ] 图上数值 = `chart_values.json` 重算值；误差线有定义；`n_rows_used` 与数据行数一致。
- [ ] 图例/颜色/图案与数据系列对应；灰度可辨。
- [ ] 图表标题/单位/数据来源文件名在图内可见。

## 版式与导出
- [ ] 画布尺寸/方向符合题面或 `constraints`；无面板溢出（`layout_report.overflow` 为空）。
- [ ] 标题/面板标题/正文层级清楚；无文字压盖、无出界、无截断。
- [ ] SVG 有 ≥5 个命名图层、活 `<text>`、`data-ref`；PNG/PDF 是真实可打开的文件。
- [ ] PNG 像素 = 画布 × scale；PDF 至少 1 页；`render_report.json` 记录路线与降级说明。

## 交付与诚实
- [ ] `result.json` 含 `case_id` 与每个 `output_contract` 字段（值为相对文件名）。
- [ ] `source_map.json` 元素数 = 模型元素数（含 panels/entities/relations/results/methods/uncertainty），
      `resolved` 全为 true，图表含 `n_rows_used`/`values`/`n_per_group`。
- [ ] `edit_log.md` 记录来源、内容决策、检查结果、警告、版本。
- [ ] `status` 与 `limitations` 如实；没有把 `partial` 写成 `ok`；没有宣称未验证的结论。
- [ ] 没有预置答案/隐藏案例内容；没有上传或提交动作。
