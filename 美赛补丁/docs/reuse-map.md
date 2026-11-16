# 数维杯补丁复用清单

2026-11-16；基础仓库已核查版本 `f98e36cf40d194c49c636689bb75234f2fc19424`。本清单是静态调查，不表示运行验收通过。

## 直接沿用主流程

唯一主流程为基础 `workflows/competition.md`：

`intake → formulation → baseline → solving → verification → writing → audit → delivery`

补丁不创建第二套阶段表、角色注册表、求解框架或证据台账。初版本完成于既有 audit 阶段，附加初稿验收结果；人类阅读后的修订仍用原来的失效传播，正式 delivery 不提前冒充完成。

| 能力 | 基础文件/入口 | 本轮使用方式 | 补丁差异 |
|---|---|---|---|
| 主控和阶段推进 | system/controller.md；tools/run_control.py::transition/invalidate | 原阶段、相邻推进、传递失效 | 覆盖赛事、外部运行路径和页数默认；初稿停在audit |
| 题意与文献 | agents/research.md；templates/requirements.json；quality_gates.check_requirements | 逐小问交付与来源，探索后冻结 | 英文题面、数维杯适用规则 |
| 数据诊断 | agents/data.md；workflows/ml-data.md/big-data.md | 依题启用已有专线 | 外部run-root不能与pipeline组合，不谎称已支持 |
| 建模与策略 | agents/modeler.md；docs/research-protocol.md | 原假设检查、基线与候选协议 | 不新造“美赛模型设计器” |
| 求解与预算 | agents/solver.md；tools/research_protocol.py及现有执行入口 | 已冻结协议、真实回执、失败/重跑计费 | 24小时累计上限86400秒；不重置旧回执 |
| 独立验证 | agents/verifier.md；verification-evidence/result-index/claim-ledger | 原独立性分级、结果绑定和对照 | 英文叙述；不得仅同代码重跑声称独立复核 |
| 研究质量交接 | docs/research-handoff.md；tools/research_handoff.py | 原v2逐结论推导/机制/验证/边界 | PDF正文边界从物理第3页起，不能沿用第2页 |
| 写作准备 | run_control.check_writing；templates/writing-gate.json | 就绪研究后正式大纲与写作 | 赛事语种与版式差异由附加说明传递 |
| 大纲→正文→摘要→润色 | agents/outliner/writer/abstract_editor/style_editor.md | 原顺序、摘要v3、shuorenhua保真编辑 | 英文Summary、25页含摘要目录，禁止28页国赛目标 |
| 科学图表 | agents/artist3d/matlab_artist/visual_reviewer.md | 原图计划、实际导出、开图审查、配色与图源绑定 | 英文图表按题意选择图数、图型及实际色表。 [图表指南](figure-guidelines.md) |
| 自查 | agents/auditor.md；docs/self-audit-integration.md | 原技能快照锁、26项、真实证据 | 初稿允许保留人类反馈pending，但明确不是最终发布通过 |
| 技能调用 | tools/mm.py::packet；registry/agents.json/skills.json | 实际读取锁定技能，宿主真实派遣 | 任务包提供差异文档和宿主选型配置。 [模型配置](../config/host-model-policy.json) |
| 论文格式 | quality_gates.check_official_format | **不能直接使用**：国赛硬编码 | 新增数维杯专属PDF检查器 |
| 总交付 | quality_gates.check_delivery_bundle | **首版不改写也不宣称通过**：内嵌国赛格式及人类终审 | 首版止于audit，新增初稿范围汇总；完整正式发布适配留后续 |

## 初稿质量检查与后续正式交付

初稿汇总调用已有研究、写作和审查入口，而非复制总交付函数。检查requirements、assumptions、verification、results、solver、claim_ledger、innovation、figure_argument、paper_numbers、abstract_brief v3、layout_quality、revision_review、provenance、formal_research、research_handoff、figure_dependencies及真实self_audit；在初稿范围保留要求↔结果、核心结论↔验证、结论↔假设/题问、索引↔实际文件、格式/视觉审查↔同一PDF、研究执行↔结果索引、输入/代码/图表↔哈希与失效关系。最终发布专用final_manifest及人类终审仍按基础协议后续完成，初稿自带独立冻结清单，不混用“发布通过”标签。

只新增赛事格式的判断和有明确范围的初稿结果。原正式自查与交付状态原样保留。不得monkey-patch基础模块、过滤错误字符串、回退schema版本或写入虚构human review。通过check_audit_ready进入audit不表示研究已无问题；初稿汇总仍须检查全部技术阻断。

## 已执行的复用验证（2026-11-16）

基础工具和适配器通过合成回归。历史整题的独立数值和视觉复核记录保存在训练运行根。原状态停在 verification，旧回执身份缺口继续登记。详见 [交接摘要](../state/handoff.md)。

## 不新增的内容

不增加新的主控、modeler、solver、writer等角色；不重新安装已有50技能；不创建第二套状态机、数据库、网页控制台或模型API服务；不在本轮实现完整COMAP规则。单题求解脚本属于整题运行资料，存测试区；只有跨题可复用的适配代码进入工作区。
