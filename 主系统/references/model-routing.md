# 按数学结构选择技能

题号不是模型类别。先读题面、确定对象和约束，再选择技能。技能库的边界并不限制可用数学方法。

| 数学结构 | 首选检查与基线 | 可调用技能 |
|---|---|---|
| 几何、运动、机理、守恒 | 坐标系、单位、极限、解析关系、初边值 | uncertainty-and-units、sympy；数值 ODE/积分按官方 SciPy 文档选择 |
| 资源分配、生产、路径、调度 | 枚举/LP/MILP/DP、可行性、下界或最优间隙 | networkx；仅在结构需要时用 pymoo；一般规划参考官方求解器接口 |
| 多目标、黑箱或复杂非凸 | 简单基线、约束残差、Pareto近似、预算和重复 | pymoo、experimental-design、uncertainty-and-units |
| 观测数据、比较、参数估计 | 抽样单位、缺失机制、混杂、残差、区间 | EDA、statistical-analysis、statsmodels、pymc |
| 预测与分类 | 时间/组切分、泄漏、简单预测基线、外部泛化 | scikit-learn、statsmodels、shap；解释不等于因果 |
| 排队、库存、产线、事件过程 | 可手算小例、稳态条件、预热、重复与误差 | simpy、statistical-analysis、experimental-design |
| 空间数据、区域与距离 | CRS、投影、边界、空间泄漏 | geopandas、networkx、uncertainty-and-units |

若现有技能没有覆盖所需的精确求解法，求解员可依据官方库文档实现，而不是强行调用不合适的已有技能。明确区分“没有专门技能”与“没有计算能力”。

官方技术入口（需要精确接口时重新核实版本）：

- SciPy 优化：https://docs.scipy.org/doc/scipy/reference/optimize.html
- SciPy 积分与 ODE：https://docs.scipy.org/doc/scipy/reference/integrate.html
- OR-Tools：https://developers.google.com/optimization
- CVXPY：https://www.cvxpy.org/
