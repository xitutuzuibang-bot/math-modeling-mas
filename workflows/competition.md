# 竞赛工作流与阶段验收

## 表格时间与行键

题意清单的 CSV/XLSX 若采用日期或文本区间，按 [类型行键规范](../docs/requirements-typed-rows.md) 声明 `row_keys`；原数值时间网格继续用 `time`，两者不可混用。对稀疏事件先记录生成规则，再从已独立核验的结果解析期望键，禁止从待验输出自拷期望。

## 引用策略

`standard` 保持常规参考方式；用户要求不使用竞赛解答或范文时（包括对 C 类测试的要求，不限年份）选 `official_and_methods`。该策略覆盖主控和所有角色，优先于 README、工作流、角色及技能中要求参考的步骤：跳过这些步骤，不调用内置范文工具，也不改用网页或本地范文，不得委托其他角色检索、阅读或接收其摘要。禁止竞赛解答、参考范文、优秀或获奖论文、赛题答案讲评及任何摘要或摘录；只使用锁定官方题面、官方数据、实际适用官方规则、通用方法和官方工具文档。主控及角色负责实际核查来源，软件不认证其语义；记录实际检索及来源。`revision_review.sources=[]` 是合法的实际选择。图表采用用户偏好和本项目公开通用规则。

按真实题目组织任务，不固定小问数量或 A/B/C 的数学类型。阶段可回退；回退后使依赖旧输入或旧模型的产物失效。主控从 templates/state.json 建立每次运行的状态。

| 阶段 | 主责与技能 | 产物和进入下一阶段的条件 |
|---|---|---|
| intake | controller、research；filesystem-context、markitdown | 原始材料只读副本、输入哈希、规则候选、缺失项。无题目不得进入求解。 |
| selection | research、modeler；critical-thinking、brainstorming | 候选题结构、资料与算力需求、风险和用户真实选题；已选题可跳过。 |
| formulation | research、data、modeler；EDA、units、hypothesis | 从原题逐项建立 `evidence/requirements.json`，写清每问量、时间端点/间隔、空间位置、文件/工作表、精度及含糊解释；建立 `evidence/assumptions.json`。二者未就绪不得求解。 |
| baseline | solver、verifier；具体数学技能 | 基础方法真实运行、可行性和至少一种独立检查；失败则定位原因。 |
| route-choice | controller、modeler | 简单基线先通过；`innovation-decision.json` 记录候选收益、代价、消融证据和保留/淘汰理由，不设创新数量配额。 |
| solving | solver；按结构选精确法、统计、优化或仿真技能 | 高分辨率计算前先通过假设影响门槛；可复现代码、环境、日志、求解器与事件成功门槛、约束检查、断点。失败即停止下游。 |
| verification | verifier；verification、units、统计/独立算法 | 按同实现复核/不同算法/外部原理三层登记。核心结论至少有后两层之一；另一个 agent 重跑同 RHS 只能记第一层。 |
| outlining | outliner；scientific-writing、shuorenhua | 先交outline.json/outline.md、逐节要求/证据映射、claim-ledger与figure-plan；核心结论证据链就绪才进入确定性正文。 |
| writing | writer；scientific-writing、shuorenhua、citation | 按就绪大纲写正文，与结果索引一致，不能先写整篇再倒补大纲。 |
| abstract-editing | abstract_editor；scientific-writing、shuorenhua、critical-thinking | 正文与核心结果就绪后做证据矩阵、两版摘要候选、逐句反证和取舍；`abstract-brief.json` 覆盖每问及核心结论，再与PDF首页核对。 |
| illustrating | artist3d；Matplotlib、PyVista/Blender/Three.js按能力选 | 丰富、有意义的3D与必要切片/投影、低饱和配色、可复现图组；无真实数据只许标明示意。 |
| style-review | style_editor；shuorenhua强制，scientific-writing | 保真与残留套话两遍检查，正文/摘要/图注均覆盖，保存style-pass。 |
| visual-review | visual_reviewer；scientific-visualization、verification | 实际开图检查数据映射、尺度、遮挡、色标和印刷可读性；正文图须有独立论证目的，定量3D须配2D/切片/曲线。之后由writer真实编译并做PDF版面检查。 |
| audit | auditor，新上下文 | 完整要求—结论链、格式、引用、复现和残留风险，修复有关闭证据。 |
| human-review | controller＋用户 | 正式参赛逐项人工审查的真实反馈；训练记录其实际覆盖，不伪造。 |
| delivery | controller | 用同一份题目要求清单核对实际 PDF 表格与附件全时空采样，再汇总假设、求解、验证、结果索引及版本来源；任何门槛失败不得标记已完成。 |

