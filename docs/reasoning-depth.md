# 推理深度证据与评审

`tools/reasoning_depth.py` 的 `check_reasoning_depth(root, dossier, ledger)` 返回
`{"passed": bool, "errors": [...]}`。它检查证据可追溯性、核心结论覆盖、评审覆盖和新鲜度，
**不证明数学正确性，也不以篇幅、字段数量或模型数量评分推理深度**。
模板故意保持 pending，必须完成研究及真实语义评审才能通过。

## 档案结构（schema_version: 1）

`claims` 必须覆盖结论台账中所有 `critical: true` 的结论，不能重号或引用未知结论。
可以额外记录台账内的非核心结论；记录的每项结论均须完整接受评审。
每项含 `claim_id`、具体 `question`，以及以下证据记录：

- `assumptions`：假设及其适用域，为什么本题可采用。
- `derivation`：关键方程、步骤、推论及其可核验来源。
- `candidates`：候选对象数组，各含唯一 `id`、`roles`、`reasoning`、`evidence`。
  恰有一个 `selected`，必须存在 `baseline` 和不同于入选模型的 `rival`。
  比较后可以保留基线为入选模型；未入选的简单基线也可同时承担竞争模型角色。
  候选必须实质不同，不能靠改名字凑数，这一点由语义评审核实。
- `comparison`：相同数据、指标、预算或理论判据下的比较和选择理由。
  有新增机制时，应在证据中包括移除该机制的消融比较；语义评审确认是否需要及是否充分。
- `checks.identifiability`、`checks.sensitivity`、`checks.counterexample`：参数/结论是否可辨识，
  扰动是否改变结论，哪些反例会推翻它。各含 `status: performed | not_applicable`。
  不适用也必须有具体理由及证据，且评审人须审查适用性。
- `limitations`：未验证区域、失效条件及其对结论的影响。

除 `question`、候选角色及检查状态外，每个证据记录均含非空 `reasoning` 和非空 `evidence` 数组：

```json
{"path": "evidence/derivation.md", "sha256": "实际文件的 SHA-256", "excerpt": "文件中实际出现的原文片段"}
```

路径必须解析到运行根目录内部的非空文件；SHA-256 必须与磁盘内容一致；片段必须出现在文件中。
此版本接受 UTF-8 文本证据（Markdown、CSV、JSON、代码等），不直接读取二进制 PDF/图片。
对于图形或二进制结果，请保存可审核的文本计算结果/导出记录，同时在记录中标明原件来源。
文件存在或引用匹配不能自动判定证据相关性；评审人须打开文件核实，不得只看摘录。

## 语义评审与防陈旧绑定

`semantic_review` 含 `status: accepted`、实名或可追踪代理标识 `reviewer`、
`reviewer_kind: human | agent`、带时区 ISO 8601 `reviewed_at`、`content_sha256` 和 `claims`。
代理评审必须如实记录为 agent；门禁不认证身份，也不将代理评审冒充人工认证。

逐结论评审必须与档案的 claim ID 集合一致；每项含 `decision: accepted`、具体 `rationale`，
以及完整的 `sections`：

```json
["question", "assumptions", "derivation", "candidates", "comparison", "identifiability", "sensitivity", "counterexample", "limitations"]
```

评审人要判断推导是否成立、假设是否符合题意、候选是否实质不同、比较是否公平、检查是否真能反驳结论，
并核实不适用声明。填满字段或通用赞许文字不构成语义评审。自动门禁无法识别一切空泛或虚假评审，
因此通过结果仅表示满足审计协议，仍须对审查结论负责。

完成审查后用 `review_digest(dossier, ledger)` 生成 `content_sha256`。
算法为：将去掉顶层 `semantic_review` 的完整 dossier 与完整 ledger 组成对象，
用 `json.dumps(..., sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)`
编码为 UTF-8 后计算 SHA-256。证据声明的哈希也在该绑定内，并额外与磁盘逐一比对。
因此结论、假设、方法、证据、台账任一内容改变均须重新评审；不能只重新算哈希冒充评审。

## 验证

`python -m unittest discover -s tests -p test_reasoning_depth.py`

测试含三点线性拟合的正例，及缺失/重复/未知结论、过期档案/台账/证据、待审状态、空证据、
伪造摘录、不充分的不适用声明、候选缺失、逐项评审遗漏、越界路径和畸形输入。

## 实际执行顺序与停止条件

研究记录保存面向读者的论证、推导和实验结果，不要求公开代理内部思考过程。

1. 建模前：每问写清求什么、由什么观测决定、哪些量无法识别；列一个可靠基线和一个最可能改变答案的竞争解释。优先用量纲、极限、小规模算例排除明显错误。
2. 求解前：把最脆弱的一步改写成可失败的检验。预先写出比较条件、指标、阈值或理论判据，避免看见结果后再挑有利标准。区分建模误差、参数不确定性和数值误差；只提高网格精度不能消除前两者。
3. 求解后：验证者从原始要求和证据重建关键结论，指出最强反对理由；modeler用新证据回应，或收缩结论。需要时做一次针对性对照，不以重复辩论代替计算。
4. 合稿前：auditor明确哪些异议已解决、哪些仅披露为局限、哪些阻止结论进入摘要。审核支持的是具体结论及适用域，不是笼统给整个模型打高分。

停止条件是题问已覆盖、主要竞争解释已处理、关键检验已执行、剩余不确定性不会支撑更强措辞。
若预算用尽仍有关键异议，维持pending并报告缺口；不能靠增加agent数量、反复重写或补签审核制造通过。
没有实质收益的新机制应删除，基线可以成为最终方案。对于确定的理论小问，竞争对象可以是另一条证明路线或错误猜想，
而非强行训练第二个复杂模型；适用性及证据仍由审核者核实。
