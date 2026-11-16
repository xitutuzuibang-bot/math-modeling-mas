# 数维杯秋季赛训练补丁

本补丁以 2026 年秋季赛规则组织英文训练稿，复用数学建模多智能体系统的角色、技能、研究流程及独立审查。按适用赛事规则完成模型和论文后，训练稿供团队阅读和修订。正式参赛的核心建模和求解由队员独立完成。

## 安装

使用 Python 3.11 或更新版本和 Git。在同一工作目录下分别检出基础系统和补丁发行分支。基础系统固定在下方提交，保持工作树清洁。补丁、训练输入和输出都在基础检出目录外。

```powershell
$repo = 'https://github.com/xitutuzuibang-bot/math-modeling-mas.git'
git clone $repo modeling-base
git -C modeling-base switch --detach f98e36cf40d194c49c636689bb75234f2fc19424
git clone --branch feat/shuwei-2026-autumn $repo modeling-overlays
$baseRoot = (Resolve-Path modeling-base).Path
$patchRoot = (Resolve-Path modeling-overlays/overlays/shuwei-2026-autumn).Path
python -m pip install -r "$baseRoot/requirements-quality.txt"
```

先按 [官方规则原件导入说明](requirements/sources/SOURCE-SETUP.md) 准备五份冻结的赛事材料。编译英文模板需要 XeLaTeX 和系统中的 Times New Roman。再读基础系统的 `README.md`、`system/controller.md` 和 `workflows/competition.md`，然后读本补丁的 [差异说明](workflows/shuwei-overlay.md)。

## 初始化训练

新运行处于入题阶段。以下路径按发布目录布局生成，位于 `modeling-overlays/overlays/测试封存/`，Git 会忽略该运行区。将 `my-training` 改成这次训练的名称。

```powershell
$runRoot = Join-Path (Split-Path -Parent $patchRoot) '测试封存/shuwei-2026-autumn/runs/my-training'
python -B "$patchRoot/tools/shuwei.py" init --base $baseRoot --run-root $runRoot
```

把官方题面和附件放入该运行的 `inputs`，登记实际来源和哈希。在 `inputs/research-context.json` 写入 `{"task_phase":"exploratory"}`，然后生成基础研究角色任务包。

```powershell
python -B "$patchRoot/tools/shuwei.py" packet research --base $baseRoot --run-root $runRoot --input inputs/problem.pdf --output drafts/intake-01 --context-json "$runRoot/inputs/research-context.json"
```

主控读取任务包后用宿主工具分派角色，按原流程冻结研究协议、真实回执、独立验证及写作清单。盲解阶段的参考材料限官方题面、附件、适用规则与通用方法。正式 solver、outliner、auditor 的上下文分别需要 `research_plan`、`writing_manifest`、`audit_ready`；auditor 同时绑定运行内的技能快照锁。宿主调度和计时要求见 [宿主模型配置](config/host-model-policy.json) 与 [差异说明](workflows/shuwei-overlay.md)。

团队可以在冻结盲解稿与证据后明确授权外部对照。对照需记录来源身份、版本和适用范围，证据单独保留。对照结论用于决定后续修订，盲解快照保留原时间与来源。每道题按本题证据选择模型、参数、论文结构和图表。

## 编译和检查

把 [英文模板](templates/shuwei-paper.tex) 的副本放在运行目录，按 [图表指南](docs/figure-guidelines.md) 编排图文。源文件、编译输出及日志均留在该次运行。由独立审查人员检查最终 PDF、数值和图件。

```powershell
python -B "$patchRoot/tools/shuwei.py" format --run-root $runRoot --spec evidence/official-format.json --output evidence/format-review-01.json
python -B "$patchRoot/tools/shuwei.py" review --base $baseRoot --run-root $runRoot --manifest evidence/delivery-gates.json --output evidence/first-draft-review-01.json
```

`format` 的退出码 0、1、2 分别表示范围内通过、失败、仍有待核验项。`review` 的退出码 0 表示训练初稿具备团队阅读条件。报告文件独占创建，重跑请更换输出名。正式申请、签名、队员终审及提交依适用规则另行完成。

原版式 v3 证据继续绑定 PDF 哈希、页界与逐页审阅。数学字形和已放置图件标签须以 `shuwei_non_prose_spans` 逐项绑定。旧 `shuwei_figure_regions` 文件需重签并迁移。 [版式证据字段](docs/layout-evidence.md)

运行绑定基础版本、规则索引、profile、差异说明、图表指南和宿主配置。变更绑定前复核受影响证据并走原系统的失效机制。参见 [交接摘要](state/handoff.md) 与 [复用清单](docs/reuse-map.md)。

## 回归测试

在补丁目录设置 `$env:SHUWEI_BASE_ROOT = $baseRoot` 并运行 `python -B -m unittest discover -s tests -v`。格式测试用已安装的 Times New Roman 生成合成 PDF。Windows 默认探测系统 `Fonts`，其他安装位置可通过 `SHUWEI_TEST_TIMES_TTF` 指定。来源索引基础测试无需原件，完整原件哈希回归会在导入后运行。训练稿、图像、数据和支持包留在本地运行中。
