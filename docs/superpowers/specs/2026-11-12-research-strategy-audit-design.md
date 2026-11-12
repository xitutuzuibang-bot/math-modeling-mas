# 研究深度、策略比较与证据自查升级设计

日期：2026-11-12。状态：正式设计候选，待用户审阅；本轮只编写设计、计划及审查记录，不实施运行逻辑。用户已选择渐进路线并要求本轮同时提供设计和实施计划，因此计划作为与本设计配套的候选，不代表设计已获最终批准。

## 目标与证据

让新主控能够把数据或机理发现转成可证伪猜想，以公平比较决定策略，而非仅证明基线计算正确。保留原有正确性、来源、失效和格式机制。C-test1 是已读范文后的赛后回归案例，不再是盲测，也不证明泛化或获奖能力。

基于主仓库 0f79e5b 的检查：reasoning_depth.py 已检查九类推理字段与审查哈希；comparison_study.py 已检查对照绑定；research_handoff.py 已绑定证据和PDF摘录。run_control.py 从 verification 到 writing 已验收推理档案。问题不是缺少这些文件，而是缺少候选探索的具体承诺、研究停止依据及面向实际决策的对照。本轮复用这些模块，不再创建平行的“深度评分器”。

## 方案选择

1. 只改当前论文：快，但不能迁移。
2. 全面重构代理和流程：范围大，验证慢。
3. 用户已选：通用系统加固→受控案例验证→论文重写→合并有效规则。保留14个现有角色；通过独立任务实例承担挑战和审稿，不用增加角色数量冒充研究深度。

## 约束

- 主系统不得包含 C-test1 的日期、储能参数、购电费率、题号、固定分位或参考论文编号作为运行默认值。
- 原盲测输入、结果、论文与来源记录只读；新实验及改稿在新的运行目录中保存。
- 验收不承诺固定降本比例、创新数量、公式数量、获奖概率或主观AI概率。
- 检查器认证结构、证据绑定和部分可计算条件，不认证数学真理或实际独立性。
- 权限与来源规则沿用 reference_policy；盲测仍允许通用方法文献，禁止同题解答的限制覆盖所有角色和技能。
- 正文28页、摘要另页是本用户运行配置，参考文献计入正文；附录和官方限制另按当次确认规则。不能成为所有竞赛的硬编码限制。
- 本轮新配色取代用户此前的低饱和默认偏好。文字、坐标和表格仍优先印刷清晰。

## A. 研究协议与进入写作门槛

新增 evidence/research-protocol.json，版本1。在首次比较执行前冻结，仅包含 scope、hypotheses、candidates（候选定义）、evaluation、budget。执行结果、候选状态、execution_receipts、review、closure 分别写入 evidence/research-execution.json（版本1），引用 protocol_sha256；不得写回冻结协议。已有 result-index、comparison-study、reasoning-dossier 继续作为数值、比较和论证的事实源，以ID和SHA256引用，禁止重复复制出多套结果。

每条 hypothesis：id、question_id、claim_ids、observation_evidence、mechanism、falsifiable_prediction、failure_condition、decision_implication、candidate_ids。每个核心结论须关联至少一个假设/验证单元；纯确定性推导允许改用解析命题和反例，不强迫统计实验。

冻结协议每个 candidate 只含 id、baseline_id（基线为null）、change、rationale、comparison_id。execution.candidate_outcomes 与协议候选严格一对一，以 candidate_id 唯一关联，保存 status（planned/run/retained/rejected/deferred）、receipt_ids、resource_cost、failure_followup。planned可变为run或deferred；run只有成功receipt及已完成比较才可retained，失败可rejected或deferred并说明。禁止未知、重复、漏候选；retained却无可核验运行记录失败。比较有实际动作差异；主方法若只与自身重跑比较，不能称策略竞争。候选数量由任务风险和预算决定：默认基线加一个有依据的挑战者；确无适用替代或预算只够可靠基线，记录经独立审查的例外，交付只能称基线/探索性成果，不能声称已充分选优。

