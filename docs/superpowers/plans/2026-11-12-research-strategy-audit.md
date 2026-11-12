# Research Strategy and Audit Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 强化可证伪推理与公平策略竞争，接入数模自查和用户渐变配色，并以通用回归及赛后案例验证实际效果。

**Architecture:** 扩展现有比较、推理和交接模块；新增冻结研究协议与执行记录适配器、自查适配器，复用现有角色。版本5继承版本4全部验证，区分研究就绪、审稿入口与最终交付。

**Tech Stack:** Python现有标准库/unittest、既有JSON registry、NumPy/Matplotlib及MATLAB按环境实际能力使用、现有LaTeX/PDF流程；报告转换依赖运行时探测。

**Spec:** `docs/superpowers/specs/2026-11-12-research-strategy-audit-design.md`

状态：用户已批准实施。Task 1 已实现并完成审查修复；Tasks 2–8 继续执行，尚未宣布整体升级完成。后续源码按用户要求直接修改主仓库，运行生成的测试文件和审查记录放在独立试验场。

## Global Constraints

- 主系统不得包含 C-test1 的日期、储能参数、购电费率、题号、固定分位或参考论文编号作为运行默认值。
- 原盲测输入、结果、论文与来源记录只读；新实验及改稿在新的运行目录中保存。
- 验收不承诺固定降本比例、创新数量、公式数量、获奖概率或主观AI概率。
- 检查器认证结构、证据绑定和部分可计算条件，不认证数学真理或实际独立性。
- 用户28页要求为运行配置；通用系统按当次规则判断。不得静默放松既有v4门槛。
- 先登记可观察预算再启动候选网格；停止条件依据证据与预算，不按想要的收益选结果。
- 新配色 user_ember_v1 覆盖旧低饱和默认；有符号量的科学编码例外须有说明。
- 本地技能无明确再分发许可时，不将其全文推送公开GitHub，使用适配指南及依赖探测。

## Review Focus

1. 协议有哈希但实验事后改指标：Task 1/2分别锁规范化摘要、重算指标与探索性降级。
2. 流程有文件却无法进入审稿或报告引用自身：Task 3/6覆盖阶段流转及哈希无环关系。
3. 技能缺失、官方规则待确认或人类未核验仍报告通过：Task 3/6覆盖pending及缺依赖阻断。
4. 配色在分类线条、缺失值、残差中心上误导：Task 5覆盖语义编码和真实印刷尺寸检查。
5. 新schema绕过旧比较/摘要/格式检查或污染旧盲测：Task 6/7逐项删除旧必需字段并核对只读快照。

## 文件与接口布局

新增 tools/research_protocol.py（合同/就绪检查）、tools/experiment_runner.py（执行记录与指标复算）、tools/self_audit.py（自查结构与发布状态）、tools/self_audit_report.py（单台账报告）、tools/palette_contract.py（跨后端色表）。不把新逻辑堆进quality_gates.py；该文件仅集成门槛。

扩展 comparison_study.py、reasoning_depth.py、research_handoff.py、abstract_quality.py、mm.py、run_control.py、check_delivery.py；修改现有角色、注册表、模板、视觉指南和workflow。新增docs/research-protocol.md、docs/self-audit-integration.md。根目录仅保留现有一个README，不另建README。

通用研究文件：research-protocol.json、research-execution.json。自查文件：self-audit.json。兼容模板：delivery-gates.json升级5、state.json增加依赖。新增文件与既有 result-index/comparison-study/claim-ledger 通过ID连接，禁止复制出独立数值事实源。

## Task 1：冻结研究合同与可执行的就绪条件

**Files:** Create tools/research_protocol.py, templates/research-protocol.json, templates/research-execution.json, tests/test_research_protocol.py, docs/research-protocol.md. Modify tools/comparison_study.py, templates/comparison-study.json（为新版研究补study_id与candidate/基线引用，旧独立调用保留兼容）。

