# 本轮技能发现记录

日期：2026-11-12。仅发现与候选评估，未安装或更新任何本地技能。

先查 https://skills.sh/ 排行榜，再尝试npx skills find sensitivity/scientific-writing/latex。CLI无输出等待后已终止，不能宣称CLI检索成功；改用网页检索和上游源文件阅读。

|候选|已核查的证据|决定|
|---|---|---|
|K-Dense-AI/scientific-agent-skills / venue-templates|skills.sh页面显示约2.1K installs；GitHub仓库页面约56.9K stars（仓库而非单技能）。上游SKILL.md声明MIT、Python3.11+，版式检查需实际环境验证。已读技能全文，尚未审全部辅助脚本或运行。|进入计划中的候选验收；不是已部署。规则核验流程适用，期刊模板不直接适用国赛。|
|同仓库 scientific-writing / scientific-critical-thinking / experimental-design|本库已有相应本地锁定目录。|优先改善任务触发与交付，不重复安装。|
|同仓库 scientific-schematics|skills.sh显示约2.3K installs，描述依赖外部生成/审阅服务；尚未验证服务和运行依赖。|暂缓默认接入；已有MATLAB与科学图形路线，不能用生成图片替代数值图。|
|ml4t/skills / ml4t-sensitivity-analysis|检索命中，但技能详情获取失败，未核验安装量、星数、完整源码与适用性。|未验证候选，不推荐安装。敏感性需求先用已有experimental-design等技能。|

来源（展示计数可能四舍五入且随时间改变）：
- https://www.skills.sh/k-dense-ai/scientific-agent-skills/venue-templates
- https://github.com/K-Dense-AI/scientific-agent-skills
- https://raw.githubusercontent.com/K-Dense-AI/scientific-agent-skills/main/skills/venue-templates/SKILL.md
- https://www.skills.sh/k-dense-ai/scientific-agent-skills/scientific-schematics

候选安装语法（仅供后续沙箱验收，不是本轮已执行）：`npx skills add K-Dense-AI/scientific-agent-skills --skill venue-templates`。实际入库必须固定提交、完整文件锁和许可证，不用全局无版本更新。