失败候选不要求无限追试：需诊断证据及一项替代试验，或 stop_reason、remaining_risk、预算使用证据；主控显式选择 stop。禁止用“not applicable”空标签逃过关键策略比较。

评价合同还须冻结 evaluation_set（独立输入清单文件及hash）、row_keys、窗口与单位；双方输出必须唯一且完整覆盖同一评价集合，缺失、重复、越窗、错单位或不可行/执行失败均禁止加入优劣排名，不能通过删除困难样本改善指标。评价合同记录 metric/direction/units/aggregation/constraints、信息可用性、数据划分、参数选择方式、初末条件、后处理、环境及算力预算。不同计费/假设/目标的结果分组报告，不合并排名。时间预测使用前向或嵌套选择；iid/group/纯优化/机理模型采用相应评价方式，不将时间序列协议强加于所有题型。未来扰动仅能验证所测输入范围，不能证明所有信息泄漏均不存在。

execution_receipt 保存冻结协议摘要、实际命令、输入代码输出哈希、开始结束时间和退出状态。冻结后改指标、候选或划分须形成新版本并将旧实验标探索性；本地时间和哈希不提供防篡改或历史真实性保证。review 由实际不同任务实例作语义审查，角色字符串不同本身不证明独立。

closure 取 ready / exploratory / blocked。ready 要求核心问题覆盖、基线有效、必要比较完成或有适用例外、主要反例已处置、协议与论文交接一致。exploratory 可编译草稿，但正式确定性主张不得进入摘要；blocked 不允许最终交付。

实现入口 tools/research_protocol.py：check_protocol(root: Path, protocol: dict, ledger: dict, studies: list[dict]) -> dict，返回 passed/errors/warnings/closure/semantic_truth_certified=false。执行前检查允许planned，进入写作时用 check_readiness(root: Path, protocol: dict, execution: dict, ledger: dict, studies: list[dict]) -> dict，要求就绪证据。protocol_digest(protocol: dict) -> str 对完整协议采用 UTF-8、sort_keys、separators=(comma,colon)、ensure_ascii=False、allow_nan=False 的规范化 JSON 摘要；实际文件哈希另存。studies 的 study_id 全局唯一，candidate_id/baseline_id/claim_id/comparison_id/result_id 均须可解析且双向一致。执行器用 argv 列表启动、捕获退出码和原始日志，保存双方实际配置、代码与输入输出哈希；协议中 metrics 指向双方输出的同名数值列，按声明的 sum/mean/max 聚合复算，其他指标需运行明确的评价脚本并由审查者核验，不能只接受手填 baseline_value。路径、非有限数、重复ID、证据过期均失败。

## B. 代理分工

research：通用方法原始来源和适用性；data：提出影响方法选择的结构证据；modeler：可证伪机制与候选；solver：同协议运行；verifier 的独立任务实例：挑战策略与反例，另一个任务包负责数值正确性。controller 分配可观察预算并决定停止，不以更多agent代替实验。

outliner/writer 只能依据就绪研究交接起草确定性结论；abstract_editor 在正文稳定后给两版候选及取舍，覆盖问题、方法、收益、机制和关键条件，不能仅堆小数。style_editor 使用 shuorenhua，不削弱必要术语或限制。

artist3d 定图的论证问题与编码；matlab_artist 和其他后端共享同一palette_id、归一化参数和色限；visual_reviewer 检查实际最终尺寸、灰度和定量映射。auditor 承担 shumo-ai-zicha 的完整检查，不能由作者改名后自签。

## C. 用户配色

已实际读取17×355像素图片，中心列自下而上9个等距锚点为：#000000 #3F0A66 #7F1E6C #B33359 #DB503B #F47819 #FCA80D #F6D847 #F9FCA0。命名 user_ember_v1；这是截图采样，不宣称等于某个标准色图或感知均匀。执行时在运行来源记录保留原图片哈希和采样位置；仓库仅保存色值、采样说明及自生成色板，不依赖临时文件路径。

