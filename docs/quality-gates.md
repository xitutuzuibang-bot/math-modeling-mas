# 竞赛题意、计算与交付的可执行门槛

本页适用于新的单题运行。一个项目从 `templates/` 复制六份 JSON 到自己的 `evidence/`，只用项目内的原题、输入、结果路径；不能把 test003 的时间终点或题号套到下一题。质量检查工具需要 Python 3.11+，读写 XLSX/PDF 需要 `requirements-quality.txt` 中的 openpyxl/pypdf。流式导出使用 openpyxl，不依赖本机 `node_modules` 软链接。

## 1. 先立题意契约，再求解

research 从原题建立 `requirements.json`。记录原题哈希、问题总数、逐问原文位置、数量、时间覆盖与步长、空间采样、论文表格标题、附件及工作表、四位精度；题目含糊时在 `interpretations` 引用原文并写明决定。`source_question_pattern` 可从 PDF 提取题号，与清单的题号集合对比。modeler 和另一名审阅者人工复核清单与原题一致；自动检查只能证明**声明的要求**被实际交付，不能保证人没有漏摘非结构化原文。

求解前运行 `python tools/quality_gates.py requirements-plan runs/<项目>/evidence/requirements.json --root runs/<项目>`，此时附件可以不存在。若终点要由阈值求出，在时间规范写 `stop_policy`，求解后再填数值 `stop`。交付前运行 `python tools/quality_gates.py requirements runs/<项目>/evidence/requirements.json --root runs/<项目>` 全量读取附件的行、时间网格、空间表头、工作表和数值小数位；论文各表需在 `table_checks` 指定标题、必有时间行和最低数值单元数量，避免正文仅提到表名就误判存在。PDF文本提取仍不能证明每个表格单元值正确，数值合稿另由结果索引核对。要求有变化，重算关联产物；不能用旧附件继续交付。test003 的事后重建清单见 `benchmarks/test003-requirements.json`，其中第二问明确区分论文前 3 小时与附件全程。

## 2. 假设风险先于精细计算

`assumptions.json` 中每条说明依据、影响结果、风险、低成本对照和是否需用户决策。高风险项的 `probe` 填同单位的 `model_delta` 与 `numerical_error`；`quality_gates.py assumptions` 会指出哪一类误差较大。仅列模型局限或仅做网格收敛不能通过高风险假设门槛。若缺潜热参数等，先记录缺口并维持待完成，不编造影响百分比。

## 3. 失败即停止

solver 对每段积分（包括终点整秒短积分）返回后立刻调用 `guard_solution`，检查 `success`、必要事件是否真的终止、终点、有限状态和约束。阈值整数秒续积分可直接调用 `continue_to_strict_second`，内部检查求解成功、准确走到目标秒和未舍入全域最大值严格低于阈值，失败时抛异常，不能继续写带 passed 状态的结果。`solver-records.json` 保存每个计算的状态和输入/代码哈希；最终门槛再核对哈希。verifier 将证据分为 `same_implementation`、`independent_method`、`external_principle`。重跑主 `rhs` 即使由另一个 agent 执行，也只能记第一层；核心结论至少有独立方法或外部原理检查。

## 4. 大表、合稿、恢复

`python tools/artifact_pipeline.py estimate <行数> <列数> <工作表数>` 先估算单元格量；Excel 单张工作表超过 1,048,575 行或 16,384 列时拒绝。`python tools/artifact_pipeline.py export --sheet 温度=temperature.csv --sheet 水分浓度=moisture.csv --output result2.xlsx` 从 CSV 流式写入，输出前先写临时文件再原子替换；实际 XLSX 仍须接受 requirements 门槛。百万单元格以上优先流式路线。

长计算可由 Python 代码调用 `save_checkpoint(path, state, dependencies)` 和 `load_checkpoint(path)`；状态需可 JSON 序列化，依赖列表至少含原题、输入数据和求解代码，任一哈希变化会拒绝恢复。对于大型矩阵，任务可另存压缩数值阵列并把阵列文件也列为依赖；这里不声称已有通用 PDE 求解器断点重启。

`result-index.json` 为论文、图注和附件数值的统一索引。源文字用 `{{claim:C1:stop}}` 占位符，经 `artifact_pipeline.py render <结果索引> <源文字> --root <运行目录> --output <成稿片段>` 才合稿。若输入或附件哈希变化，渲染失败。`artifact_pipeline.py stale <结果索引> --root <运行目录>` 列出需重算的结论、文件、论文位置和图。索引必须如实列出依赖；未列出的隐含依赖无法自动发现。

## 5. 版本和最终交付

开始运行时执行 `python tools/quality_gates.py provenance --run-root runs/<项目> --input runs/<项目>/inputs/<原题文件> --output runs/<项目>/evidence/run-provenance.json`，记录系统 Git 提交、技能锁摘要、环境与相对路径题目哈希。系统后续更新不能回填成早先运行的版本。最终运行 `quality_gates.py delivery runs/<项目>/evidence/delivery-gates.json --root runs/<项目>`；它还交叉核对题目来源、要求清单、结果索引和核心验证结论，全部子门槛通过才可称程序交付检查通过。它不替代模型真实性、实验测量、人工审稿或同预算单智能体对照。

test003 是一次完整交付演练，回溯评价见 `benchmarks/test003-retrospective.json`。它证明本轮新增题意门槛可核对现有交付，不证明新门槛在当时已提前阻断错误。
从已有 `summary.json` 提取的[假设影响对照](../benchmarks/test003-assumption-impact.json)将 N=160 扰动与同网格基线相减，再与 N=160/320 的终点差比较。既有环境平台、扩散系数和收缩插值扰动的影响大于该网格差，但这些人为扰动不是实测不确定性；潜热、端面和传质边界映射仍缺配对模型。旧交付包保存原脚本哈希，不用新检查器冒充当时已执行的检查。