**Interfaces:** protocol_digest(protocol: dict)->str；check_protocol(root: Path, protocol: dict, ledger: dict, studies: list[dict])->dict；check_readiness(root: Path, protocol: dict, execution: dict, ledger: dict, studies: list[dict])->dict。返回 passed:bool/errors:list[str]/warnings:list[str]/closure:str/semantic_truth_certified:false。check_protocol只检查执行前合同；check_readiness增加实际比较/收尾。

- [ ] 写独立临时目录fixtures及失败测试：test_duplicate_study_id、test_missing_candidate_reference、test_changed_protocol_digest、test_missing_challenger_requires_reviewed_exception、test_failure_without_followup_or_stop、test_pure_derivation_exception、test_missing_critical_claim、test_nonfinite_budget、test_evidence_escape、test_missing_or_duplicate_outcome、test_retained_without_successful_receipt。合法解析例外可通过但不产生策略最优声明。
- [ ] 运行 `python -m unittest discover -s tests -p test_research_protocol.py -v`，确认因未实现接口失败。
- [ ] 实现接口与模板；冻结内容只含候选定义，状态/结果/审查放execution.candidate_outcomes，与协议候选一对一；planned→run/deferred，run→retained需成功receipt与比较，run→rejected/deferred需失败或停止依据。摘要采用sort_keys=True、ensure_ascii=False、separators=(',',':')、allow_nan=False。studies以study_id索引，检查候选、基线和claim映射；引用哈希变化使readiness失败。候选缺少实际可区分变更由审查者检查并记录，不假装自动理解语义。
- [ ] 运行上述测试及test_comparison_study.py，均通过；以一个纯推导fixture证明没有强迫统计实验。
- [ ] 仅提交本任务文件，提交信息 `feat: add frozen research contracts and readiness checks`。

## Task 2：真实比较执行与输出指标复算

**Files:** Create tools/experiment_runner.py, tests/test_experiment_runner.py. Modify tools/comparison_study.py, tools/research_protocol.py, tools/reasoning_depth.py, tools/research_handoff.py。

**Interfaces:** run_candidate(root: Path, protocol: dict, candidate_id: str, argv: list[str], output_csv: str)->dict（receipt）；aggregate_metric(root: Path, csv_path: str, column: str, aggregation: str)->float（sum/mean/max）；validate_receipt(root: Path, receipt: dict, protocol: dict)->dict。Consumes Task1协议，Produces带protocol摘要、双方配置、实际argv、时间、退出码、代码/输入/输出hash及指标的receipt。

- [ ] 写失败测试：test_metrics_recomputed_not_trusted（CSV值2、4，sum=6，手填7拒绝）、test_nonzero_exit_no_success、test_timeout_no_success、test_output_nan、test_changed_input_stales_receipt、test_different_conditions_no_ranking、test_posthoc_revision_exploratory、test_future_feature_rejected、test_missing_evaluation_row、test_duplicate_evaluation_key、test_wrong_unit_or_window、test_infeasible_rows_exclude_ranking；时间可用性复用data_relations.causal_times，不推断未声明特征是否泄漏。
- [ ] 运行 `python -m unittest discover -s tests -p test_experiment_runner.py -v`，确认失败。
- [ ] 实现argv无shell拼接执行、预算墙钟超时、日志与hash；记录缺失不可自报passed。先用冻结evaluation_set及row_keys验证双方评价行唯一完整、单位、窗口和可行状态，拒绝漏行/重复/越窗/失败；sum/mean/max使用标准CSV与有限数检查；其他指标通过明确评价脚本输出并审核。comparison-study绑定receipt与实际复算值；research-handoff引用同一比较ID/干预定义，防止论文与选模记录分叉。
- [ ] 运行本任务、comparison_study、reasoning_depth、research_handoff相关测试；故障候选失败不能污染另一个成功候选，尚未完成的比较保留pending。
- [ ] 提交 `feat: bind strategy comparisons to executed outputs`。

