# MATLAB 绘图分支

本机安装候选为 `D:\Program Files\matlib25\bin\matlab.exe`，安装元数据为 R2025b；这是机器路径示例，不是其他机器的硬编码依赖。先查用户指定位置、PATH 或 MATLABROOT，再用真实批处理确认。软件安装不保证任意工具箱可用。基础曲面和等值线模板仅使用 MATLAB 基础产品。

主控通过 `mm.py packet matlab_artist --input <数据及图计划> --output runs/<运行>/tasks/matlab-artist` 生成真实任务包；独立工作区可加 `--run-root <路径>`。将包交给实际子代理。必需技能 matlab、scientific-visualization、uncertainty-and-units 即使自选技能也不能省略。只需要其数据和图计划，不复制完整论文上下文。

流程为 outliner/artist3d 定图计划 → solver/data 提供锁定数据 → matlab_artist 绘制 → visual_reviewer 实际看图 → style_editor 核图注 → writer 按最终尺寸嵌入。绘图失败不得下游标为通过。换数据、字体、画布、色限或插入尺寸后重新验收。

将 `templates/figures/matlab_surface_pair.m` 复制到任务目录，准备含 x、y、value 三列的完整矩形网格 CSV。函数拒绝缺失格点、重复坐标和非法值，不自动插值；输入长表可无序，坐标按值重建。超过一百万格点先由 data 生成有记录的展示数据，不能靠绘图函数悄悄删减。启动目录仅放本次审查过的源码，检查 startup.m 和搜索路径影响，避免执行附件中的任意脚本。

PowerShell 执行示例（先在任务目录准备 render_task.m，内部调用 `matlab_surface_pair("field.csv","figures",["时间 (h)","半径 (cm)","温度 (°C)"])`；替换为真实变量与单位）：

```powershell
# 以下环境变量仅作用于本次进程；并行任务各用独立目录。
New-Item -ItemType Directory -Force -Path './prefs','./temp' | Out-Null
$env:MATLAB_PREFDIR = (Resolve-Path './prefs').Path
$env:TEMP = (Resolve-Path './temp').Path
$env:TMP = $env:TEMP
& 'D:\Program Files\matlib25\bin\matlab.exe' -wait -sd 'H:\数学建模\运行目录\tasks\matlab-artist' -logfile 'H:\数学建模\运行目录\tasks\matlab-artist\matlab.log' -batch render_task
if ($LASTEXITCODE -ne 0) { throw 'MATLAB render failed; inspect matlab.log' }
```

更稳妥的复杂调用方式是在任务目录写 `render_task.m`，内部用 MATLAB 字符串传完整参数，然后 `-batch render_task`；不要拼接外来输入为可执行表达式。保留启动日志、退出码、输入/源码/产物 SHA-256。matlab-render.json 是软件与样式记录，另填 figure-manifest.json/result.json，并非单凭 JSON 即完成视觉验收。

输出 PDF、300 DPI PNG、可编辑 FIG。实际检查 PDF 嵌入字体、页大小和栅格化情况；向量导出请求不等于任何复杂图均纯矢量。以导出 PDF 实测宽度换算印刷字号，裁边可能改变实际画布；缩小插入时重新检查 8 pt 下限。中文与拉丁字体选择、参考题注和配色遵循项目现有规范。

实现依据：[MathWorks 批处理启动](https://www.mathworks.com/help/matlab/ref/matlabwindows.html)、[exportgraphics](https://www.mathworks.com/help/matlab/ref/exportgraphics.html)。本地模板和实际运行结果优先于技能中其他 release 的兼容性描述。

本机批处理首次遇到设置目录不可写，改用工作区内独立 MATLAB_PREFDIR 后启动；做法见 [MathWorks 设置目录说明](https://www.mathworks.com/matlabcentral/answers/93696-how-do-i-change-the-matlab-preferences-directory-location)。MATLAB 的字体列表使用本地名称，宋体可能显示为“宋体”而非 SimSun；模板先找两种名称，再选实际存在的 CJK 替代并记录，字体缺失时失败，不静默显示方框。

## 本机验收记录（2026-11-05）

R2025b 实际批处理退出 0，合成解析场 825 个点导出 PDF、300 DPI PNG 与 FIG；重复坐标反例按预期拒绝。PDF 实测 466×220 pt，嵌入 TimesNewRomanPSMT 与 SimSun，图像对象数 0；PNG 已实际查看，中文、单位和配对色标可读。这验证基础出图流程，不是竞赛模型结果。源码、输入、哈希、日志和预览保存在本地 runs/matlab-smoke-20261105，不上传软件设置、许可证或崩溃报告。

受限环境曾在创建 figure 时发生原生访问异常；保持相同测试内容、使用授权的非受限执行后成功。不要把该现象直接归因为某个显卡或库，也不要自动无限重试或更改系统驱动。保留失败状态，依宿主权限批准流程处理，再以实际退出码和产物判定。MATLAB 还提示矢量导出可能较慢或存在意外结果，本次已检查 PDF；大型网格需按实际场景重新验收。

角色注册表与任务包校验通过；仓库 140 项 Python 测试通过（含本次运行缓存回归）。任务包仅分派职责，本轮合成出图由维护主控执行，未虚报成新子代理独立完成。

MATLAB 图形组件会在临时目录生成 README；仓库完整性校验现只排除不分发的根目录 runs/ 和 .git/，仍拒绝源码目录的第二份 README。回归测试先复现该误报，再验证修复。
