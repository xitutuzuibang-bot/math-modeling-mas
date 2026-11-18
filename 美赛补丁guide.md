# 美赛补丁接手指南

`美赛补丁/` 当前提供**数维杯 2026 年秋季赛**英文训练适配。目录名沿用项目命名，当前支持范围为上述赛季。

1. **先接手主系统。** 按 [主系统接手指南](主系统guide.md) 读取协议、确认宿主能力并查看已有运行。补丁加载主系统的角色、技能、研究和审计流程。
2. **读取赛事差异。** 对照 [训练差异](美赛补丁/workflows/shuwei-overlay.md)、[赛季规则](美赛补丁/profiles/shuwei-2026-autumn.json) 与 [宿主模型配置](美赛补丁/config/host-model-policy.json)。按 [官方原件导入说明](美赛补丁/requirements/sources/SOURCE-SETUP.md) 准备全部五份冻结原件。导入前核对 SHA-256，缺少原件时保留来源门的失败并向组织方或团队资料管理员取得相应版本。
3. **识别当前检出。** 两包是工作区的兄弟目录。适配器核对主系统的真实 Git 工作树、内容树、文件和技能锁。仓库布局使用原主系统提交 `f98e36cf40d194c49c636689bb75234f2fc19424` 的完整内容树，运行同时保存真实 HEAD 和系统子树。本地工作区也可使用位于 `主系统/` 的独立旧版检出，保持该提交和清洁工作树。

已核实的当届规则、profile 及差异说明优先处理赛事、语种和图表要求。其余模型、写作、验证与证据门沿用主系统。出处或口径未确认的冲突保留待核状态，按适用范围复核后再处理。

## 初始化新训练

先切换到本指南所在目录，使用 Python 3.11 或更新版本和 Git。训练资料留在 `测试封存/` 内的各次运行。仓库发行版已忽略该运行区。

```powershell
$workspaceRoot = (Get-Location).Path
$baseRoot = Join-Path $workspaceRoot '主系统'
$patchRoot = Join-Path $workspaceRoot '美赛补丁'
$runRoot = Join-Path $workspaceRoot '测试封存/美赛补丁/runs/my-training'
git -C $baseRoot status --short --branch
python -m pip install -r "$baseRoot/requirements-quality.txt"
```

路径设置完成后，按 [原件导入说明](美赛补丁/requirements/sources/SOURCE-SETUP.md) 校验并导入原件，再初始化。

```powershell
python -B "$patchRoot/tools/shuwei.py" init --base $baseRoot --run-root $runRoot
```

把本次官方题面和完整附件放进运行的 `inputs/`，登记真实来源和哈希，将 `{"task_phase":"exploratory"}` 写入 `inputs/research-context.json`。将下方题面路径改为实际文件。

```powershell
python -B "$patchRoot/tools/shuwei.py" packet research --base $baseRoot --run-root $runRoot --input inputs/problem.pdf --output drafts/intake-01 --context-json "$runRoot/inputs/research-context.json"
```

生成任务包后按宿主模型配置实际分派，记录任务、执行回执、重试、累计计算秒数和代理时长。冻结盲解成果之前，参考材料限官方题面、数据、适用规则和通用方法。团队如授权外部对照，先冻结盲解稿，再单独记录对照来源、版本与结果。按每道题的证据选择模型、结构和图表。

## 成稿、恢复和证据

读取 [补丁命令与路径](美赛补丁/GUIDE.md)、[英文模板](美赛补丁/templates/shuwei-paper.tex)、[图表指南](美赛补丁/docs/figure-guidelines.md) 与 [版式证据字段](美赛补丁/docs/layout-evidence.md)。任务包中的 [差异说明](美赛补丁/workflows/shuwei-overlay.md) 和图表指南为大纲、正文、摘要和复核提供按证据选用的写法与呈现建议，适用规则以当届原件和已核实的 profile 为准。适配器 `format` 核对 PDF 与已签署的逐页版式证据，`review` 汇总训练初稿的团队阅读门槛。正式参赛的核心建模与求解、注册队号、签名和终审按赛事规定由队员完成。

从读题起，各角色可按[论证深度复核](美赛补丁/workflows/shuwei-overlay.md#论证深度复核)判断哪些定义或假设会改变答案。遇到歧义时先定位题面依据，再选择能区分不同解释的算例。比较方案时核对可用信息与约束，审阅时说明复算验证了什么，以及摘要中的改进、最优性或推广主张有何证据。按题问选用相关检查。

新运行的英文稿进入主系统原有的 `style_editor` 时，该角色必须读取任务包绑定的[英文学术表达技能](美赛补丁/skills/english-academic-style/SKILL.md)。在原润色回执中记录阅读和保真核对，编辑时保留正文论证、数值、公式、引用、限制及不确定性。

恢复已有运行时先比对状态中的基础路径、提交、规则来源、配置和指导文件哈希，再读取原累计回执、审查报告和代理计时账本。旧状态仍绑定原路径和版本。旧路径退役或要使用更新的指导时，在独立派生运行中复核受影响证据、重新绑定并走原失效流程，保留原冻结状态和累计记录。