## Task 3：接入数模自查技能与证据合同

**Files:** Create tools/self_audit.py, templates/self-audit.json, tests/test_self_audit.py, docs/self-audit-integration.md. Modify registry/skills.json, registry/agents.json, tools/mm.py, agents/auditor.md, agents/verifier.md。本地快照目录与文件锁由实际许可决定，不把本机路径写入通用registry入口。

**Interfaces:** check_audit(root: Path, audit: dict, *, final: bool=False)->dict，返回 passed/errors/warnings/pending_checks/release_blockers/missing_formats；summarize_findings(audit: dict)->dict。新增技能id shumo-ai-zicha；跨机器依赖通过运行配置local_skill_roots解析。mm.packet缺必需技能时明确dependency_missing，不使用空占位技能冒充。

- [ ] 写失败测试：test_full_requires_26_unique_checks、test_precheck_cannot_pass_full、test_pass_needs_evidence、test_duplicate_finding_count、test_missing_human_review_pending、test_official_candidate_not_confirmed、test_default_not_official_violation、test_changed_audited_file、test_self_hash_cycle、test_missing_local_skill、test_requirement_fields_complete、test_official_silence_keeps_default、test_candidate_conflict_precheck_pending。26项由A01–A04/B01–B04/C01–C05/D01–D03/E01–E06/F01–F04组成。
- [ ] 运行 `python -m unittest discover -s tests -p test_self_audit.py -v` 确认失败。
- [ ] 阅读并锁定技能SKILL.md、default-requirements、audit-checklist、model-and-reproducibility、writing-review、report-contract及实际被引用资源；核实许可。每项要求保存requirement_id、内容、数值/口径、确认状态和检查结果；已确认官方覆盖冲突，官方未规定保留默认，候选冲突按候选预检保持待核实。实现四种依据、四种状态、P0–P3与置信度正交记录；被审文件集合排除报告和最终manifest，拒绝自循环。P0阻断，P1未修复且主张未降级不得完整通过。
- [ ] 运行本测试、mm注册表与任务包测试；`python tools/mm.py validate`通过。模拟本地技能缺失应明确失败，非自查任务仍可使用其他技能。
- [ ] 提交 `feat: integrate evidence-based modeling self-audit`，公开提交排除未经许可的技能全文。

## Task 4：自查报告与写作/摘要任务约束

**用户补充（实施中确认）：** 强化标题，检索并实际阅读官方展示/获奖论文首页，核对标题与来源，不把展示编号自行认定为奖项等级。标题主编提出至少三种有区别的候选并记录取舍，避免算法名堆砌及无依据的“最优/首次”。将“标题＋摘要约占纸张高度5/6”作为用户版式配置写入摘要brief和layout审查；通过实际PDF内容边界测量，不能用字数、空白占位或极端字号冒充。分开记录标题与摘要主体、关键词和页码范围，文字不溢出且满足已确认官方规则；不可行时报告具体冲突。该目标不是官方通用要求，不硬编码C题内容。实现时同步templates/abstract-brief.json、templates/layout-review.json及必要的layout_quality检查，配正反测试。

**Files:** Create tools/self_audit_report.py, tests/test_self_audit_report.py. Modify agents/abstract_editor.md, agents/outliner.md, agents/writer.md, agents/style_editor.md, tools/abstract_quality.py, tests/test_abstract_quality.py。

**Interfaces:** render_audit(root: Path, audit: dict, output_dir: str, formats: list[str])->dict，返回generated[{path,format,sha256,derived_from}]/missing[{format,reason}]。Formats为md/html/docx/word_pdf/html_pdf；统一输入Task3台账。转换依赖由doctor探测，真实调用失败保留missing，禁止拷贝HTML-PDF冒充Word-PDF。

