# 竞赛工作流与阶段验收

## 表格时间与行键

题意清单的 CSV/XLSX 若采用日期或文本区间，按 [类型行键规范](../docs/requirements-typed-rows.md) 声明 `row_keys`；原数值时间网格继续用 `time`，两者不可混用。对稀疏事件先记录生成规则，再从已独立核验的结果解析期望键，禁止从待验输出自拷期望。

## 引用策略

`standard` 保持常规参考方式；用户要求不使用竞赛解答或范文时选 `official_and_methods`。该策略覆盖主控和所有角色，优先于 README、工作流、角色及技能中要求参考的步骤：跳过这些步骤，不调用内置范文工具，也不改用网页或本地范文，不得委托其他角色检索、阅读或接收其摘要。禁止竞赛解答、参考范文、优秀或获奖论文、赛题答案讲评及任何摘要或摘录；只使用锁定官方题面、官方数据、实际适用官方规则、通用方法和官方工具文档。主控及角色负责实际核查来源，软件不认证其语义；记录实际检索及来源。`revision_review.sources=[]` 是合法的实际选择。图表采用用户偏好和本项目公开通用规则。

主控从 `templates/state.json` 初始化运行。可执行阶段表与 `tools/run_control.py` 对齐。选题、路线取舍、绘图和人工审查是阶段内任务。产物失效时保留原因并重做受影响的步骤，前向推进只允许相邻阶段。

| 进入阶段 | 主责 | 复算门槛及任务 |
|---|---|---|
| intake | controller、research | 保存只读原始材料、输入哈希、规则候选和缺失项。探索包先盘点。 |
| formulation | research、data、modeler | `requirements` 检查逐问题意与可执行产物计划。 |
| baseline | modeler、solver | `assumptions` 检查假设和高风险项影响，冻结正式候选协议。 |
| solving | solver、verifier | `numeric` 复核基线，再执行保留的候选。记录入口、约束、事件、预算和失败。 |
| verification | verifier | `numeric` 复算实际比较证据，逐结论登记验证级别、结果索引与独立研究审查。 |
| writing | outliner、writer、abstract_editor、style_editor、绘图角色 | `writing` 复算核心结论、结果、验证与 ready 研究。依次做大纲、正文、摘要、保真润色和图件复核，再编译。 |
| audit | auditor、新审核上下文 | `audit_ready` 复核实际 PDF、输入与已执行预查。预查可以保留问题。进入后独立终审、实际看图、逐页复核和记录人工反馈。 |
| delivery | controller | `delivery` 复算完整 v5 清单、证据、审计和报告。通过后才推进状态。 |

## 可执行门槛与共用文件

主控通过 `tools/run_control.py` 复算门槛后推进阶段，依赖变更执行传递失效。核心验证保存可复算比较证据，不能只自报passed；数据连接、时序与方案稳定性接口见 [执行加固](../docs/execution-hardening.md)。

数据规模可能超过内存或重复扫描成本较高时，由data进入 [大文件管线](big-data.md)，交付Parquet分片manifest、磁盘索引审计与可复现性能记录，再由verifier检查；不会自动替代ML语义防泄漏门槛。

新版运行还须复制 `templates/official-format.json`、`claim-ledger.json`、`innovation-decision.json`、`figure-plan.json`、`abstract-brief.json`；`delivery-gates.json` 使用 schema_version=5。旧案例的 v1–v4 仅显式历史检查并标记 historical-vN，不能称为通过新版门槛。

每次运行复制 `templates/requirements.json`、`assumptions.json`、`verification-evidence.json`、`solver-records.json`、`result-index.json`、`delivery-gates.json` 到运行目录 `evidence/`，填入真实题目、文件名和哈希。空模板只供填写，不是通过证据。`requirements.json` 是后续代码输出网格、论文表格计划和附件检查的共同规范；变更它后，结果索引关联产物全部变为 stale。含糊的终点、采样或域外位置须记录原题依据与解释。求解前运行 `quality_gates.py requirements-plan <清单> --root <运行目录>`，只校验原题、题号集合、清单结构和解释，不要求产物已存在；动态终点可先用 `stop_policy` 声明，求解后填入真实 `stop` 再运行完整 requirements 门槛。

