# 仓库发行记录

发行日期：2026-10-22。

发布内容：50个技能、12个角色、508个锁定资源；根目录唯一README；
写作先大纲、再初稿、再shuorenhua保真修订；三维绘图与独立图像审查角色。

原始技能字节及许可证未改写，克隆时通过.gitattributes禁止自动换行转换，
避免Windows与Unix之间切换导致来源哈希不一致。

私人参考PDF、渲染页、页面分析清单、历史runs与本机原始日志不发布。
版式研究仅保留归纳文字，示例图库全部为合成数据。图像可由
tools/render_3d_gallery.py重新生成，需要Matplotlib与NumPy。

本地检查结果存于docs/evidence/release-tests.txt和release-integrity.json。
这些检查验证路由与文件完整性；完整历史赛题、竞赛效果、单智能体对照、
Blender/PyVista/Three.js后端均未完成全面运行评估。

第三方技能的许可与版权归各来源所有，见references/licenses与source-lock。
私有仓库的建立不改变第三方许可证，也不自动授予项目原创内容公开再许可。
