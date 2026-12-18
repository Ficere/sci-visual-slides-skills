# 常见失败与处置

| 失败 | 现象 | 处置 |
|---|---|---|
| 把摘要段落整段搬上图 | 面板文字溢出、重点丢失 | 先写 `narrative`（问题/方法/结果/结论各一句），图面只放要点；细节进图注/`edit_log.md` |
| 实体张冠李戴 / 箭头画反 | 关系与来源句不符 | 每个实体/关系写 `quote`，校验逐字比对；方向按句子主语→宾语 |
| 图例颜色与数据不对应 | 颜色无图例/图例无数据 | 用 `color_map.legend` + `chart_series`；分类加 `pattern` |
| 图上数字查无出处 | 校验 E4 失败 | 只保留来源块里逐字出现的数值；或把数据文件加进 `charts[]` 由脚本重算 |
| 手填图表数值 | `declared_values_match=false` → E5 | 删掉 `values`，让 `chart_data.py` 重算 |
| 来源引用写错 | E2 `does not resolve` | 看 `sources.txt` 的 `[bNNNN]`；JSON 用 `case.json#/path` |
| 引文不是原文 | E3 失败 | 从 `sources.txt` 复制原文片段；不要改写/翻译后当 quote |
| 面板放不下 | `overflow` 非空 | 精简措辞/拆步骤/调 `weight`；渲染器最小缩放到 0.58 |
| PDF 抽不出字 | `extract_sources.py` 报 PDF 无法抽取 | 用 PDF 文本工具抽到 `work/text/<name>.txt` 后 `--extra-text`；扫描件用 OCR 工具；仍不行标 `unreadable` |
| 没有 Pillow/转换器 | PNG/PDF 缺失 | 用运行时渲染/浏览器工具把 SVG 转 PNG/PDF；否则交 SVG + `partial` + 限制说明 |
| 中文字体缺失 | PNG 中文变方框 | 设置 `GA_CJK_FONT` 指向 CJK 字体；SVG 保留系统字体回退 |
| 契约字段对不上 | finalize 报 `no mapping` | 写 `work/contract_map.json`；字段值用相对文件名 |
| 把示例当正式答案 | 模型里出现 SELF-GA 内容 | 禁止：每个案例从 `/input` 重新抽取；示例仅用于自检 |
