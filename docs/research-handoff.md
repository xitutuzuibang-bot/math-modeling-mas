# 研究到论文的交接

让正文保留足以复核的推导、实际核验与结论边界，逐项绑定当前运行证据。

1. modeler/verifier 填写 templates/research-handoff.json，保存为运行目录 evidence/research-handoff.json。每个核心 claim 一个 unit，明确题问、推导、方法选择、发现、最强异议、执行过的检验及结果、适用域。
2. anchors 至少分别有 kind=derivation 与 kind=validation；每条含 path、sha256、excerpt、supports。路径必须在运行目录内，摘录必须真实存在，supports 说明该证据支持本单元哪一步。允许复用文件，不能用无关的局限说明支撑控制方程。
3. disposition 只有 resolved 或 bounded 可进入正式写作；pending/未解决的阻断不得通过。bounded 必须在 scope 和论文正文中明确保留条件，审查者判断是否足够，不允许换标签掩盖问题。
4. outliner 安排 paper_section 与 paper_excerpt：后者是准备进入正文的完整关键论证段落，不是一个数字或通用短语。最终给出 paper_page（PDF物理页号，从1起）。关键误差表区分网格、时间、终点和模型误差；不适用的分析给实际理由，不能机械套模板。
5. auditor 承担研究质量终审。review 的 reviewer 是真实代理ID或实际审查人，不得与任何 unit.author 相同；reviewer_kind=agent|human 如实记录。units 为 claim_id 到具体审查理由的映射，覆盖所有单元。审查必须打开来源并重建关键推论，不能只检查字数或字段。

签署时设置 status=accepted，content_sha256 使用 tools/research_handoff.py 中 digest(data)；ledger_sha256 为 `sha256(json.dumps(ledger,sort_keys=True,ensure_ascii=False).encode()).hexdigest()`。签署绑定整个交接内容及结论台账；重新计算哈希不能代替重新审核。

正式 writer、style_editor 和 abstract_editor 从就绪大纲的 `outline.research_review.writing_manifest` 读取写作清单。写作清单的 `research_handoff` 为运行根相对路径，任务包复算对应的研究、论证与交接。对照路线绑定实际 study ID 和干预定义，解析路线绑定审查过的证明和边界证据。

成稿后，审核最终页面并设置 `review.paper_sha256` 为实际 PDF 哈希。用 `python tools/check_delivery.py evidence/delivery-gates.json --root <运行目录>` 复算 `research_handoff` 子门并留存输出。正文摘录匹配忽略空白，公式提取不稳定时可选包含具体推论与证据的文字并查看实际公式和表格。修改 PDF 后重新验收。

程序能拦截缺失、陈旧、自审身份相同、未解决异议以及论证未进入指定PDF页面。程序不能认证审核身份、判定摘录相关性或证明数学正确；有意填写空泛文字仍需语义审查识别。禁止用语义真伪认证来描述通过结果。

摘要按难点、方法理由、发现与检验组织，集中保留必要适用条件。图计划先考虑输入诊断、误差、阈值和机制对照，再决定3D表达是否合适。页数目标取自本次运行的用户要求与官方限制，补充内容必须有研究价值。

## 验证记录（2026-11-09）

149 项单测通过；其中新增 9 项覆盖有效单元、核心结论漏交、陈旧证据/审核、作者自审、未解决异议、路径逃逸、真实 PDF 摘录与正式 writer 任务包拦截。仓库 validate 与差异检查通过。用 test005 实际 evidence/outline.json 经新主库的外部运行入口分派 writer，退出 1：缺少 evidence/research-handoff.json，未创建输出任务目录。该反例证明旧研究通过不能绕过新交接要求；未重写 test005 或把它重新标成通过。新增协议能否改善完整论文质量，仍需下一次完整运行评价。

迁移到新题时同时执行 [通用修订规则](revision-learning.md)。历史案例和特定算法只作为经验来源，不成为新题的默认方程、数值或验证工具。
