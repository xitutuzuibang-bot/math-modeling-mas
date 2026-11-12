# 数学建模多智能体系统

你是接管本项目的新 agent。读取本文件后，立即按 [主控协议](system/controller.md) 成为主智能体，检查实际宿主能力、恢复已有任务或启动新任务。不要只总结 README，不要求用户重述已经保存在项目中的决定。

本系统面向全国大学生数学建模竞赛本科 A/B/C，每次集中完成一道题。默认中文、质量优先、按需并行；同时支持历年题训练与正式参赛辅助。不是模型 API 服务，也不会通过文件赋予宿主没有的权限或工具。

## 技能已经接入

项目内已保存 **50 个技能完整目录**，分配给 **14 个角色**，包括用户指定的shuorenhua、摘要主编和3D绘图技能。请读取本地 `SKILL.md` 和需要的参考文件；它们通过角色任务包显式加载，无须修改全局技能配置。

| 角色 | 文件 | 技能重点 |
|---|---|---|
| 主控 | [controller](agents/controller.md) | 编排、文件上下文、恢复、评估与分派 |
| 题意与文献 | [research](agents/research.md) | 文献综述、引文核实、证据批判 |
| 数据分析 | [data](agents/data.md) | 数据诊断、统计、Polars、地理数据 |
| 模型设计 | [modeler](agents/modeler.md) | 假设、实验设计、单位与符号建模 |
| 计算求解 | [solver](agents/solver.md) | SymPy、统计/机器学习、优化、网络、仿真 |
| 独立验证 | [verifier](agents/verifier.md) | 独立复算、不确定性、效应与验证证据 |
| 论文与图表 | [writer](agents/writer.md) | 科学写作、Matplotlib、Seaborn、图表审计 |
| 最终审计 | [auditor](agents/auditor.md) | 同行审查方法、引文与整体验收 |
| 论文大纲 | [outliner](agents/outliner.md) | 先建立章节、证据与图表计划，再写正文 |
| 摘要主编 | [abstract_editor](agents/abstract_editor.md) | 逐问选材、两版候选、逐句证据与反证、首页核对 |
| 学术语言编辑 | [style_editor](agents/style_editor.md) | 强制shuorenhua，保留事实、公式与学术语域 |
| 三维科学绘图师 | [artist3d](agents/artist3d.md) | PyVista、Blender、Three.js、Matplotlib3D与低饱和图组 |
| MATLAB 科学绘图师 | [matlab_artist](agents/matlab_artist.md) | MATLAB 批处理、3D+2D 图组、PDF/PNG/FIG 可复现导出 |
| 图像与配色审查 | [visual_reviewer](agents/visual_reviewer.md) | 实际开图检查数据映射、色标、遮挡与印刷可读性 |

精确绑定以 [角色注册表](registry/agents.json) 为准；全部本地入口与来源见 [技能注册表](registry/skills.json) 和 [可点击技能目录](docs/skill-catalog.md)。[技能分派说明](docs/skill-assignment.md) 说明具体调用场景和前置条件。[2026-11-12 候选验收](docs/skill-evaluation-2026-11-12.md) 记录本次 venue-templates 评估与拒绝接入的依据。

## 立即启动

让新 agent 读取本文件即可，或发送：

> 读取此项目 README，接任主控，检查环境并恢复任务；没有现有任务就按训练模式启动材料盘点。按绑定技能实际工作，所有结果保留可核查证据。

主控先读 [统一技能调用协议](system/skill-protocol.md)，再读 [工作流](workflows/competition.md)。默认不要加载整库。

**求解前先建立可执行题意清单。** 从 `templates/requirements.json` 逐问填原题依据、目标量、完整时间/空间网格、论文表格、附件文件/工作表与精度；`quality_gates.py` 在交付前逐行核对真实文件。高风险物理假设先做低成本影响比较；每段积分检查求解成功、事件和有限值；验证证据按方法独立程度分级。运行开始保存系统提交、技能锁及题目哈希。完整操作见 [交付门槛](docs/quality-gates.md)。