开始高分辨率前运行 `python tools/quality_gates.py assumptions runs/<项目>/evidence/assumptions.json`。高风险假设应有低成本对照的模型影响量和数值误差量，单位一致；缺参数无法定量时如实维持未通过，先补数据或由用户作真正需要的决策。不得将网格收敛误差当作物理模型有效性。

求解器调用后立即用 `guard_solution(solution, require_event=..., constraints=...)` 拦截失败、未触发事件、非法值和物理约束失败，再输出 `solver-records.json` 的真实版本哈希。验证角色填 `verification-evidence.json`，核心结论若只重跑主求解器仍不能通过独立方法门槛。

论文、图注、附件数字从 `result-index.json` 的同一 claim 值生成；`tools/artifact_pipeline.py render` 会在依赖过期时拒绝合稿。大表先用 `estimate` 估量，再用 `export` 流式生成 XLSX；长计算用 `save_checkpoint` / `load_checkpoint` 保存状态并核对输入与代码哈希。变更输入后用 `artifact_pipeline.py stale` 列出需重算的结果、图与文稿位置。

交付前运行 `python tools/check_delivery.py evidence/delivery-gates.json --root <运行目录>`；它逐项读取实际文件并交叉核对要求与结果索引，任何环节失败即退出非零。PDF 表格标题、工作表、全部时间行、空间列与四位精度需在 requirements 中声明，不能只数文件。运行开始用 `quality_gates.py provenance --run-root runs/<项目> --input runs/<项目>/inputs/<原题> --output runs/<项目>/evidence/run-provenance.json` 保存系统提交号、技能锁摘要、环境和题目哈希。这个提交号代表运行开始时的系统版本，不以后来的仓库 HEAD 回填。

## 不可混淆的状态

监督学习数据在formulation后、baseline前进入[机器学习数据处理管线](ml-data.md)。它复用data、solver、verifier，
覆盖iid、group、time契约与防泄漏门槛；输出ready是契约就绪，结构passed是自动检查结果，均不等于整条ML支线passed。
完整证据通过后回主流程；未使用机器学习的题目记为not_applicable并说明理由。

`pending` 未做；`running` 正在执行；`passed` 有证据通过；`failed` 有证据不满足；`blocked` 缺少必要外部条件；`stale` 输入已变更；`not_applicable` 有明确不适用理由。代码退出0、数学正确、模型有效、人工核验为不同检查项。

## 时间与预算

审查阶段按 `docs/adversarial-testing.md` 进行风险驱动的对抗演练。先证明合格基线可通过，再注入错配、失效与反例；对关键结论选择相关语义攻击并留真实证据。正式 delivery 命令默认只接受 schema_version=5；`--allow-legacy`仅供历史回溯。

启动时询问已有上下文未提供的截止时间和资源预算。没有精确token/费用接口时记录可观察的调用、时长与计算资源，不估造开销。先保留完整题意覆盖、正确基线、关键验证、论文一致和提交要求，再裁剪候选数量与非必要复杂模型。

模型与论文任务可不同步并行，但只有主控或指定合稿者写共享主文件。各角色写独立目录，任务包只包含所需技能，不加载其他角色全部技能。

## 官方规则

查 references/official-sources.md，并在每次正式参赛重新核实年份、赛区及补充通知。队外交流、AI使用、论文格式等由真实适用规则决定。系统内部多代理不能替代参赛队主导与人工核验。

## 研究任务包与探索稿

