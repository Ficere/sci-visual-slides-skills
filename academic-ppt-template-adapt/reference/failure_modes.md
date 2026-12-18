# 常见失败与处置

| 失败 | 现象 | 处置 |
|---|---|---|
| 只换配色/贴截图 | 母版/版式没继承、不可编辑 | 用目标模板重建（migrate_deck.py），保留 theme/master/layout；校验 M1 |
| 内容被删/截断 | 源段落丢失 | 拆续页而不是删；校验 M2 会拦；正文放不下先缩字号到 min_pt |
| 字号压到不可读 | 正文 < min_pt | fit 下限 = min_pt；仍放不下拆页；校验 M4 |
| 标题/正文溢出 | 文本框出界或压到页脚 | 用 fit 字号；校验 M4 在成稿上重算溢出 |
| 图片拉伸/出界 | 宽高比变了 | 等比 contain 缩放；校验 M5；不要手改宽高 |
| 模板版式名不存在 | M1 报错 | 从 `template_summary.txt` 选版式；决策表见 migration_rules.md |
| 主题被覆盖 | theme hash 变化 | 不手改字体/主题色；只填占位符与文本 |
| 页码/页脚缺失 | 部分页没有 | 模板无占位符时加文本框；校验 M6 |
| 备注丢失 | 续页或成稿无备注 | 首页保留源备注；续页写承接说明；校验 M8 |
| 模板示例页残留 | 多出空白页 | migrate_deck 移除模板示例页并记录数量 |
| 图表/SmartArt 图形丢失 | 只迁了文字 | 在 `limitations` 列出 unsupported shapes；不要假装重建 |
| python-pptx 不可用 | builder=minimal-standalone | 尝试 `pip install python-pptx`；不行如实写 limitations（无模板继承/无备注） |
| 无 LibreOffice | 只有示意预览 | 用运行时 office-renderer 生成 PDF，再 `render_preview.py --pdf` |
| 页数超上限 | 拆页后超过 max_slides | 保留内容并记 limitation；不要截断 |
| 契约字段对不上 | finalize 报 no mapping | 写 `work/contract_map.json` |
| 把示例当正式答案 | 出现 SELF-MIG 内容 | 禁止：每个案例从 `/input` 运行；示例仅用于自检 |