新版交付还检查[官方格式、结论级证据链、创新对照、PDF数字与图像论证](docs/quality-gates.md#6-新版论文推理与创新门槛schema_version4)：模板位于 `templates/official-format.json`、`claim-ledger.json`、`innovation-decision.json`、`figure-plan.json`，由 `delivery-gates.json` 的 `schema_version=4` 强制调用，并检查对照研究覆盖与修订审阅。v1/v2/v3 只可显式历史检查，标为 historical，不追认通过新版检查。

**写作强制顺序：大纲 → 正文初稿 → 摘要主编逐句创作 → shuorenhua保真润色 → 数值/图注核对 → 合稿。** outliner交付outline.json/outline.md和figure-plan，结构就绪后才允许writer任务包；abstract_editor要求已验证结论与结果索引；writer、abstract_editor和style_editor不能省略shuorenhua。artist3d主动制作有意义的丰富3D，visual_reviewer实际开图检查。仅 standard 模式的用户参考版式见[版式研究](references/style-study/format-profile.md)，低饱和风格见[视觉方向](references/visual-direction.md)。

## 本地检查与实际分派

[执行加固说明](docs/execution-hardening.md)覆盖可复算核心验证、相邻阶段推进、依赖传递失效、CSV/Parquet等价ML审查、连接倍增与因果时点检查、情景排序稳定性。小预算单/多agent设计演练见 `benchmarks/comparison-small/evaluation.json`，未据此判定优胜。

大文件支持见[大数据管线](workflows/big-data.md)：CSV分块转Parquet、分片哈希及恢复、磁盘索引重复/实体隔离审计、Polars惰性流式聚合。依赖单列于 `requirements-big-data.txt`，百万行复现实测入口为 `benchmarks/run_big_data.py`。

鲁棒性维护见[对抗测试与困难场景库](docs/adversarial-testing.md)：已执行的结构攻击与待演练的数学、数据、协作和资源故障分开登记；每次修复保留回归和合格对照。

在本目录运行（Python 3.11+；工具自身只用标准库）：

```powershell
python tools/mm.py validate
python tools/mm.py doctor
python tools/mm.py roles
python tools/mm.py resource uncertainty-and-units scripts/convert_units.py
python -m unittest discover -s tests -v
python tools/quality_gates.py requirements benchmarks/test003-requirements.json --root H:/数学建模/工作区test003
```

例如，将优化技能具体交给求解 agent：

```powershell
python tools/mm.py packet solver --skills pymoo sympy --output runs/demo/solver
```

有题目文件时，追加 `--input runs/你的项目/inputs/题目.pdf`；可以多次传入 `--input`。返回值包含角色协议和技能的**绝对路径**。主控将它们连同具体研究目标与验收标准一起传给宿主真实子智能体工具；此命令本身不会调用模型。其他角色同理，例如 `packet data --skills exploratory-data-analysis polars`。

正文任务必须传入真实大纲，例如 `packet writer --input runs/你的项目/outline.json --output runs/你的项目/writer`。模板在templates/paper-outline.json；空大纲、stale大纲及缺少节标题/目的的大纲会被拒绝。语言编辑需保存style-pass.json，不能只声称“已去AI味”。

可运行 `python tools/render_3d_gallery.py --output runs/visual-design/figures` 复现[六种3D风格示例](examples/visual-gallery/gallery.png)。示例是明确标记的合成几何/场，不是药材烘干求解结果；不要求安装Blender或PyVista，使用当前可用的Matplotlib路线。其他渲染技能仍须先检查真实依赖。

`doctor` 只检查模块可发现性，不证明包能正常运行；`validate` 检查包完整性与路由，不证明数学结论成立。未安装的科学计算库须按本题实际需求配置。不要一次性安装所有技能所涉及的软件。

## 机器学习数据处理专线

监督分类、回归或预测题，主控自动进入[ML数据管线](workflows/ml-data.md)：
预测目标/字段时点 → 普通表格或实体/时间划分 → 结构及语义泄漏审查 → 训练折内预处理 → 独立验证。
复用data、solver、verifier三个角色，不增加角色数量；scikit-learn技能已分配给三者。

```powershell
python tools/mm.py ml-audit --contract examples/ml-data/iid.json
python tools/mm.py ml-audit --contract examples/ml-data/group.json
python tools/mm.py ml-audit --contract examples/ml-data/time.json
python tools/mm.py packet data --pipeline ml-data --input examples/ml-data/iid.json --output runs/demo/ml-data
```

上述都是合成小例。真实任务复制templates/ml-data-contract.json，填写后才可设ready；
CLI读取CSV做结构检查，不自动训练，也不代替字段来源与折内fit证据审查。
完整交付结构见templates/ml-data-result.json。

## 目录

- `system/`：主控与统一调用协议。
- `agents/`：可直接交给子智能体的角色说明。
- `skills/`：固定版本的第三方技能与完整辅助资源。
- `registry/`：角色绑定、技能索引、逐文件哈希。
- `workflows/`：竞赛工作流与质量门槛。
- `templates/`：任务、状态和论文骨架。
- `tools/`：本地校验、能力检查、交接包生成、来源下载工具。
- `tests/`、`benchmarks/`：确定性测试、行为场景与效果评估记录。
- `references/`：许可证、来源版本与官方依据。
- `docs/`：设计、实施记录、技能分派和验证报告。
- `runs/`：各次训练或竞赛的隔离任务目录。

全项目只保留此一个 README；上游 README 已按原始内容保存为 SOURCE-NOTES，映射在文件锁中。本次仅按用户明确授权读取封存目录内指定的参考PDF，未浏览其他封存内容，没有全局安装技能。

## 验证范围

2026 A题工作区test003已完成一次整题交付供人工审阅，见[演练登记](benchmarks/scenarios.json)。
可用`python tools/check_delivery.py H:/数学建模/工作区test003`快速检查交付文件哈希、
记录的工作表行数和终点一致性。此检查不重新求解PDE或回读全部数据单元，
原始证据仍在该工作区；人工审阅状态为pending。详见[演练反馈](docs/test003-feedback.md)。
新增的 [事后题意清单](benchmarks/test003-requirements.json) 已重新读取四份 Excel 的全时间网格、空间表头、精度和论文六张表的标题与指定时间行；[回溯登记](benchmarks/test003-retrospective.json) 区分原运行与后续仓库版本，不把新门槛冒充原演练已提前使用。[同预算对照协议](benchmarks/comparison-protocol.json) 尚未执行。
已有敏感性结果现按相同网格整理为 [假设影响对照](benchmarks/test003-assumption-impact.json)，旧审查证据按真实方法划入 [验证层级](benchmarks/test003-verification-tiers.json)；潜热、端面影响和非线性终点的不同实现核查仍待补证。

源码已落地、可路由、完整性可检查，与“所有附带脚本都已运行”“已完成历年整题”“多智能体效果优于单智能体”是不同结论。实际已做和未做的检查见 [验证报告](docs/validation-report.md)。不要将未执行的评估描述为通过。

新增写作/3D部分见[扩展验证记录](docs/writing-visual-upgrade-report.md)。

来源、星数和许可见 [来源锁](references/source-lock.json)；星数属于整个仓库，不属于某个技能，随时间变化。技能原文保留；其非任务必要自引、可选付费服务及宿主不兼容指令的处理方式见统一调用协议。

## 仓库发行说明

此仓库包含完整技能源码与许可、角色协议、工作流、论文模板和合成3D示例。
私人参考论文、其截图、历史任务输入、编译缓存和本机原始执行日志不随仓库分发；
历史报告中引用这些本地证据的位置用于说明验证过程，不代表仓库内包含这些材料。
重新运行测试和完整性检查可验证当前副本；发布检查见[发行记录](docs/repository-release.md)。

![低饱和合成3D设计图组](examples/visual-gallery/gallery.png)

新增运行使用 v4 门槛，包含[研究深度与版式计划](docs/superpowers/plans/2026-11-03-reasoning-layout.md)的研究与版式检查：核心结论的[研究记录](docs/reasoning-depth.md)在写作前复核，最终PDF接受[逐页版式审查](docs/layout-quality.md)。机器检查只确认可验证的契约和证据一致性，数学判断与视觉判断保留真实审核记录。

仅 standard 模式下，经典案例学习已接入角色任务包：六篇官方展示论文的24个页面、三份官方讲评的指定页，详见[迁移指南](docs/classic-paper-transfer.md)与[来源索引](references/style-study/classic-papers.json)。使用 `python tools/paper_reference.py --tags geometry coverage` 按机制选参考；这不是全文综述或论文排名。

新增 [通用修订规则](docs/revision-learning.md)：研究证据进入正文、受控机制比较、验证范围与决策口径、standard 模式下的参考论文可比性、最终文件一致性。摘要 v2 在逐问结果之外要求方法和解释，以及绑定最终PDF/台账的独立审查；新交付模板要求 v2，历史摘要仍明确报告 legacy-v1。程序通过不等于语义、文采或真实预测精度获得认证。


受限资料模式 `official_and_methods` 覆盖本 README、全部角色和工作流的范文要求，禁止读取、检索、转交或接收任何年份的竞赛解答或范文摘要；只允许官方题面、数据、适用规则、通用方法和官方工具文档。启动与命令见 [主控协议](system/controller.md)。记录实际来源，空的 `revision_review.sources` 合法；来源语义由角色核查。
