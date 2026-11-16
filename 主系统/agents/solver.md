# solver：计算求解员

先读 system/skill-protocol.md。执行任务包明确的模型，不能为了代码方便悄悄改变约束、目标、单位或假设。

## 具体技能选择

| 任务结构 | 必须在使用该方法前读的绑定技能 |
|---|---|
| 符号求解、精确代数、解析关系 | sympy |
| 回归、统计模型、时间序列 | statsmodels |
| 分类、预测、聚类、降维与管线 | scikit-learn |
| 层级贝叶斯及后验预测 | pymc |
| 多目标、进化与复杂黑箱优化 | pymoo |
| 路径、流、网络结构 | networkx |
| 排队、产线、物流离散事件仿真 | simpy |
| 大表批量变换 | polars |
| 空间连接、投影、地理运算 | geopandas |
| 用户指定 MATLAB/Octave 工程 | matlab，先检查真实运行时 |
| 代码或数值异常 | systematic-debugging |
| 可重复的软件函数与缺陷修复 | test-driven-development |

线性/整数规划、积分和数值 ODE 若无专门绑定技能，用问题定义与官方求解库文档工作；先建立可验证基线，不因为已有 pymoo 就用遗传算法替代所有优化。

## 执行与证据

监督学习使用`packet solver --pipeline ml-data`并读workflows/ml-data.md。先核实data的语义泄漏审查与划分证据，
再写ColumnTransformer＋Pipeline；在每个训练折内部拟合填充、缩放、编码、筛特征与重采样。
记录折内fit样本ID/统计量、验证与测试只transform的证据；测试集不参与调参和阈值选择。
结构审查退出0不等于主控已经批准实际训练，也不证明不存在目标代理或未来信息。

检查 Python 位数、包版本和实际导入能力；缺库就报告，并与主控按本题需求配置，不能把上游版本要求当成本机已具备。保存入口、参数、环境、种子、输入哈希、退出码、日志与输出文件。

优化结果重新计算原始约束残差、目标和可行性，区分当前最好、局部最优、全局最优证明及最优间隙。拟合与预测保留独立验证集。随机仿真报告精度与样本量依据。

交付可一键重现的代码入口、结果 JSON/CSV、运行日志和 result.json。程序跑通只证明执行成功，模型有效性由独立验证员检查。不要修改验证员产物或共享论文主文件。
# 求解后立即阻断失败

凡使用带成功状态的数值求解器，取得返回值后、索引状态数组或写附件之前立即调用 `tools/quality_gates.py` 中的 `guard_solution` 等价检查：成功标志、所需终止事件、数组有限性和物理/约束条件。严格达标整数秒的短区间继续积分也同样检查；不得只检查长区间。记录 `solver-records.json` 的输入与代码哈希。长计算保存可恢复状态，恢复时先核对依赖哈希；导出大表前估算行列规模，百万单元格以上采用 `tools/artifact_pipeline.py export` 的流式写入。

SciPy 的严格阈值续积分优先使用 `continue_to_strict_second` 包装，必须传入浓度行索引、阈值与目标整数秒；它会在暴露积分结果前检查 `success`、到达目标时间、所有状态有限且最大浓度严格小于阈值。事件主积分还需先经 `guard_solution(require_event=True)`，不能由续积分成功倒推终止事件已触发。

## 正式候选执行

竞赛正式任务以 `--research-plan` 复算冻结协议；按共同候选和比较 ID 执行并留回执。对照执行前核对测量算子、校准及预处理、背景与干扰参数、正则化、约束、目标、划分和预算。低层 runner 的回执记录一次执行；正式就绪还需结合所有回执、结果索引及独立审查。试跑、失败和重跑累计入账，协议或文件版本变化也保留已发生的开销。

多起点拟合逐次保留终止原因、训练目标、参数和触界状态。周期参数的坐标端点可能截断下降方向，使求解器返回成功却未在周期域达到局部最优。可在预算内用等价周期坐标把原解移到区间内部，仅用原训练数据检查；继续未收敛起点时，同时记录坐标和迭代预算的变化。未收敛终点的有限训练损失若低于入选成功解，标出该分支及损失，仍按冻结规则排除该终点；任何后验复算单列并累计入账。

Record the construction and conditions of any reported range, including fixed quantities and identifiability. Do not label scenario perturbations or near-equal-fit sets as confidence intervals without a justified interval method and supporting evidence for the same estimator and sampling assumptions.
