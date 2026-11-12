# 实际技能分派

2026-11-12 核对注册表，共 50 项技能、14 个角色。精确入口以 [技能目录](skill-catalog.md) 和 [角色注册表](../registry/agents.json) 为准。venue-templates 已评估并拒绝接入，国赛仍使用适用官方规则快照、现有 PDF 门槛和独立视觉验收。见 [候选验收](skill-evaluation-2026-11-12.md)。

## 强制写作与三维绘图分派

- outliner：scientific-writing、shuorenhua必读，另配scientific-brainstorming、citation-management。先交outline与figure-plan。
- writer：必读scientific-writing、shuorenhua，必须输入ready大纲；原有绘图与引用技能继续保留。
- abstract_editor：必读scientific-writing、shuorenhua，默认加scientific-critical-thinking；按需用units、citation-management、peer-review。必须输入ready大纲、已验证claim-ledger和result-index，再逐句构造摘要。
- style_editor：shuorenhua强制，scientific-writing、citation-management辅助；正文/摘要/图注均保真核对。
- artist3d：scientific-visualization、matplotlib、units＋pyvista-visualization＋blender-rendering-workflow/blender-asset-validation＋threejs-fundamentals/geometry/materials/lighting/shaders/postprocessing/performance。
- visual_reviewer：scientific-visualization、verification、units、critical-thinking、matplotlib、blender-asset-validation和threejs-performance；实际看图独立验收。

Three.js来源仓库约3.7k星；PyVista和Blender来源不足100星，领域适配更强，明确按其本身源码与本机能力检查，不把它们说成高星。PyVista/Blender本机尚未运行；目前已运行Matplotlib3D设计图组。原技能中的jet或不存在的MCP能力不沿用。详见references/visual-direction.md。

建设者已完成发现、核查、固定版本和本地打包。新 agent 不必从零寻找这些技能。注册表是机器可读的绑定依据；每次分派只选本次需要的技能。

## 初版来源筛选（2026-10-21）

2026-10-23新增[机器学习数据支线](../workflows/ml-data.md)：data绑定并实际读取exploratory-data-analysis和scikit-learn，
solver读取scikit-learn，verifier读取scikit-learn与verification-before-completion；
`--pipeline ml-data` 自动补充这些技能。

先按 find-skills 查 skills.sh，再核查 GitHub 原始技能、完整目录和许可证。精确 stars、提交与维护时间在 references/source-lock.json。仓库星数不是单技能质量或运行证明。

- Scientific Agent Skills：27项，计算、数据、方法、论文和图表。
- Agent Skills for Context Engineering：7项，编排、上下文、恢复、工具与评估。
- Superpowers：4项，独立分派、调试、代码测试和证据验收。
- Vercel Skills：1项，维护阶段的技能发现。

不直接复制当前逐技能许可受限的 Anthropic pdf/docx/xlsx；不把已弃用的 OpenAI 旧技能仓库当作新安装主来源。已有宿主文档/PDF/表格技能可按能力调用，不能假定所有新环境都有。

## 主控 controller

filesystem-context、multi-agent-patterns、context-compression、context-degradation、memory-systems、tool-design、evaluation、dispatching-parallel-agents、verification-before-completion、find-skills。

默认：filesystem-context、multi-agent-patterns。长任务交接增加 context-compression；并行增加 dispatching-parallel-agents；最终验收增加 verification-before-completion。find-skills 仅在建设/维护缺失技能时调用。

## 题意与文献 research

literature-review、citation-management、scientific-critical-thinking、markitdown、hypothesis-generation。

题意盘点和研究先选 literature-review；核引文加 citation-management；转换输入加 markitdown，但解析不完整必须留缺口。提出机制候选才读 hypothesis-generation。

## 数据 data

exploratory-data-analysis、scikit-learn、uncertainty-and-units、polars、statistical-analysis、statsmodels、geopandas、markitdown。

首次材料检查用 EDA＋units；大表处理加 polars；地理数据加 geopandas；实际推断再加统计技能。原始数据保持只读，训练/验证边界先于任何拟合型预处理。

## 模型 modeler

scientific-brainstorming、hypothesis-generation、experimental-design、uncertainty-and-units、sympy、statistical-analysis、networkx、pymoo。

基础模型先选 brainstorming＋units。解析推导选 sympy，网络结构选 networkx；采样或仿真比较设计选 experimental-design。pymoo 只针对需要的复杂多目标/黑箱问题，精确方法仍需先评估。

## 求解 solver

sympy、statsmodels、scikit-learn、pymc、pymoo、networkx、simpy、matlab、polars、geopandas、systematic-debugging、test-driven-development。

根据确定的模型选具体技能，不把默认列表全部加载。调试技能在异常时使用，代码测试用于重复执行的函数和缺陷；不为每个数学公式创建形式化软件测试。

## 独立验证 verifier

verification-before-completion、uncertainty-and-units、scientific-critical-thinking、statistical-analysis、statistical-power、sympy、shap、scikit-learn、evaluation、systematic-debugging、experimental-design。

默认 verification＋units，再按所检验的数学问题选独立方法。统计功效不是所有题目的必检项，SHAP也不用于证明因果或模型正确。

## 论文 writer

scientific-writing、scientific-visualization、matplotlib、seaborn、citation-management、markitdown。

先读 writing＋visualization；具体绘图方法按需加入。渲染与最终论文 PDF 检查使用当前宿主的真实能力。不得将未编译的骨架称为论文成品。

## 终审 auditor

peer-review、verification-before-completion、scientific-critical-thinking、uncertainty-and-units、citation-management、evaluation。

按用户自有材料的内部审计调用 peer-review；实际读取、复算和引用证据决定结论，不用通用 LLM 总分代替硬约束。

## 前置依赖与可用性分级

1. **已打包**：入口、参考、脚本和许可已下载，逐文件校验通过。
2. **可路由**：角色绑定与任务包可生成，入口在本项目内。
3. **已做本机演练**：仅对实际运行的模块、脚本和案例成立，见验证报告。
4. **竞赛效果已验证**：须完成历年题和受控对照；首版未达到这一等级。

知识型技能不产生额外工具；算法型技能需要真实运行库。doctor 仅发现模块，无法代替导入和样例计算。无需凭一个“可用”标签把这些状态混在一起。

## 上游适配

原始技能不改写，保留作者、引用和许可证文本。项目统一协议约束：不自动加推广引文，不默认付费/API服务，不照抄Bash，不凭技能创建权限，不把期刊要求或软件开发流程套到每道竞赛题。上游某个可选分支需要未打包资源时，先禁用该分支，不能把它算为已满足。

skills.sh 部分科研技能显示约1.9K–2.4K安装（2026-10-21查询的舍入值），但页面会更新；未锁定的逐技能安装数在 registry 中保留 null，不能用仓库总安装数冒充单技能安装数。

## MATLAB 科学绘图 matlab_artist

必需 matlab、scientific-visualization、uncertainty-and-units；按需 verification-before-completion。负责实际 MATLAB 图形生成、导出和来源记录，artist3d 给图计划，visual_reviewer 独立验收。执行入口与本机探测见 docs/matlab-graphics.md。
