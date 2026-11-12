# Evidence-driven Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将有效的研究对照、参考论文核读和最终页面复查纳入可测试的主系统，同时按实际用途筛选技能。

**Architecture:** 新增comparison_study和revision_review两个聚焦检查器，沿用现有错误列表与hash绑定模式。交付schema_version=4明确启用新约束，历史v3不静默改变含义。提示词负责解释、判断和试验设计，程序负责检查证据身份与完整性。

**Tech Stack:** Python 3.11+、unittest、JSON、现有PyMuPDF、Git；图形继续使用真实MATLAB或现有科学绘图工具。

**Spec:** `docs/superpowers/specs/2026-11-12-evidence-driven-upgrade-design.md`

## Global Constraints

- Python 3.11+；新检查器核心只用标准库，PDF提取复用现有PyMuPDF。
- 新交付bundle使用schema_version=4，v1/v2/v3仍可显式历史检查；不得把历史运行追认为新协议通过。
- 机器通过只表示结构、身份和引用绑定通过，不认证数学真实性或人工审核。
- 不读取封存目录；私有题目/PDF不上传GitHub。
- 保留唯一根README、先大纲后写作、shuorenhua、实际MATLAB绘图及独立审阅。
- 本地实施与回归已记录，合成案例与页面的独立复核、GitHub 发布与远端提交核验待完成。

## Review Focus

- A/B/C中非实验型结论：明确不适用且经独审应可通过，不能强造实验（Task 1）。
- 两因素同时改变却宣称单因素：结构检查必须拒绝；联合干预须保留混杂（Task 1）。
- 页面移动、图为栅格或空白具有合理原因：不能靠文字差分冒充看图（Task 2）。
- 新PDF沿用旧签名，或删除新协议字段降级：必须拒绝（Task 2/3）。
- 技能已下载但依赖不可用：必须保留未执行状态，不得宣称已部署可用（Task 4）。

---

### Task 1: 对照研究契约

**Files:** Create `tools/comparison_study.py`, `tests/test_comparison_study.py`; Modify `templates/comparison-study.json`.

**Interfaces:**
- Consumes: root目录、study对象、现有claim-ledger对象。
- Produces: `check_comparison_study(root: Path, study: dict, ledger: dict) -> dict`，返回`passed/errors/semantic_truth_certified=False`；`review_digest(study: dict) -> str`排除review字段。
- Schema v1字段：`schema_version`, `status`, `claim_ids`, `question_ids`, `hypothesis`, `competing_explanation`, `baseline`, `intervention`, `observable`, `comparison_basis`, `falsifier`, `evidence`, `observed_result`, `supported_interpretation`, `unresolved_confounders`, `review`；增加`study_type`（single_factor/joint_intervention/observational/not_applicable）及`reason`。
- baseline/intervention.configuration采用平坦JSON标量字典，差异键必须等于changed_factors；fixed_factors必须确实一致。evidence为path/sha256记录；review绑定内容与ledger摘要，reviewer不得等于新增author。

- [x] 编写合格对照fixture；测试名称及断言：`test_single_factor_passes` passed=True；`test_hidden_second_change_fails`、`test_stale_evidence_fails`、`test_unknown_claim_fails`、`test_path_escape_fails` passed=False。
- [x] 增加`test_joint_intervention_preserves_confounders`（联合干预必须填写解释范围）、`test_reviewed_not_applicable_passes`（reason与独审齐全通过；缺任一失败）、`test_nonfinite_configuration_fails`（NaN/Infinity失败）。
- [x] 运行 `python -m unittest discover -s tests -p test_comparison_study.py -v`，确认因模块缺失失败。
- [x] 实现上述接口；异常返回明确失败；不执行证据文件。将模板升级成待填v1，禁止模板直接通过。
- [x] 重跑同一测试命令，全部PASS；提交 `feat: validate controlled comparison evidence`。

### Task 2: 修改前后与原页复核

**Files:** Create `tools/revision_review.py`, `templates/revision-review.json`, `tests/test_revision_review.py`; Modify `docs/revision-learning.md`.

**Interfaces:**
- Produces `check_revision_review(root: Path, spec: dict, ledger: dict, paper: str) -> dict`，返回passed/errors/semantic_quality_certified=False。
- spec v1：mode为revision或first_draft；before为path/sha256或null，after为path/sha256；items包含id、claim_ids、dimension（derivation/mechanism/writing/layout）、before_pages、after_pages、finding、action、remaining_gap、status（fixed/bounded/pending）。sources包含url、local_path、sha256、read_pages、observed_pattern、adopt_or_reject_reason。
- review包含reviewer、author、status、content_sha256、ledger_sha256、pdf_sha256、viewed_pages、item_reviews；正文页范围由显式body_pages给出，不猜参考文献边界。
- 每个after_page须落在实际PDF且在viewed_pages中；fixed/bounded均须独审逐项说明；pending使交付失败。first_draft允许before=null，禁止虚构修改前改善。