## 可执行门槛与共用文件

主控通过 `tools/run_control.py` 复算门槛后推进阶段，依赖变更执行传递失效。核心验证保存可复算比较证据，不能只自报passed；数据连接、时序与方案稳定性接口见 [执行加固](../docs/execution-hardening.md)。

数据规模可能超过内存或重复扫描成本较高时，由data进入 [大文件管线](big-data.md)，交付Parquet分片manifest、磁盘索引审计与可复现性能记录，再由verifier检查；不会自动替代ML语义防泄漏门槛。

新版运行还须复制 `templates/official-format.json`、`claim-ledger.json`、`innovation-decision.json`、`figure-plan.json`、`abstract-brief.json`；`delivery-gates.json` 使用 schema_version=4。旧案例的 v1/v2/v3 仅显式历史检查并标记 historical-vN，不能称为通过新版门槛。

每次运行复制 `templates/requirements.json`、`assumptions.json`、`verification-evidence.json`、`solver-records.json`、`result-index.json`、`delivery-gates.json` 到运行目录 `evidence/`，填入真实题目、文件名和哈希。空模板只供填写，不是通过证据。`requirements.json` 是后续代码输出网格、论文表格计划和附件检查的共同规范；变更它后，结果索引关联产物全部变为 stale。含糊的终点、采样或域外位置须记录原题依据与解释。求解前运行 `quality_gates.py requirements-plan <清单> --root <运行目录>`，只校验原题、题号集合、清单结构和解释，不要求产物已存在；动态终点可先用 `stop_policy` 声明，求解后填入真实 `stop` 再运行完整 requirements 门槛。

开始高分辨率前运行 `python tools/quality_gates.py assumptions runs/<项目>/evidence/assumptions.json`。高风险假设应有低成本对照的模型影响量和数值误差量，单位一致；缺参数无法定量时如实维持未通过，先补数据或由用户作真正需要的决策。不得将网格收敛误差当作物理模型有效性。

求解器调用后立即用 `guard_solution(solution, require_event=..., constraints=...)` 拦截失败、未触发事件、非法值和物理约束失败，再输出 `solver-records.json` 的真实版本哈希。验证角色填 `verification-evidence.json`，核心结论若只重跑主求解器仍不能通过独立方法门槛。

论文、图注、附件数字从 `result-index.json` 的同一 claim 值生成；`tools/artifact_pipeline.py render` 会在依赖过期时拒绝合稿。大表先用 `estimate` 估量，再用 `export` 流式生成 XLSX；长计算用 `save_checkpoint` / `load_checkpoint` 保存状态并核对输入与代码哈希。变更输入后用 `artifact_pipeline.py stale` 列出需重算的结果、图与文稿位置。

交付前运行 `python tools/quality_gates.py delivery runs/<项目>/evidence/delivery-gates.json --root runs/<项目>`；它逐项读取实际文件并交叉核对要求与结果索引，任何环节失败即退出非零。PDF 表格标题、工作表、全部时间行、空间列与四位精度需在 requirements 中声明，不能只数文件。运行开始用 `quality_gates.py provenance --run-root runs/<项目> --input runs/<项目>/inputs/<原题> --output runs/<项目>/evidence/run-provenance.json` 保存系统提交号、技能锁摘要、环境和题目哈希。这个提交号代表运行开始时的系统版本，不以后来的仓库 HEAD 回填。

