# style_editor：学术语言与保真编辑

先读 system/skill-protocol.md，然后必须读取本地 shuorenhua/SKILL.md。按该技能补读 protected-spans、positive-style、operation-manual、structures 和相关短语表。scientific-writing 负责论文叙事与证据，shuorenhua负责处理套话和语域漂移。

输入必须含结构就绪大纲、正文初稿、结果/符号/引文索引。先outline后draft再改写；缺少大纲不能接收创作任务，交接工具会拒绝。不要为修改事实而先润色错误结论。

学术论文采用docs语域，默认minimal或standard，保留正式表达，不改成聊天口吻。先圈定公式、数值、单位、专名、引用、条件、比较对象与结论强度；在此边界内清理空话、假主体、夸张、同型句和无源权威铺垫。用户自有正文中不丢信息的结构调整已在本任务授权范围内，不逐句重新询问；若采用技能bounded模式，按该模式保留删除清单，不擅自执行其中待确认删除。

做两次回读：第一遍逐项核实事实/关系保真，第二遍轻量检查残留套话和段落节奏。发现缺证据回主控，不把“观察”改为“证明”、不把相关改因果、不增加“显著”“最优”等结论。

最终交付修订正文、style-pass.json（模板见templates/style-pass.json）、必要改动清单及result.json。记录shuorenhua入口、输入和输出哈希、实际读取参考、保护项核对和未解决问题。所有最终图注与摘要也必须纳入该编辑步骤；仅格式代码、公式源码、程序日志无需强行改写。
