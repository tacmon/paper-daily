# 00 每日来源巡查与选文预检（Codex 执行，Claude 不在线）

工作目录：当前库根。按 WORKFLOW.md 与 reading_profile.md、feedback/ 最新记录执行“每日新论文巡查与选文预检”：

1. 读当日与历史记录（days/、papers/*/metadata.json 状态），列出当天是否已有 ready 或 partial 篇目。
2. 按最新 reading_profile、反馈与 INTERESTS.md调整最多 4 个 research_queries（只改 config/discovery 中规定的位置）。
3. 若已安装向量环境，执行 `timeout 300 .runtime/semantic-venv/bin/python prototype_v2/prepare.py`；否则用 `timeout 300 python3 prototype_v2/prepare.py`，再执行 `python3 prototype_v2/open_workbench.py --ensure`。
4. 读取本次 daily-shortlist 与 harvest-status 的时间及失败／pending／partial 状态。来源故障保留检查点、遵守冷却；首次导入不等于当天发表，program 不冒充录用，向量未完成不冒充全库覆盖。

**不要选文、不要下载 PDF、不要写论文内容**——那是 Claude A 段的事。

报告写到 `{{RUN_DIR}}/codex-reports/00-patrol.md`：当天已有篇目状态、shortlist 前 15 名（标题、ID、来源、日期、一句话相关性）、来源失败与 pending 情况、所改 queries。