- [ ] 写失败测试：test_html_escaped（`<script>`作为可见文本）、test_unique_counts_consistent、test_conversion_missing_not_success、test_word_pdf_requires_docx_source、test_report_not_in_audited_set、test_five_report_sections、test_paper_order_and_priority_order、test_user_selected_formats_override、test_cross_format_ids_and_statuses、test_offline_html_and_print_styles；摘要测试保留既有准确性与hash绑定，并检查适用字数/页数要求来源，偏离默认须说明，不能据此假称官方违规。
- [ ] 运行本任务测试确认失败；实现报告合同五部分及两种问题排序、未检查范围、跨格式ID/状态/数量一致；用户指定格式覆盖默认，HTML离线且有打印样式。实现JSON单事实源到md/html/docx，Word/HTML两条PDF转换记录真实来源与工具版本；支持final格式缺失报告。
- [ ] 更新角色：大纲先行、每问难点方法收益机制、两摘要候选与逐句反证、独立读者复述测试。文风审查强制shuorenhua；定性阅读记录与机器校验明确分开。
- [ ] 测试通过后，用合成论文问题台账生成实际可用格式；开PDF查看长表、跨页与字体，无法运行转换时记环境缺项，不宣称四格式已通过。
- [ ] 提交 `feat: render traceable self-audit reports and strengthen abstract review`。

## Task 5：用户渐变配色和绘图代理协同

**Files:** Create tools/palette_contract.py, tests/test_palette_contract.py. Modify templates/figures/palettes.json, references/visual-direction.md, agents/artist3d.md, agents/matlab_artist.md, agents/visual_reviewer.md, tools/render_3d_gallery.py, templates/figure-plan.json。

**Interfaces:** interpolate_rgb(anchors: list[str], t: float)->list[float]；build_palette(anchors: list[str], size: int=256)->list[list[float]]（0–1 RGB）；check_figure_palette(manifest: dict, palette: dict)->dict。新增palette_id=user_ember_v1及norm/vmin/vmax/center/missing_encoding/encoding_kind字段；旧palette_id保留用于历史重现，不再作为新运行默认。

- [ ] 写失败测试：test_exact_anchor_values_at_i_over_8、test_samples_at_j_over_255、test_endpoints_black_yellow、test_256_finite_rgb、test_ordered_luminance、test_missing_not_zero、test_comparison_limits_differ、test_signed_without_center_or_absolute_label、test_light_categorical_line_requires_alternative。
- [ ] 运行 `python -m unittest discover -s tests -p test_palette_contract.py -v` 确认失败。
- [ ] 按设计9锚点t=i/8在sRGB逐通道线性插值；256点在t=j/255采样含两端。分别测试interpolate_rgb的9个精确节点与build_palette的采样位置，不要求256表包含所有内部锚点。记录为截图采样而非标准色图。Matlab读取同一JSON生成色表，不分别手填。新绘图任务包携带色表hash，修改配色使依赖图及最终PDF审查失效。
- [ ] 生成连续场+2D切片、分类曲线、带零中心残差三个合成示例。Matlab可用时导出数值色表与Python比较最大误差<=1e-8；最终尺寸检查浅黄白底、暗端细节、缺失值与灰度。工具不可用明确记未测，不伪报跨后端通过。
- [ ] 提交 `feat: adopt user ember palette across scientific artists`。

## Task 6：流程与版本5集成

**Files:** Modify tools/quality_gates.py, tools/run_control.py, tools/check_delivery.py, tools/mm.py, templates/delivery-gates.json, templates/state.json, workflows/competition.md, registry/agents.json, agents/controller.md, agents/data.md, agents/modeler.md, agents/solver.md, agents/research.md, README.md。Create tests/test_research_audit_integration.py。按实际vendoring变化更新registry/file-lock.json。

**Interfaces:** v5 bundle新增research_protocol/research_execution/self_audit文件引用；新增audit_ready gate={kind:'audit_ready',path,sha256}，其manifest含paper/inputs/precheck哈希。writing门调用Task1 readiness及已有门；writing→audit只检查实际材料及precheck存在，允许问题未关闭；audit→delivery执行完整v5。exploratory仅可在独立草稿输出路径编译，正式transition拒绝。

