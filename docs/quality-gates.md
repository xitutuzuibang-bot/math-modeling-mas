# 竞赛题意、计算与交付的可执行门槛

本页适用于新的单题运行。一个项目从 `templates/` 复制题意、假设、验证、结果、格式、结论、创新、图表及交付 JSON 到自己的 `evidence/`，只用项目内的原题、输入、结果路径；不能把 test003 的时间终点或题号套到下一题。质量检查工具需要 Python 3.11+，读写 XLSX/PDF 需要 `requirements-quality.txt` 中的 openpyxl/pypdf/PyMuPDF。流式导出使用 openpyxl，不依赖本机 `node_modules` 软链接。

## 1. 先立题意契约，再求解

官方表格若使用日期、文本区间或分组标签，应以 [`row_keys` 类型序列](requirements-typed-rows.md) 校验真实单元格，而不是把日期或区间强转数字。期望序列来自题意及独立核验的源结果，不能自拷交付表；所有非键列均检查数值有效性，不能为通过门槛删掉时间覆盖或改坏官方布局。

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

开始运行时执行 `python tools/quality_gates.py provenance --run-root runs/<项目> --input runs/<项目>/inputs/<原题文件> --output runs/<项目>/evidence/run-provenance.json`，记录系统 Git 提交、技能锁摘要、环境与相对路径题目哈希。系统后续更新不能回填成早先运行的版本。最终运行 `python tools/check_delivery.py evidence/delivery-gates.json --root runs/<项目>`，复算题目来源、要求清单、结果索引、核心验证及全部交付子门槛。模型真实性、实验测量、人工审稿和同预算单智能体对照按实际完成情况登记。

test003 是一次完整交付演练，回溯评价见 `benchmarks/test003-retrospective.json`。它证明本轮新增题意门槛可核对现有交付，不证明新门槛在当时已提前阻断错误。
新版格式的[局部回溯探针](../benchmarks/test003-v2-probe.json)读取旧论文实际PDF：24页、A4、约1.06 MB，但32个文本块越过2.5厘米边距，右边界示例达533.2pt（A4右侧仅约62.1pt）。这是实际发现，不代表旧包已经执行完整v2检查；正式适用性与视觉复核仍须按当届规则判断。

## 6. 正式 v5 与历史格式

正式 v5 使用 `python tools/check_delivery.py evidence/delivery-gates.json --root <运行目录>`。在前代检查基础上，先从同一自查账本读取[已确认格式来源](source-bound-format.md)，再核对[研究协议与执行](research-protocol.md)、摘要 v3、版式 v2 和[审计报告依赖](self-audit-integration.md)。以下首页、纸型和边距细则描述历史配置，历史检查须显式传 `--allow-legacy`。

### 历史格式检查

新运行还从 `templates/` 复制 `official-format.json`、`claim-ledger.json`、`innovation-decision.json` 和 `figure-plan.json` 到 `evidence/`；本节需 PyMuPDF，已列入 `requirements-quality.txt`。交付总表必须使用 `schema_version: 4` 并保留这些路径；v1/v2/v3 仅允许显式历史检查，标记 historical-vN。

`official-format.json` 填适用年份、组委会网址，以及保存在本次运行 `inputs/` 的官方格式原件及SHA-256。工具检查实际PDF：首页摘要、无目录、A4、内容块2.5厘米边距、正文不超过30页、附录起页及支撑材料/代码声明、单文件20 MB上限、指定身份词在可提取文本和元数据中缺席；ZIP支持包同时检查大小、声明文件与附录清单。扫描页、图片内文字、页码视觉、实际代码运行和纸电一致性不能仅靠文本检查，因此 `human_review` 的页码、图片内身份、文本身份、支撑材料身份、纸电一致性和代码可运行性六项需真实审阅者与说明，或明确不适用原因；pending 会阻断正式交付。身份词表必须由队伍结合本队信息填写，空表不证明匿名。RAR 内容列为人工复核。

若PDF文本映射不可靠或首页无法提取“摘要”，自动文本项转为待人工复核：`human_review` 还须补 `abstract_and_no_toc`、`appendix_contents`、`identity_text`、`support_list`。核心数字也须在对应结论的 `manual_numeric_review` 中附审阅者、说明、当前PDF哈希、结果索引哈希和核对证据文件哈希。缺任一项即失败；这不是自动验证通过。

`claim-ledger.json` 为每个核心结论登记题问、假设、数据源、推导/算法、真实证据文件及哈希、反证条件、局限和论文位置。未验证的核心结论保持 pending，不得写入摘要作确定主张。数值结论另填 `paper_mentions`：PDF页码、abstract/body/conclusion等位置、`result-index.json` 的 `value_key`、单位、适用条件。`check_paper_numbers` 实际读取PDF，对比显示数值及附近单位/条件。它检查**登记过的**核心数字；审计员仍须查未登记的数字，不能把文本提取等同于全部语义核验。

`abstract_editor` 在正文和结果通过后独立制作 `abstract-brief.json`，要求每问覆盖、核心claim_id可追溯、结果/验证句有证据、摘要专用shuorenhua保真记录及逐句反证复核；最终句子必须出现在PDF第一页。PDF提取不可靠时须有人对当前PDF逐句核对，记录审阅者、说明及PDF哈希，pending继续阻断交付。两版候选与取舍理由保留在该角色任务目录供终审查阅。
每个核心结论的 `abstract_required` 必须明确真/假；仅被选为摘要重点的结论强制出现在首页，每问仍至少有一个带证据的结果句，避免把全文所有结论机械塞进单页摘要。

`innovation-decision.json` 要求通过的简单基线。selected 候选须有目标结论、具体变化、额外成本、对照前写下的成功标准、控制条件、消融方案、同指标对照文件及哈希；指标未改善时失败。“首次/首创”须有先前工作审查。允许零个selected候选，不设创新配额。`figure-plan.json` 的正文图写明确切问题、独立贡献、源数据哈希和验证；定量3D必须链接另一幅2D、切片或曲线图。图像语义、相似视角和视觉真实性仍由visual_reviewer实际开图判断。

单独的 `quality_gates.py official-format` 命令沿用历史格式检查。正式 PDF 的来源规则与确认摘要页从 v5 bundle 的 `official_format`、`layout_quality` 和 `abstract_brief` 子门读取。格式规则和用户参考论文分开处理；当届官网或赛区通知变更时更新规则快照和相应门槛，不沿用2026默认值。
从已有 `summary.json` 提取的[假设影响对照](../benchmarks/test003-assumption-impact.json)将 N=160 扰动与同网格基线相减，再与 N=160/320 的终点差比较。既有环境平台、扩散系数和收缩插值扰动的影响大于该网格差，但这些人为扰动不是实测不确定性；潜热、端面和传质边界映射仍缺配对模型。旧交付包保存原脚本哈希，不用新检查器冒充当时已执行的检查。

## 7. 历史 v4 对照与修订审阅

`comparison_studies` 是非空 JSON 路径数组，逐项由比较研究检查器核验；每个 `critical: true` 的结论都须由通过的研究覆盖。确无适用比较时，可提交有理由且经独立审阅的 `not_applicable`。`revision_review` 指向修订审阅 JSON，绑定结论台账与实际交付 PDF；首稿使用 `first_draft` 和 `before: null`。审阅记录实际查看的物理页及未解决问题。`--allow-legacy` 允许检查历史 v1–v4，各版本按各自要求复算。机器通过只说明结构、身份与引用绑定通过，不认证数学真实性或人工审核。
