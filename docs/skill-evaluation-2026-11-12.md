# 技能候选验收（2026-11-12）

## venue-templates

**裁决：reject。** 当前国赛工作流没有足以支持完整接入的增益。页数边界、匿名字段与官方规则证据已有本地路线；实际新增的是字体嵌入清单和期刊投稿规则的查找提示。此次没有新增技能或角色绑定。其余候选沿用 [发现记录](skill-discovery-2026-11-12.md) 中的待核或暂缓状态。

| 项目 | 观察 |
|---|---|
| 来源与版本 | K-Dense-AI/scientific-agent-skills 的 [固定源码目录](https://github.com/K-Dense-AI/scientific-agent-skills/tree/2d2065fb4520fa3f3f2bcf61cff26ec8b7eba4b5/skills/venue-templates)，提交 `2d2065fb4520fa3f3f2bcf61cff26ec8b7eba4b5`。核对 32 个技能文件与 1 个根许可文件的 Git blob，审查入口、3 个脚本、12 个参考文件与 16 个资产。 |
| 安装量与星数 | 2026-11-12，技能目录卡片约 2.1K 安装、约 56.6K 仓库星，GitHub 仓库页面约 56.9K 星。两处星数都是仓库级舍入值，安装数为该技能的目录展示值。[技能目录卡片](https://www.skills.sh/k-dense-ai/scientific-agent-skills/venue-templates) · [上游仓库](https://github.com/K-Dense-AI/scientific-agent-skills) |
| 许可 | 入口和仓库根许可声明 MIT。六个 `elsarticle` 的 `.tex` 和 `.bst` 资产分别保留 Elsevier 版权与 LPPL 1.3 或后续版本声明，整包需要按文件保留适用声明。[固定提交的根许可](https://github.com/K-Dense-AI/scientific-agent-skills/blob/2d2065fb4520fa3f3f2bcf61cff26ec8b7eba4b5/LICENSE.md) |
| 依赖 | 辅助脚本使用 Python 标准库，上游要求 3.11+。检查调用 Poppler 的 `pdfinfo`、`pdffonts`，模板编译使用 LaTeX 及各自的类、样式、图片或清单文件。NeurIPS 包装文件依赖未随目录提供的官方样式与 checklist。查询命令只读取本地资产状态和静态元数据。核实当期官方规则需另行访问发布者页面。 |
| 适用角色 | 若将来明确增加期刊投稿场景，`research` 核对官方规则，`outliner` 规划内容与页数，`visual_reviewer` 检查实际渲染和字体。此次仅记录潜在用途。 |

## 私有合成 PDF 演练

在仓库外用自制两页 A4 TeX 文件生成 PDF，标题、作者及页数均为合成数据。未执行上游 LaTeX 模板。Python 3.12.7、`pdfinfo` 26.07.0、`pdffonts` 25.02.0 由本机提供。下表的脚本路径相对于固定技能目录的 `scripts/`，执行目录为私有演练目录。`https://example.invalid/synthetic-smoke-rule` 是测试占位地址。

| 命令与输入 | 退出码 | 实际结果 |
|---|---:|---|
| `pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error smoke.tex` | 0 | 生成两页 PDF。 |
| `pdftoppm -r 72 -png smoke.pdf preview` | 0 | 两页渲染均显示合成正文与页码。 |
| `python validate_format.py --file smoke.pdf --max-pages 2 --content-pages 2 --source-url https://example.invalid/synthetic-smoke-rule --report within.report.txt`（`PYTHONUTF8=1`） | 1 | 已执行失败。Poppler 输出含 CP936 日期字节，脚本以 UTF-8 解码时崩溃，报告未生成。 |
| 同上，使用 `PYTHONUTF8=0`，报告名改为 `locale-within.report.txt` | 0 | 页数 2/2、字体嵌入信息、合成身份元数据待人工检查。 |
| 同上，将 `--max-pages` 改为 1，报告名改为 `locale-over.report.txt` | 1 | 正确报告超页 2/1。 |
| 同上，恢复 `--max-pages 2` 并省略 `--content-pages`，报告名改为 `locale-manual.report.txt` | 0 | 页数状态为 `MANUAL`，需人工按适用规则计数。 |
| `python validate_format.py --file smoke.pdf --venue neurips-2026 --report locale-preset.report.txt`（`PYTHONUTF8=0`） | 0 | 打印固定预设的来源、日期和排除范围，页数仍为 `MANUAL`。 |
| `python query_template.py --list-all --requirements` | 0 | 九个列出的模板文件均存在。 |
| `python customize_template.py --template nature_article.tex --title "Synthetic Venue Smoke" --output customized.tex` | 0 | 写出合成标题，余下占位符仍待编辑。生成的期刊模板未编译。 |

`not_run` 项为上游模板编译与投稿门户操作，超出本次演练范围。合成 PDF 检查所需的 LaTeX 和 Poppler 已就绪。源码清单、命令、报告、错误堆栈和样件均留在私有维护日志目录。

## 与国赛现有能力比较

- 现有 [官方格式门槛](quality-gates.md#6-新版论文推理与创新门槛schema_version4) 使用 `tools/quality_gates.py` 的 PyMuPDF 路线，绑定适用年份、组委会网址与规则原件哈希，并检查 PDF 页序、A4、边距、正文页数、附录与支撑材料以及已声明的身份词。页数预算还可用 `tools/paper_budget.py` 核对 PDF 哈希与独立复核的边界。候选脚本的内容页数来自人工填值，报告打印的网址和日期没有绑定规则原件，退出码 0 可同时伴随 `MANUAL`。
- Poppler 字体嵌入清单是实测可用的附加信息。候选只读嵌入标志和字体名，字体族、字号、边距及版面仍靠已有格式门槛和独立视觉检查。遇到明确的字体嵌入要求，可用本机 `pdffonts` 单独取证。
- 上游规则记录中可复用的是明确记录投稿阶段、适用范围、原始发布者、查询日期和排除页范围。脚本的预设日期为 2026-10-01，此次只核实打印行为。竞赛论文格式以当届组委会及适用赛区文件为依据。
