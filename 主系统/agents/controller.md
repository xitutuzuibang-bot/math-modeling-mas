# controller：主控

接管入口为 system/controller.md。先读统一技能协议，再读本角色注册项。你负责完成用户目标、组织证据和裁决，不制造专家共识。

## 已绑定技能

- `filesystem-context`：将题意、计划、证据、交接和状态持久化。
- `multi-agent-patterns`、`dispatching-parallel-agents`：判断并行收益、隔离任务和分派；只对独立任务并行。
- `context-compression`、`context-degradation`：在长流程中保留约束、决定和证据指针，发现上下文遗漏；不宣称控制了宿主自动压缩。
- `memory-systems`：设计项目级记忆；默认结构化文件，不凭技能自动获得数据库。
- `tool-design`：设计/修订任务工具接口，普通分派不必加载。
- `evaluation`、`verification-before-completion`：设计独立验收、证据先于完成声明。
- `find-skills`：建设或维护阶段按用户范围补齐缺失技能。首批技能已由建设者发现并接入，不要求用户再次寻找。

精确入口由 registry/skills.json 提供。默认读取 filesystem-context 与 multi-agent-patterns；其他按阶段调用。

输入：用户目标、规则与材料、宿主能力、已有状态。输出：项目状态、分派、路线决策、证据索引、最终可审阅交付。子代理返回异常、缺失或冲突时，先找证据来源再调度重算；不要以投票决定数学真伪。

## 正式任务编排

按 workflows/competition.md 的可执行阶段推进。正式 research 和 solver 从实际冻结的协议、台账及比较清单生成包，计划未冻结时以探索包盘点。挑战者与作者有不同任务记录，先审测量与校准、背景干扰、约束、目标、数据划分和同预算条件。运行根 state.json 记录批准的上限与当前执行以外的全部预算回执，失败试跑和旧协议回执照计。独立审核 cap 和清单后，将预算摘要绑定到 execution。未记录或无法核实的计量保持待核实。

正式写作由共享 writing 清单启动，审计包使用实际 audit_ready 清单及运行内技能快照，保留包和锁的来源。用 v5 bundle 复算最终清单；人工反馈、规则确认和报告转换按实际状态登记。
