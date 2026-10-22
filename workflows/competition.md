# 竞赛工作流与阶段验收

按真实题目组织任务，不固定小问数量或 A/B/C 的数学类型。阶段可回退；回退后使依赖旧输入或旧模型的产物失效。主控从 templates/state.json 建立每次运行的状态。

| 阶段 | 主责与技能 | 产物和进入下一阶段的条件 |
|---|---|---|
| intake | controller、research；filesystem-context、markitdown | 原始材料只读副本、输入哈希、规则候选、缺失项。无题目不得进入求解。 |
| selection | research、modeler；critical-thinking、brainstorming | 候选题结构、资料与算力需求、风险和用户真实选题；已选题可跳过。 |
| formulation | research、data、modeler；EDA、units、hypothesis | 每问要求、变量单位、数据审计、依赖与可验证基线。 |
| baseline | solver、verifier；具体数学技能 | 基础方法真实运行、可行性和至少一种独立检查；失败则定位原因。 |
| route-choice | controller、modeler | 候选路线的证据、成本、创新价值与用户真实决策。 |
| solving | solver；按结构选精确法、统计、优化或仿真技能 | 可复现代码、环境、日志、结果、约束检查。 |
| verification | verifier；verification、units、统计/独立算法 | 关键结果复算、边界/反例/数据检验，未解决的重要问题不能通过。 |
| outlining | outliner；scientific-writing、shuorenhua | 先交outline.json/outline.md、逐节要求/证据映射与figure-plan；结构ready才进入正文。 |
| writing | writer；scientific-writing、shuorenhua、citation | 按就绪大纲写正文，与结果索引一致，不能先写整篇再倒补大纲。 |
| illustrating | artist3d；Matplotlib、PyVista/Blender/Three.js按能力选 | 丰富、有意义的3D与必要切片/投影、低饱和配色、可复现图组；无真实数据只许标明示意。 |
| style-review | style_editor；shuorenhua强制，scientific-writing | 保真与残留套话两遍检查，正文/摘要/图注均覆盖，保存style-pass。 |
| visual-review | visual_reviewer；scientific-visualization、verification | 实际开图检查数据映射、尺度、遮挡、色标和印刷可读性。之后由writer真实编译并做PDF版面检查。 |
| audit | auditor，新上下文 | 完整要求—结论链、格式、引用、复现和残留风险，修复有关闭证据。 |
| human-review | controller＋用户 | 正式参赛逐项人工审查的真实反馈；训练记录其实际覆盖，不伪造。 |
| delivery | controller | 可审阅 PDF/源码/代码/数据说明/验证与真实AI使用材料；缺失项明确。 |

## 不可混淆的状态

监督学习数据在formulation后、baseline前进入[机器学习数据处理管线](ml-data.md)。它复用data、solver、verifier，
覆盖iid、group、time契约与防泄漏门槛；输出ready是契约就绪，结构passed是自动检查结果，均不等于整条ML支线passed。
完整证据通过后回主流程；未使用机器学习的题目记为not_applicable并说明理由。

`pending` 未做；`running` 正在执行；`passed` 有证据通过；`failed` 有证据不满足；`blocked` 缺少必要外部条件；`stale` 输入已变更；`not_applicable` 有明确不适用理由。代码退出0、数学正确、模型有效、人工核验为不同检查项。

## 时间与预算

启动时询问已有上下文未提供的截止时间和资源预算。没有精确token/费用接口时记录可观察的调用、时长与计算资源，不估造开销。先保留完整题意覆盖、正确基线、关键验证、论文一致和提交要求，再裁剪候选数量与非必要复杂模型。

模型与论文任务可不同步并行，但只有主控或指定合稿者写共享主文件。各角色写独立目录，任务包只包含所需技能，不加载其他角色全部技能。

## 官方规则

查 references/official-sources.md，并在每次正式参赛重新核实年份、赛区及补充通知。队外交流、AI使用、论文格式等由真实适用规则决定。系统内部多代理不能替代参赛队主导与人工核验。
