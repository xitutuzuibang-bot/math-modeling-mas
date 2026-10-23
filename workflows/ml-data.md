# 机器学习数据处理特殊管线

触发：题目需要监督分类、回归或预测，且表格中的样本、实体或时间存在训练/评价边界。
主控在formulation之后、baseline之前进入本支线，依次交接data → solver → verifier，
通过后回到baseline/solving。不按A/B/C字母自动选算法。聚类、纯优化与物理仿真不强制套此管线。

## 启动与技能

data实际读exploratory-data-analysis与scikit-learn；solver读scikit-learn；
verifier读scikit-learn与verification-before-completion。按需要补statistical-analysis、polars、
statsmodels、uncertainty-and-units，不能把自动增加技能路径当成已经读过。

复制templates/ml-data-contract.json到本次runs目录，填写预测问题、样本单位、预测时点/跨度、
目标定义、可用特征与其来源依据、切分策略。status=ready仅表示契约定义就绪。
先建立split-manifest.csv，再由原始数据只读合并出带partition字段的派生CSV；不修改原始附件。
必须保存原始及派生哈希、行数、键连接关系、划分脚本、随机种子和参数。

```powershell
python tools/mm.py packet data --pipeline ml-data --input runs/PROJECT/contract.json --output runs/PROJECT/tasks/ml-data
python tools/mm.py ml-audit --contract runs/PROJECT/contract.json
python tools/mm.py packet solver --pipeline ml-data --input runs/PROJECT/contract.json --output runs/PROJECT/tasks/ml-solver
python tools/mm.py packet verifier --pipeline ml-data --input runs/PROJECT/contract.json --output runs/PROJECT/tasks/ml-verifier
```

任务入口加载本工作流、契约、必需技能与结构审查结果。data/verifier可接收结构失败的数据进行修复或审查；
solver入口拒绝结构审查失败。每次重跑，避免依赖陈旧报告。CLI不执行预处理、不训练模型、不调用子智能体。
**结构passed不是整条管线passed**；主控必须审阅下列语义与拟合证据才能允许实际训练。

## 阶段与验收

| 阶段 | 主责 | 操作与必须交付的证据 |
|---|---|---|
| 问题与字段契约 | data＋modeler | 每行代表谁/何时，预测何种未来量。字段字典含类型、单位、缺失含义、采集时点、可用时间、来源与是否目标衍生。目标、行ID、分组ID、划分列不作直接预测特征。 |
| 原始审计 | data | 检查缺失、重复、异常、单位、ID连接倍增与标签含义。探索性结论和验证性推断分开；不按全体标签筛特征，不为了得分删除测试异常。 |
| 固定划分 | data | 保存逐行ID、实体ID/时间及partition的清单。预测对象/时间改变就重新确定边界，旧结果标stale。测试集在方案冻结后只作最终一次评价，访问记录真实保存。 |
| 结构与语义审查 | data，verifier独立复核 | 运行ml-audit，核对全部警告；查ID/实体交叉、重复/近重复、未来字段、事后统计、目标代理、标签时间窗口重叠。字段可用性需查来源，不能信任契约中的true。保存leakage-review.md。 |
| 折内预处理 | solver | 依据本题生成可重跑的ColumnTransformer＋Pipeline代码。数值填充/缩放、类别填充/编码、特征选择、降维均只fit当前训练折；验证/测试只transform。目标编码用折外编码；重采样仅在训练折，必要时用适配的重采样管线。 |
| 基线与调参 | solver | 先常数/多数类或朴素时序基线，再候选模型。按目标选择指标并记录方向、单位和聚合方法；只在训练区间内部做交叉验证/调参，不用测试分数选择模型、阈值或特征。 |
| 独立复核 | verifier | 独立读取划分清单与输入，检查实体集合/时界、折内fit样本、训练统计量来源、未知类别处理、输入输出行ID映射及指标复算。把留出集某数值改成极端值，验证训练预处理统计量不变；这只是一个复核项，不能代替语义审查。 |
| 回主流程 | controller | 收集ml-data-result.json、数据字典、清单、处理代码/版本、日志/哈希、复核结果、未解决问题。严重泄漏未关闭不得进入求解结论；后续写作仍走大纲、shuorenhua和图表审查。 |

## 三种划分

- **iid普通表格**：必须有独立同分布理由；分类可在样本条件允许时分层。随机种子只保证可重复，不能证明独立性。
- **group实体分组**：患者、设备、商店等同一实体的重复观测整体划分；使用GroupKFold/GroupShuffleSplit等匹配方法。若任务要求预测已见实体的未来，则按实际部署条件重新定义，而非机械禁止所有实体复用。
- **time时间预测**：train早于validation，validation早于test；使用滚动或扩展窗口验证。时间带时区；gap覆盖标签预测跨度、发布延迟与窗口重叠，数值由问题给依据。滞后/滚动特征必须因果生成，禁止居中窗口和未来反填。实体与时间同时约束时，写专用联合分割器并独立检验两个边界；现有time契约可额外指定group_column做严格实体隔离，不能假装已适配所有面板预测目标。

## 审查工具的范围

ml-audit只用标准库，读取UTF-8 CSV：每行唯一row_id，partition为train/validation/test且均非空，
三份都有标签。官方无标签待预测集是另外的inference数据，不冒充带标签test；本工具不替它评价精度。
它检查契约字段、目标/ID作为特征、缺失标签/划分、实体交叉、带时区的时间顺序及gap，
记录输入/契约哈希与缺失统计。时间检查针对契约指定时刻，**不自动计算标签区间的重叠**。
特征可用性的声明缺失/为false会被拒绝，但其真伪必须另行核实。

跨集合相同特征产生警告：可能是重复泄漏，也可能是合法的相同协变量，不能一概删除。
异常值按来源和机制处理；目标缺失不填成伪标签。分类若训练仅一类或留出出现训练未见标签会报错，
开放集识别等不同任务需另设计评价。缺失特征可保留给训练折填充，不等于原始数据已足够可用。

该审查器逐行读取CSV，也接受big_data产出的Parquet分片目录，ID/实体/特征指纹使用SQLite磁盘索引；
保留相同契约和检查。XLSX需先保留类型、日期及ID语义地转换并核对行数。详见docs/execution-hardening.md。
不加载不可信pickle/joblib模型文件。审查通过不证明机器学习模型有效或效果优于其他建模方法。

## 依据

已于2026-10-23核对scikit-learn官方文档：[预处理一致性与数据泄漏](https://scikit-learn.org/stable/common_pitfalls.html)、
[分组与时间序列交叉验证](https://scikit-learn.org/stable/modules/cross_validation.html)。
具体API按本机真实版本核实，不把技能描述的版本当成已经安装的版本。
