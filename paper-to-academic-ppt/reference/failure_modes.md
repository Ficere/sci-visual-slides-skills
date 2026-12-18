# 常见失败与处置

| 失败 | 现象 | 处置 |
|---|---|---|
| 按段落顺序搬运 | 页面像摘要切片、主线丢失 | 先写 `narrative` 再切页；每页一个 claim；细节进 notes |
| 标题是章节名 | "Results" 当标题 | 改写成 claim（带关键发现/数字） |
| 一页塞太多 | 溢出（E6/D3）或 >6 bullets | 拆页/精简到 3–5 条；细节进 notes；调 `layout`（Two Content） |
| 图号/表号错位 | 讲到第 3 页引用不存在的图 | 用 `paper_index` 的 `Figure N` 锚点；`caption`/`source_ref` 与图题块一致 |
| 页面数字无出处 | E4/D7 报错 | 删数字或补证据块；不要把单位/数值改写后当原文 |
| 把示意图当实验数据 | 评审误读 | `caption` 标 schematic；数值只来自真实数据图 |
| 讲稿复述页面 | E5/D4 拒绝 | notes 写过渡、条件、预判问题与补充证据，不抄标题/bullet |
| 版式名不存在 | E2 报错 | 从 `template_summary.txt` 选版式（Title Slide / Title and Content / ...） |
| 模板主题被改 | D1 theme hash 不一致 | 不要改字体名/主题色；只填占位符与文本 |
| 图片被拉伸 | D5 aspect 误差 >3% | 用 `visuals` 让 build 等比缩放；不要手调宽高 |
| python-pptx 不可用 | builder=minimal-standalone | 尝试 `pip install python-pptx`；不行则如实写 `limitations`（无模板继承/无备注） |
| 无 LibreOffice | 只有示意预览 | 用运行时 office-renderer 生成 PDF，再 `render_preview.py --pdf` |
| PDF 抽不出字 | extract 报错 | PDF 文本工具抽到 `work/text/<name>.txt` + `--extra-text`；扫描件 OCR；仍不行标 unreadable |
| 页数超限 | E1 报错 | 合并/删减次要页，保住 title/problem/method/results/limitations/conclusion |
| 契约字段对不上 | finalize 报 no mapping | 写 `work/contract_map.json`（字段→产物文件名） |
| 把示例当正式答案 | 计划里出现 SELF-PPT 内容 | 禁止：每个案例从 `/input` 重新抽取；示例仅用于自检 |
