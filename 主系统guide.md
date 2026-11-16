# 主系统接手指南

仅收到本指南时使用主系统流程。由用户明确选择赛事适配后，再读取对应补丁指南。

1. **定位工作区。** 以本指南所在目录为工作区根，确认同级存在 `主系统/`。只收到指南时，先取得仓库副本，再使用其中的源码、协议和锁文件。
2. **读取入口并接手。** 先读 [主系统 README](主系统/README.md) 和 [主控协议](主系统/system/controller.md)，按主控协议检查宿主工具、恢复已有状态或启动新运行。接着读取 [技能调用协议](主系统/system/skill-protocol.md) 与 [竞赛工作流](主系统/workflows/competition.md)，结合任务生成角色包、真实分派并保留证据。
3. **选择运行根。** 主系统用于全国大学生数学建模竞赛本科 A/B/C。将运行目录放在系统包外，保存原题、数据、状态、任务包、编译产物和交付证据。系统包及运行根必须互不包含。

## 初次检查

先切换到本指南所在目录。安装本次任务需要的依赖，交付检查依赖见 [requirements-quality.txt](主系统/requirements-quality.txt)。

```powershell
$workspaceRoot = (Get-Location).Path
$systemRoot = Join-Path $workspaceRoot '主系统'
git -C $systemRoot rev-parse --show-toplevel
Set-Location $systemRoot
python -B tools/mm.py validate
python -B tools/mm.py doctor
python -B tools/mm.py roles
```

`validate` 核对包完整性和角色路由。`doctor` 报告宿主模块可发现性。查找 [合成示例](主系统/examples/)、[确定性测试](主系统/tests/) 与 [评估协议和基线](主系统/benchmarks/)。质量核验与最终证据从 [交付门槛](主系统/docs/quality-gates.md) 开始。

已有运行以状态、版本锁、冻结输入、实际回执和失效账本为恢复依据。新开的纯主系统任务使用独立运行根和主系统状态模板。已绑定补丁的旧运行按原补丁与基础版本恢复，保留原绑定字段和累计证据。