正式 `research`、`solver` 任务须传 `--research-plan evidence/research-plan.json`。清单包含 `claims`、`research_protocol` 和 `comparison_studies`，均为运行根相对路径。任务包运行 `check_protocol`，允许已冻结的计划态对照；计划中的假设、候选、比较、指标、评价集和预算先于执行冻结。低层 `run_candidate` 的回执只说明该次执行，`check_readiness` 还复算协议、独立审查、结果索引及全部核心结论的对照或解析证据。对照路线的 `research_execution.result_indexes` 必须绑定写作与交付使用的结果索引。

早期盘点、试算和草稿用 `--task-phase exploratory --output drafts/<任务ID>`。用 `artifact_pipeline.py render` 将正文渲染到该目录，再从该目录用项目原有 XeLaTeX 流程编译，保留探索标记、PDF 和编译日志。探索稿不推进正式写作和交付；若缺对照且预算或条件不足，保留实际发现与限制。仅纯解析范围可凭已完成、独立复核的受限证明达到 ready。主控在 `state.research` 保存真实计划、执行与闭合状态，在 `state.audit` 记录预查、包、账本和最终清单。

`templates/writing-gate.json` 是 verification → writing 和正式写作包的共同接口。`verifications` 复制实际核验条目数组，其他文档按相对路径引用。比较结果逐个附件和展示值绑定已复核的回执及[可重算的转换](../docs/research-protocol.md)，并在 study 审核中固定换算、单位和适用条件。`outliner` 传 `--writing-manifest`，正式正文、摘要及润色包从就绪大纲的 `research_review.writing_manifest` 读取同一清单。写作前按 [研究交接](../docs/research-handoff.md) 核查结论论证、最强异议及边界，最终交付在实际 PDF 上查正文论证片段。

## MATLAB 绘图分支

模型结果可用后，主控按 docs/matlab-graphics.md 分派 matlab_artist，必载 MATLAB、科学可视化与单位技能。数据/求解 → 图计划 → MATLAB 实际导出 PDF/PNG/FIG 与源码/哈希 → 独立视觉审查 → 图注保真与论文排版。失败或数据过期阻止图进入完成状态。

## 对照、来源和终审

基线与候选共用测量算子、数据窗口和划分、预处理与校准、干扰参数与背景项、正则化、约束、目标、选择规则和预算。独立复核真实代码、配置与回执，只改变声明的因素。确实同时改变多项时标为联合干预，未隔离的混杂保留在解释里。作者和独立挑战者使用不同任务记录。

主控在运行根 `state.json` 中保存批准的 `budget.user_constraints` 和当前执行以外的历史回执路径及哈希，失败试跑和旧协议版本的成本继续计入。独立审核预算和完整历史后，执行记录绑定整个 `budget` 对象的摘要。就绪门累计历史与当前回执并校验运行上限。首轮无历史须明确审核空清单，未知或缺失的已声明预算计量保持待核实。字段与签署顺序见 [研究协议](../docs/research-protocol.md#cumulative-run-budget)。

摘要使用 v3，逐问交代方法、带条件结果和解释，并记录独立核验、三种题名候选、两种摘要及逐句审阅。按 [来源规则](../docs/source-bound-format.md) 在实际 PDF 的确认摘要页核对文字和数字。占页比例及容差记录本次运行的来源，版式 v2 绑定实际 PDF、图计划与配色。最终 PDF 逐页人工核对；任何输入、配色、图件或正文变更都需要重审受影响产物。

写作进入 audit 使用 `templates/audit-ready.json`，以真实纸面、预查和输入哈希生成 `audit_ready` 门槛。完整 auditor 包传 `--audit-ready evidence/audit-ready.json --config <运行配置>`，按 [自查集成](../docs/self-audit-integration.md) 保存实际包与外部技能锁。最终完成 26 项自查、关闭阻断项、留存真实人工反馈和生成报告；先写账本、再渲染报告、回填报告记录、最后封存清单。缺材料、规则确认、转换或人工反馈仍待核实。
