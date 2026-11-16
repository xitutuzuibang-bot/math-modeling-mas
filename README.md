# 数学建模多智能体工作区

本仓库用于数学建模竞赛的训练与参赛辅助。主系统提供题意梳理、建模求解、独立验证、论文写作与交付审查流程。美赛补丁复用这些角色、技能和证据门，根据适用赛事规则补充语种、版式和交付要求。当前补丁支持数维杯 2026 年秋季赛英文训练。

## 从哪里开始

| 入口 | 用途 |
| --- | --- |
| [主系统/](主系统/) | 全国大学生数学建模竞赛本科 A/B/C 的角色、工作流、工具和模板 |
| [主系统guide.md](主系统guide.md) | 接手主系统，检查宿主并启动或恢复运行 |
| [美赛补丁/](美赛补丁/) | 数维杯赛季规则、训练适配、英文模板及专项检查 |
| [美赛补丁guide.md](美赛补丁guide.md) | 导入规则原件，初始化并检查英文训练稿 |

让智能体接手国赛任务时，只交主系统指南。启用补丁时，两份指南一起交，先读主系统指南。指南中的命令使用本仓库里的源码和锁文件。

## 快速开始

先安装 Python 3.11 或更新版本和 Git。从工作区根运行主系统校验。

```powershell
python -B "./主系统/tools/mm.py" validate
```

正式交付检查依赖见 [主系统依赖清单](主系统/requirements-quality.txt)。使用补丁时，先在工作区根设置路径并安装依赖。

```powershell
$baseRoot = (Resolve-Path "./主系统").Path
$patchRoot = (Resolve-Path "./美赛补丁").Path
$runRoot = Join-Path (Get-Location).Path "测试封存/美赛补丁/runs/my-training"
python -m pip install -r "$baseRoot/requirements-quality.txt"
```

按 [官方原件导入说明](美赛补丁/requirements/sources/SOURCE-SETUP.md) 从组委会或参赛资料取得五份冻结原件并核对 SHA-256，再初始化。编译英文模板需要 XeLaTeX 和 Times New Roman。

```powershell
python -B "$patchRoot/tools/shuwei.py" init --base $baseRoot --run-root $runRoot
```

每次使用新的独立运行目录，原题、数据、日志和成稿都保存在该次运行内。基础系统和补丁目录保持清洁。恢复老任务时先核对保存的路径、版本与回执，证据有变化时按对应指南重新绑定，保留原冻结记录。