- [x] 用fitz生成两份两页合成PDF；加入`test_bound_revision_passes`、`test_first_draft_no_fake_baseline`、`test_new_pdf_old_review_fails`、`test_unviewed_changed_page_fails`、`test_page_mapping_out_of_range_fails`、`test_pending_finding_fails`。
- [x] 运行 `python -m unittest discover -s tests -p test_revision_review.py -v`，确认RED。
- [x] 实现接口和模板；只检查实际页数/文件/hash/记录，不自动宣称看过图。写入通用复核规则：局部与总体指标配对、参考来源也可有错误、先核口径再比较算法、排版回流后重看受影响页。
- [x] 增加`test_reviewed_legitimate_whitespace_passes`，避免把合理留白误判；全部PASS后提交 `feat: bind revision findings to final pages`。

### Task 3: 接入交付与角色流程

**Files:** Modify `tools/quality_gates.py`, `templates/delivery-gates.json`, `workflows/competition.md`, `system/controller.md`, `agents/modeler.md`, `agents/verifier.md`, `agents/writer.md`, `agents/abstract_editor.md`, `agents/visual_reviewer.md`, `docs/quality-gates.md`; Create `tests/test_delivery_v4.py`.

**Interfaces:**
- bundle v4增加`comparison_studies`（JSON文件路径数组）、`revision_review`（单路径），复用Task 1/2接口；每个critical claim须被至少一项合格study覆盖，允许经审阅not_applicable。
- `check_delivery_bundle(root, bundle, allow_legacy=False)`与CLI新提交接受v4；历史v1/v2/v3仅显式allow_legacy，profile必须标为historical，不返回新版认证。

- [x] 新fixture覆盖`test_v4_missing_study_fails`、`test_missing_critical_coverage_fails`、`test_v3_requires_explicit_legacy`、`test_v4_removing_fields_cannot_downgrade`、`test_first_draft_v4_passes_new_gates`；既有官方人工待审状态不得被修改。
- [x] 运行 `python -m unittest discover -s tests -p test_delivery_v4.py -v`，确认RED。
- [x] 按上述接口接入，不将通用研究判断塞进数值字符串比对。更新角色交接：modeler给竞争解释和可失败试验，verifier核对控制变量，writer落实证据，摘要主编按题问选材，visual_reviewer记录实际页面。
- [x] 全部新增测试PASS，并更新旧版测试中对新提交/历史检查的明确预期；提交 `feat: require evidence comparisons for new deliveries`。

### Task 4: 技能候选验收与分派清理

**Files:** Modify `docs/skill-assignment.md`, `docs/skill-catalog.md`, `system/skill-protocol.md`, `README.md`; if accepted modify `registry/skills.json`, `registry/agents.json`, `registry/file-lock.json`, `references/source-lock.json`, add `skills/scientific/venue-templates/`; Create `docs/skill-evaluation-2026-11-12.md`.

**Interfaces:** 不改mm.packet接口；沿用注册表字段和文件锁。每项候选记录来源、日期、安装量/星数的观察范围、固定提交、许可证、依赖、触发角色、smoke命令/退出码、adopt/reject/defer。

- [x] 阅读候选完整目录和辅助脚本，固定提交；优先核验venue-templates的PDF检查与当前规则记录是否相对现有模块有实际增益。无增益可reject，不强凑技能数。
- [x] 在私有临时目录运行小型PDF用例，缺失Poppler/LaTeX时记录not_run，不自动安装全部依赖。其期刊骨架不得替代国赛官方规范。
- [x] 仅验收通过后完整本地封装，分给research/outliner/visual_reviewer按需调用，默认技能列表保持精简；如拒绝则保留现有技能，写明理由。
- [x] 根据真实registry统一角色/技能数量；保留shuorenhua、实验设计、批判性思维、MATLAB现有路由。执行 `python tools/mm.py validate` 与 `python -m unittest discover -s tests -p test_runtime.py -v`，要求通过。
- [x] 提交 `chore: audit skill routing and candidate readiness`。

### Task 5: 整体回归与发布

**Files:** Create `docs/evidence-upgrade-validation.md`; Modify本计划checkbox状态；不复制私有论文或输入到仓库。

- [x] 执行 `python -m unittest discover -s tests -v` 和 `python tools/mm.py validate`，保存实际结果，失败先修再提交。
- [ ] 独立审阅三个公开合成案例：单因素数值模型、分组预测、约束优化；各有合格和混杂/过期反例，不把test005数值放进新测试。生成两页PDF并实际开图核查修订记录的可用性。
- [x] 对已有test005修订只读检查，结果记录为历史v3，不伪造v4证据。必要命令与输入路径只留本地记录，公开报告只留脱敏结论。
- [x] 比较计划前后的缺陷拦截结果和实际运行成本；未做真实整题受控试验则不宣称总体质量或token改进。
- [ ] 复核diff、许可证、唯一根README、无题目特例及私有文件后提交；按既有授权同步GitHub并核对远端提交。网络失败则明确本地/远端状态。

## Self-review

需求覆盖：四项设计能力均有任务；五类Review Focus均分配测试或候选运行验收。Task 1/2接口在Task 3复用，核心代码不依赖新增技能。协议升级有明确历史通道。已把“自动证明语义质量”和“页数越多越好”排除。执行前应读取spec和本计划，确认范围后再开始生产代码修改。
