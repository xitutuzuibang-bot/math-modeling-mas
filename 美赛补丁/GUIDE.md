# 美赛补丁使用指南

本补丁以 2026 年秋季赛规则组织英文训练稿，复用数学建模多智能体系统的角色、技能、研究流程及独立审查。按适用赛事规则完成模型和论文后，训练稿供团队阅读和修订。正式参赛的核心建模和求解由队员独立完成。

## 安装

使用 Python 3.11 或更新版本和 Git。先读 [美赛补丁入口](../美赛补丁guide.md)，再回到上一级同时包含 `主系统/` 和 `美赛补丁/` 的工作区根运行以下命令。基础检出保持清洁。

```powershell
$baseRoot = (Resolve-Path './主系统').Path
$patchRoot = (Resolve-Path './美赛补丁').Path
python -m pip install -r "$baseRoot/requirements-quality.txt"
```

先按 [官方规则原件导入说明](requirements/sources/SOURCE-SETUP.md) 准备五份冻结的赛事材料。编译英文模板需要 XeLaTeX 和系统中的 Times New Roman。再读基础系统的 `README.md`、`system/controller.md` 和 `workflows/competition.md`，然后读本补丁的 [差异说明](workflows/shuwei-overlay.md)。

## 初始化训练

新运行处于入题阶段。运行放在工作区的 `测试封存/`，仓库发行版已忽略该目录。将 `my-training` 改成这次训练的名称。

```powershell
$runRoot = Join-Path (Split-Path -Parent $patchRoot) '测试封存/美赛补丁/runs/my-training'
python -B "$patchRoot/tools/shuwei.py" init --base $baseRoot --run-root $runRoot
```

把官方题面和附件放入该运行的 `inputs`，登记实际来源和哈希。在 `inputs/research-context.json` 写入 `{"task_phase":"exploratory"}`，然后生成基础研究角色任务包。

```powershell
python -B "$patchRoot/tools/shuwei.py" packet research --base $baseRoot --run-root $runRoot --input inputs/problem.pdf --output drafts/intake-01 --context-json "$runRoot/inputs/research-context.json"
```

主控读取任务包后用宿主工具分派角色，按原流程冻结研究协议、真实回执、独立验证及写作清单。盲解阶段的参考材料限官方题面、附件、适用规则与通用方法。正式 solver、outliner、auditor 的上下文分别需要 `research_plan`、`writing_manifest`、`audit_ready`；auditor 同时绑定运行内的技能快照锁。宿主调度和计时要求见 [宿主模型配置](config/host-model-policy.json) 与 [差异说明](workflows/shuwei-overlay.md)。

团队可以在冻结盲解稿与证据后明确授权外部对照。对照需记录来源身份、版本和适用范围，证据单独保留。对照结论用于决定后续修订，盲解快照保留原时间与来源。每道题按本题证据选择模型、参数、论文结构和图表。

## 编译和检查

把 [英文模板](templates/shuwei-paper.tex) 的副本放在运行目录。大纲、正文、摘要和复核角色可按 [差异说明](workflows/shuwei-overlay.md) 选择写作与版面建议，图件按 [图表指南](docs/figure-guidelines.md) 编排。两份材料通过原任务包传递，适用赛事规则以已核验原件和 profile 为准。源文件、编译输出及日志均留在该次运行。由独立审查人员检查最终 PDF、数值和图件。

在原写作和审查流程中，可按[论证深度复核](workflows/shuwei-overlay.md#论证深度复核)对最终稿的核心主张回查题意条件、关键推理、实际验证与解释范围。任务包引用已绑定的差异说明，供大纲、写作和审阅角色使用。

逐问复核时，把题意要求、设计量、实际实现和输出串起来；影响答案的定义歧义先回查原始材料和可判别情形，比较前统一基线、单位、条件和预算，检查信息可得性及多问接口。原角色按主张选择有关提问，区分数值复算、模型依据、改进与最优性、固定决策重放与重新决策的证据范围，并使摘要和结论的强度与证据条件相符。具体做法见同节的通用建议，不增设固定检查配额。历史优秀论文的具体方法和结果只用于获授权的外部复盘，对照报告不加入盲解任务包。

新运行的英文成稿沿用主系统 `style_editor`。该角色完成原角色材料后，必须读取任务包绑定的[英文学术表达技能](skills/english-academic-style/SKILL.md)，润色标题、Summary、正文和最终图注，并在原 `style-pass.json` 中记录实际读取和保真核对。清理模板化表达、机械转折和夸张措辞时，保留必要推导、验证与失败证据、结论强度和适用边界。验收看英文是否自然准确、论证是否完整。

```powershell
python -B "$patchRoot/tools/shuwei.py" format --run-root $runRoot --spec evidence/official-format.json --output evidence/format-review-01.json
python -B "$patchRoot/tools/shuwei.py" review --base $baseRoot --run-root $runRoot --manifest evidence/delivery-gates.json --output evidence/first-draft-review-01.json
```

`format` 的退出码 0、1、2 分别表示范围内通过、失败、仍有待核验项。`review` 的退出码 0 表示训练初稿具备团队阅读条件。报告文件独占创建，重跑请更换输出名。正式申请、签名、队员终审及提交依适用规则另行完成。

原版式 v3 证据继续绑定 PDF 哈希、页界与逐页审阅。数学字形和已放置图件标签须以 `shuwei_non_prose_spans` 逐项绑定。旧 `shuwei_figure_regions` 文件需重签并迁移。 [版式证据字段](docs/layout-evidence.md)

运行绑定基础版本、规则索引、profile、差异说明、图表指南和宿主配置。新运行另按内容哈希绑定英文学术表达技能。旧运行可保留原冻结版本，使用新指导时先在独立派生运行中复核并按原失效机制重新绑定。参见 [交接摘要](state/handoff.md) 与 [复用清单](docs/reuse-map.md)。

## 回归测试

在补丁目录设置 `$env:SHUWEI_BASE_ROOT = $baseRoot` 并运行 `python -B -m unittest discover -s tests -v`。格式测试用已安装的 Times New Roman 生成合成 PDF。Windows 默认探测系统 `Fonts`，其他安装位置可通过 `SHUWEI_TEST_TIMES_TTF` 指定。来源索引基础测试无需原件，完整原件哈希回归会在导入后运行。训练稿、图像、数据和支持包留在本地运行中。
