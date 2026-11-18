# 版式证据字段

模板的版式来源、21篇样本统计、2026规则覆盖和双遍编译对齐证据见 [数维杯版式对标与模板复现](shuwei-layout-reference.md)。`tools/check_template.py` 检查合成模板夹具，不替代本页要求的实际论文证据。

`format` 的 `layout_quality` 指向同一运行中的基础版式 v3 清单。填写 PDF 路径和 SHA-256、实测页界及逐页审阅；`review.content_sha256` 使用基础版式模块的 `review_digest` 生成。技术结果保留基础模块的检查结果以及比赛规则下逐项确认的调整。

- `shuwei_summary_occupancy` 可设为 `measure_without_numeric_target`。基础清单仍需给出封面标题、摘要和关键词的实测对象。策略 `source` 写入已确认 Summary 页规则的来源编号和位置，`basis`、`target_fraction`、`tolerance` 为 JSON null。
- `shuwei_verify_ink_bounds` 为 true 时，重渲染基础检查报告中的文字越界边缘。越界处出现墨迹、文字无可见墨迹、不可识别的对象和其他基础错误都会保留。
- `shuwei_non_prose_spans` 逐项记录物理 `page`、提取到的 `text`、`font`、字号 `size`、四元 `bbox`、`role` 与有具体依据的 `reason`。记录须精确匹配当页唯一 PDF span。
- 数学字形的 `role` 为 `math`。填写 `source` 的运行相对路径、SHA-256、原始 TeX 数学片段分别为 `path`、`sha256`、`fragment`。页审需确认公式。适配器核对短数学斜体符号和当前 TeX 片段。
- 图中文字的 `role` 为 `figure_label`。填写 `form_xref` 和图号 `figure`。页审需确认图件和图注。适配器临时去除该页实际放置的 PDF Form，确认只有对应图件引入该标签。图注仍按正文规则检查。
- 旧字段 `shuwei_figure_regions` 需从新清单移除。对确需作为图标签审查的 span 重新收集精确证据、检查渲染，再签署新清单。

替换 PDF 或 TeX 后重新生成受影响的格式证据。正式发布状态仍按完整交付与赛事规则核实。