## 不可混淆的状态

监督学习数据在formulation后、baseline前进入[机器学习数据处理管线](ml-data.md)。它复用data、solver、verifier，
覆盖iid、group、time契约与防泄漏门槛；输出ready是契约就绪，结构passed是自动检查结果，均不等于整条ML支线passed。
完整证据通过后回主流程；未使用机器学习的题目记为not_applicable并说明理由。

`pending` 未做；`running` 正在执行；`passed` 有证据通过；`failed` 有证据不满足；`blocked` 缺少必要外部条件；`stale` 输入已变更；`not_applicable` 有明确不适用理由。代码退出0、数学正确、模型有效、人工核验为不同检查项。

## 时间与预算

审查阶段按 `docs/adversarial-testing.md` 进行风险驱动的对抗演练。先证明合格基线可通过，再注入错配、失效与反例；对关键结论选择相关语义攻击并留真实证据。正式delivery命令默认只接受schema_version=4；`--allow-legacy`仅供历史回溯。

启动时询问已有上下文未提供的截止时间和资源预算。没有精确token/费用接口时记录可观察的调用、时长与计算资源，不估造开销。先保留完整题意覆盖、正确基线、关键验证、论文一致和提交要求，再裁剪候选数量与非必要复杂模型。

模型与论文任务可不同步并行，但只有主控或指定合稿者写共享主文件。各角色写独立目录，任务包只包含所需技能，不加载其他角色全部技能。

## 官方规则

查 references/official-sources.md，并在每次正式参赛重新核实年份、赛区及补充通知。队外交流、AI使用、论文格式等由真实适用规则决定。系统内部多代理不能替代参赛队主导与人工核验。

## v3研究与版式门槛

按 docs/reasoning-depth.md 在建模阶段创建研究记录，验证阶段完成证据与语义审查。先大纲后创作仍为强制顺序；正式写作任务包通过 outline.research_review 读取当前运行的dossier和ledger并重新验收。run_control writing清单新增reasoning_depth路径。

最终按 docs/layout-quality.md 对实际PDF逐页审阅，记录可核对的视觉检查；不能只看提取文本或LaTeX源文件。templates/delivery-gates.json 的v4清单同时检查研究深度、官方合规和视觉版式。保留实际未完成项目，不把合成测试通过当作真实论文通过。

## MATLAB 绘图分支

模型结果可用后，主控按 docs/matlab-graphics.md 分派 matlab_artist，必载 MATLAB、科学可视化与单位技能。数据/求解 → 图计划 → MATLAB 实际导出 PDF/PNG/FIG 与源码/哈希 → 独立视觉审查 → 图注保真与论文排版。失败或数据过期阻止图进入完成状态。

## 修订经验与摘要 v2

执行 docs/revision-learning.md：按本题配置受控对照、验证对象、输出决策与参考可比性。新运行使用摘要 brief schema_version=2 及 delivery 的 abstract_min_schema_version=2，逐问方法/结果/解释与独立验证进入真实首页，修改内容、台账或PDF后重新审核。旧简报只能标记 legacy-v1，不冒充通过新增门槛。通用规则不包含特定赛题的模型、参数、题数或误差阈值。

## v4 对照与修订交接

modeler 提交竞争解释和可失败试验；verifier 独立核对控制变量并签署对照研究。writer 将证据与限定写进正文，abstract_editor 按题问选择已验证材料，visual_reviewer 记录实际查看的最终 PDF 物理页。所有关键结论须由通过的 study 覆盖，或提供经审阅的不适用理由；修订审阅绑定最终 PDF 与台账。
