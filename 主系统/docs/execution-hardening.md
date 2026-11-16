# 证据复算、阶段推进与数据关系

## 验证证据

新版v2交付的核心验证不能只填passed。numeric_comparison证据附逐行observed/reference CSV、文件哈希、实际输入和验证代码哈希、预先选择的atol/rtol；门槛重新计算每行 `abs(observed-reference) <= atol + rtol*abs(reference)`，拒绝空表、非有限值和过期文件。不同量纲应分开比较，容差由模型和尺度决定，不照抄模板。方法独立性依然需审查，数值符合不能证明代码独立或机理真实。

纯解析证明用kind=analytic_review，保存证明文件及哈希、真实human_review的status/reviewer/notes；不能编造人类审阅。该分支不伪装为机器证明。新的证据约束使早先缺少比较证据的v2包需要补审，不回填旧运行记录。

## 阶段转换与失效传播

`tools/run_control.py` 提供显式相邻阶段转换，拒绝跨阶段、错误门槛和过期证据；重新运行门槛，不信任传入passed。stage依次为intake/formulation/baseline/solving/verification/writing/audit/delivery。其是受约束的状态更新入口，不能阻止人在工具之外手改JSON；主控必须使用该入口，审计检查history。

`compare --root <运行根> --path evidence/comparison.csv --atol ... --rtol ...` 返回带输入哈希的numeric门槛，用于进入solving或verification。其他门槛用JSON `{kind,path,sha256}`：requirements进入formulation、assumptions进入baseline、writing进入writing、delivery进入audit/delivery。writing清单含claims/results路径和verifications记录；delivery指向v2交付总表。`transition --root ... --path state.json --gate gate.json --next-stage ...` 输出新状态，主控保存并保留history。该最小状态机未取代论文细分角色的全部交接规则。

`invalidate --root ... --path state.json --changed raw-data` 对artifacts中 `{id,dependencies,status}` 做传递失效，覆盖数据→模型→图→正文→摘要。依赖需实际登记，未列出的隐含依赖仍需审计发现。

## 大数据ML入口

ml_data审查现逐行扫描CSV或读取已验证的Parquet分片目录；ids/groups/feature fingerprints存SQLite，时间只保留各集合边界。data_path可指定big_data产出的目录，mm.py的solver任务入口沿用同一审查而拒绝失败数据。保留原来的iid/group/time、类别支持和特征可用性声明检查。分类标签单集合超过20000会停止，要求审查任务设计；结构通过仍不等于字段来源和折内拟合已经核实。原始目录需可创建审查临时空间，并有足够磁盘。

## 连接、时间与方案稳定性

`data_relations.join_audit` 用磁盘计数，声明one_to_one/many_to_one/one_to_many，检查两侧键重复与缺失，给出内连接预计行数和未匹配行数；拒绝默认many_to_many。未匹配行是否允许须依据问题决定，工具不会自动删除。

`causal_times(feature_available_at,prediction_at,label_start)` 要求带时区时间，核对特征实际可用时点不晚于预测、标签开始不早于预测；必须给真正发布时间，不能用测量时间代替。它不自动生成因果滚动窗口。

`scenario_stability` 输入(情景,方案,成本)，要求完整矩阵，计算各情景最优方案、共同最优和最小最大后悔值；情景范围和参数取值需有依据。该工具传播已计算情景的排序影响，不是通用概率不确定性求解器。

## 真实演练和未覆盖范围

测试注入磁盘分片写入失败，确认manifest保持incomplete且能恢复为相同行数；尚未完成操作系统硬内存限制、真实断电或百GB压测。小预算对照保存在benchmarks/comparison-small，工具调用预算两组均为3次，单任务、非盲审、未执行数值；不支持多智能体胜出的结论。
