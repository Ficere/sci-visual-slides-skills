# 质量清单（交付前逐条核对）

## 主线与页面
- [ ] `narrative` 六要素齐：problem / gap / method / results / limitations / takeaway。
- [ ] 页序：标题 → 问题 → 方法 → 结果（1–3 页）→ 局限 → 结论；必需页齐全。
- [ ] 每页一个 one-sentence claim 标题；不是章节名；一页只支撑一个主张。
- [ ] 每页 3–5 条可讲短语（≤6）；没有整段粘贴；页数 ≤ 上限；时长密度合理。
- [ ] 听众适配：背景假设、术语解释、重点顺序与 `audience` 一致。

## 证据与正确性
- [ ] 每页 ≥1 条 `evidence`；每条 bullet 有 `source`；`quote` 逐字。
- [ ] 图/表编号与论文一致；`visuals` 有 `caption` 与 `source_ref`；图注写明 Figure N。
- [ ] 页面数字都能在证据文本里找到；单位/上下标/大小写正确；association/causal 区分。
- [ ] 局限/条件/未测项出现在 limitations 页或 notes；没有编造结论。

## 模板与版面
- [ ] 使用模板版式（`layout` 在 `template_summary.txt` 中）；母版/主题未被覆盖。
- [ ] 标题/正文占位符填充；没有多余的空占位符文字；模板示例页已移除并记录。
- [ ] 字号在阶梯内（title ≥16、body ≥12）；无溢出（E6/D3）；图片等比（D5）。
- [ ] 页码/页脚存在（继承或文本框）；`build_report.json` 记录回退。

## 讲稿与交付
- [ ] 每页 `notes` ≥25 字，写过渡/强调/预判问题，不复述页面文字（E5/D4）。
- [ ] 成稿 `validate_deck.py` PASS；`evidence_map.json` 每页 evidence `resolved=true`。
- [ ] PDF 页数 = 页数；每页 PNG 预览存在；渲染模式记录（office_pdf / schematic_preview）。
- [ ] `result.json` 含 `case_id` + 每个 `output_contract` 字段；`status`/`limitations` 诚实。
- [ ] 没有预置答案/隐藏案例内容；没有上传或提交动作。