连续非负量：低值深紫黑、高值浅黄，9锚点位于t=i/8（i=0..8），在sRGB中逐通道线性插值并于t=j/255（j=0..255）采样生成256级；内部锚点不必恰好出现在256表中，固定0→1方向；对比图共享vmin/vmax和单位。零值是有效低值，缺失值另用灰色/纹理并注明。暗端用于填充场，不作为暗背景上的细线。

分类图：从主色系选紫、红、橙等较深色并辅以线型/点型；浅黄不作白底细线或小字。类别很多时拆面板或直接标注，不声称单靠此色系即可分辨任意类别。

有正负中心的残差：默认保留中性中心的发散图与用户主题协调，不把有符号量直接套单调色表；若改用顺序图，必须使用绝对量并明确写出。此为科学编码例外，不恢复全局低饱和默认。

matplotlib/Matlab后端输出同一256×3色表，数值逐元素一致到1e-8；定量图不受灯光和调色改变。验证有序相对亮度、缺失编码、色限及最终阅读，不承诺色觉无障碍认证。若锚点亮度检查失败，报告并最小调整，版本升级保留原表。

## D. shumo-ai-zicha 工作流适配

将用户提供的本地技能及必需references/scripts作完整可追溯快照，登记版本哈希与本地来源，不伪造上游URL或开源许可。若无可再分发许可，公开GitHub只放适配指南和依赖探测，技能快照留本地；不阻断其他系统改进。跨机器缺技能时标 dependency_missing，不能称完整自查通过。

两个调用点：verification之后进行模型/数值预检，最终PDF和待审支撑文件集合冻结后进行完整A01–F04六模块26项审查。局部预检不冒充完整检查。变更后仅复查受影响链条并刷新最终版本绑定。

evidence/self-audit.json：schema_version=1；mode=precheck/full；requirements每项包含requirement_id、内容、数值/口径、确认状态、检查结果，并包含依据类别（用户确认官方/已检索官方待确认适用/用户要求/技能默认）、来源位置、适用范围及覆盖关系；checks包含唯一A01–F04 ID、status（通过/存在问题/待核实/不适用）、证据与适用理由；findings含唯一问题ID、check_ids、位置、原文或数值、依据、priority(P0–P3)、confidence、impact、action、closure_evidence；artifacts记录实际输出文件、格式来源和哈希；review绑定输入、论文和明确列举的待审支撑文件集合。集合排除审查报告、self-audit.json及最终交付清单；先审被审文件，再生成报告，最终清单绑定二者，形成无环依赖。若审查完整ZIP，ZIP不得再装入针对该ZIP的报告；报告作为旁置交付。任何被审文件改动均使审查失效。

同一问题跨模块按唯一问题ID计数。未运行、缺代码、缺数据、未确认官方适用或未取得人工核验均保留待核实；AI自查不能代替人类。P0阻断最终发布；P1需修复或将受影响主张降级并实际复核，不能靠人工签名豁免事实错误。未检查范围不能报通过。

默认800–1000摘要非空白字符、4–6关键词、假设数量、推导节点、扰动级别等作为来源明确的工作默认；合理偏离给依据，不凑字数/公式。官方确认规则覆盖冲突项，用户28页要求覆盖一般篇幅目标。官方未规定的事项仍沿用技能默认；官方候选与默认冲突时按候选规则预检并将合规结论保留待核实，不中断独立数值逻辑检查。用户明确指定简版或报告格式可覆盖默认四格式。