- [ ] 写失败测试：test_enter_audit_with_findings、test_delivery_blocks_open_p0、test_exploratory_draft_not_final、test_v5_missing_each_v4_required_field、test_v4_requires_explicit_historical_mode、test_palette_change_stales_pdf、test_packet_missing_protocol、test_report_manifest_dag、test_reference_policy_applies_to_self_audit、test_v5_valid_alternate_margins_and_abstract_position、test_missing_or_unconfirmed_rules_pending、test_locked_official_rule_violation。
- [ ] 运行集成测试确认失败。实现共用v4/v5校验，审查全部version==4分支，不能用更改版本号副本绕过逻辑；历史模式输出明确历史标签。v5从带来源适用规则读取边距/摘要位置，v4历史默认不改；未确认规则保留pending，规则违反仍阻断。统一脚本/包导入与CLI版本策略，正式入口拒绝v4静默通行。
- [ ] 各角色使用一致协议/比较ID；挑战任务实例与作者任务记录分离；未执行的语义/视觉/人工检查保留pending。更新workflow与根README，避免文档角色与可执行阶段表脱节。
- [ ] `python -m unittest discover -s tests -v`及`python tools/mm.py validate`通过。测试数以实际输出为准，不承诺固定新增数量。
- [ ] 提交 `feat: enforce research and self-audit release gates`。

## Task 7：通用回归与C-test1赛后实测

**Files:** Create benchmarks/research-strategy/（fixtures、run_cases.py、expected-contracts.json，不建README）；新本地运行目录 `H:/数学建模/试验场/C-test1-研究升级验证/`，内含protocols/code/results/paper/review。Modify docs/research-protocol.md（仅通用经验）。

**Interfaces:** run_cases.py输出每例结构/数值检查、实际比较、故障拒绝及未核实项目，不生成总质量分。本地案例加载同一系统版本、记录独立输入与预算。

- [ ] 先登记三个通用案例：带周期和未来诱饵的时序数据；确定性资源分配（精确基线应可获胜）；有解析参照的机理模型（无统计必要时不强加置信区间）。为每例写预算与预期失效行为。
- [ ] 实际运行并注入错单位、错条件、未来信息、过期输入、伪造通过状态，要求相关门拒绝；合法例外正常完成。证明“更复杂不一定保留”。
- [ ] C-test1在新目录设明确候选上限和墙钟预算，先同口径重建基线，再按预注册顺序进行结构预测、预报融合、阶段参数及机制比较；不假装这是新盲测，不把同年后验结果称跨年泛化。
- [ ] 从实验中保留有效/失败/不显著结果。经批准的重写阶段先大纲后摘要正文，正文28页、原版不改；按自查台账与实际PDF复核。无改进也如实报告，不为验收挑选指标。
- [ ] 主仓库只提交公共合成案例和通用结论；不提交本地C题输入、获奖论文或专属策略配置。

## Task 8：最终独立审查与合并

- [ ] 派未参与实现的审查任务读取完整diff、实际测试日志和典型失败样例，检查研究深度是否仍可被填表绕过、是否存在C题硬编码、是否回归旧门。
- [ ] 修复实质问题后只重跑受影响测试；必要时完整回归一次。确认所有未核实项仍保留，依赖缺失与报告缺格式没有变为passed。
- [ ] 核对原盲测哈希不变、主仓库只有一个根README、发布内容许可与路径均合适。按既有授权合并通用有效改动并同步GitHub，核对远端提交号；未完成的实验不得写“有效”。

## 自审与交付说明

已映射设计A至F至Tasks1–8；主要接口在生产任务和消费任务保持一致。实际代码实现前先建立隔离worktree并读取适用AGENTS。设计批准后按任务执行，不把当前文件的复选框当已完成记录。未知收益和环境能力由实测确定；没有固定质量分、创新配额或获奖承诺。