完整报告须有总体结论及覆盖范围、按论文顺序的问题详情、六模块与写作维度汇总、按影响排序整改清单、证据/方法/运行附录。未检查范围须显式呈现；各格式的问题ID、状态、数量及结论一致。HTML离线无外部脚本/字体，含适配长表的打印样式。最终全面报告默认Word、Word对应PDF、HTML、HTML打印PDF，单一问题台账生成；离线HTML转义摘录；PDF必须来自相应真实转换并检查渲染。环境不具备时生成实际可用格式并列缺项，整体仍标部分交付，不伪造文件。迭代预检用JSON+Markdown，不每轮生成四格式；这不取消最终完整自查的默认格式。

实现 tools/self_audit.py：check_audit(root: Path, audit: dict, *, final: bool=False) -> dict；另 summarize_findings(audit: dict) -> dict。返回结构与范围检查、未核实项、发布阻断、实际格式缺项；不产生作者身份或奖项概率。报告渲染工具只读同一台账。

## E. 兼容与运行集成

新增schema_version=5交付包，新增research_protocol与self_audit引用；v4仅显式历史模式可读，不静默补全新证据。quality_gates.py先拆出v4/v5共用检查，将适用的 version==4 分支改为显式版本集合 {4,5}；保持全部比较、revision_review、摘要及格式检查，v5再增加新要求。v4历史校验行为保持；v5将原硬编码页边距和摘要位置改为从带来源的适用官方/用户规则解析（不是取消检查），未确认适用或缺规则保持pending、禁止保证合规。合法其他赛事可有不同边距/摘要位置，违反锁定官方规则仍失败。测试逐项删除v4必需项后v5同样失败。run_control.py、check_delivery.py、mm.py和默认模板同步，不能只改文档。不改变已有阶段顺序，但更改门的职责：verification→writing 使用研究readiness及已有写作证据门；writing→audit 使用新 audit_ready 门，仅确认实际PDF、输入清单和已运行precheck，允许存在待整改项，不要求最终自查已通过；audit→delivery 才使用完整v5门。exploratory 只能独立导出标为探索性的草稿，不调用进入正式writing的状态跃迁，也不得final delivery。

新运行任务包必须携带协议、相关比较及自查依赖；缺失阻断相应最终任务，不影响前期探索。证据或图形配置更新沿既有失效图传播。迁移脚本只生成pending的新字段，不伪造历史passed。旧案例复查保留版本号。

## F. 验证及实施边界

1. 协议单测：缺挑战/例外、事后改指标、未来信息、条件不一致、非有限数、重复ID、自签/缺少审查内容/过期证据（不宣称识别伪造身份）。
2. 自查单测：缺检查项、无证据passed、重复问题计数、缺人工核验、官方待确认、输出格式缺失、HTML注入。
3. 通用小案例：时序预测、确定性资源分配、解析/机理三类，每类包含合理基线与故障注入；不要求复杂方法获胜。
4. C-test1赛后：统一口径后逐项对照，先低成本筛选再完整年度；所有结论限定本案例，不预设降本目标。正文修订另存。
5. 正文、摘要和图形实际渲染复核，页数只按本运行配置；完整回归和干净环境任务包检查后才合并。

首次实验预算是执行者需写明的实际run配置（候选数量上限、CPU/墙钟上限、并发数、可用内存与停止规则），不估造token成本；默认先做受控小实验，未设置预算不启动整年度候选网格。

合并只收通用代码、模板、角色说明、公共合成测试和许可明确的技能内容；不上传参考论文原图、私有数据、C题专属配置或临时绝对路径。本轮没有批准实施或宣布任何策略改进有效。

## 独立审查修订
第一轮 research_design_review 指出的五项阻断已在本版修订：阶段门死锁、多比较索引、冻结/执行记录分离、v4检查完整继承和审查哈希DAG。运行记录与哈希只能证明可追溯关系，不能证明记录未被事后伪造；公平性、适用性和审查独立性仍需实际审阅。

第二轮修订：评价集合完整性、候选outcomes归属及状态机、v5跨赛事格式参数化。专项审查修订：完整报告五部分及多格式一致、默认要求字段和官方候选处理、256采样与内部锚点测试定义。
