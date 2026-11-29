# 可选宿主：Claude Code

本适配将判断与写作、制作执行、成品审阅分开，仍以 [WORKFLOW](../WORKFLOW.md) 和本地阅读配置为质量依据。克隆仓库不会启动模型或安装定时器；运行以下入口会调用你配置的模型服务，需先准备权限与额度。

## 工具对应与可选依赖

| 能力 | Claude Code 下的路径 |
| --- | --- |
| 检索与全文 | 宿主提供的搜索/网页工具；下载后核对 PDF 内容、版本与哈希，HTTP 成功不等于读过全文 |
| PPT | 使用已安装、已授权的制作工具；若使用 Codex presentations 插件，先读其当前 SKILL.md，选择支持的本地独立创作路径，不假设 Claude 可使用 Codex 的面板或 artifact session |
| 生图 | Claude 没有 Codex 内置 image_gen 时不生成位图；机制图用可编辑矢量，论文图取有许可的原图，不通过第三方代理补位 |
| Zotero | 可选安装 Zotero 及对应技能；使用 `scripts/import_zotero.py`，先只读预检，外部写入须有本地授权 |
| Obsidian | 可选安装 Obsidian 和 Markdown 技能，复用本库笔记 |
| 浏览器 | 使用本宿主独立配置，不复用用户或其他智能体的 Cookie、账号或浏览历史 |
| 调度 | 可由使用者配置 systemd 用户定时器；不修改其他宿主的自动化 |

Claude Code 是此入口的依赖。Codex CLI、Claude Code 的 Codex 插件及其 companion、Node.js 是**可选集成依赖**：普通手动工作流不需要它们，但要运行本页完整委派流程必须安装并验证可用。仓库不分发这些工具，不保证缓存路径和接口跨版本稳定。

## 三段式流程与 Codex 分工

1. 可选 Stage 0：Codex 执行来源巡查，生成简短报告。
2. Stage A：新的 Claude 会话精读、写笔记/讲稿/分镜/PPT 内容规格，写 `handoff.md` 和按编号排列的任务队列。
3. Stage B：Claude 会话结束后，Codex 顺序执行制作任务（媒体、PPT、HTML、归档、审阅材料）。
4. Stage C：新的 Claude 会话读取交接与审阅材料，抽查关键帧、公式、音频指标；必要时给 Codex 具体修改单，最后如实验收。

Claude 负责科学判断、叙事与最终审阅；Codex 负责按规格实现、渲染、版式迭代和技术核验。每份任务书写清输入、规范、输出、验收和报告路径。Codex 自称通过不等于已人工审阅；未试听必须写明，缺项不能标 ready。

运行记录保存在被 Git 忽略的 `qa/<run>/`。Stage A 的短委派和 Stage C 的返工会等待 Codex；Stage B 不保留在线 Claude 会话。最多一个运行中的 Codex 任务，总模型并发上限 2，且计入其他会话的共享占用；脚本没有跨进程模型限流器。

## 配置与手动运行

```bash
# 默认直接使用 claude；包装器需要子命令时可显式配置：
export CLAUDE_BIN=claude
# export CLAUDE_BIN=reclaude
# export CLAUDE_SUBCOMMAND=cli
# 插件不在标准缓存位置时，指定其实际路径：
# export CODEX_COMPANION=/path/to/codex-companion.mjs
cp claude_prompts/daily_run_brief.example.md claude_prompts/daily_run_brief.md
# 编辑本地约定、reading_profile.md、INTERESTS.md 后运行：
bash scripts/daily_entry.sh
```

入口优先读本地 `daily_run_brief.md`，否则用 example。不要把私人约定提交到 Git。也可手动运行 `bash scripts/run_claude_daily.sh "$PWD" manual-run claude_prompts/daily_run_brief.example.md`；用新的 run ID 区分独立运行，成功的队列任务有 `.done` 标记。失败返回非零，不进入下一阶段；检查日志、交接和已有产物再决定恢复，不能盲目重跑覆盖成品。

`codex_delegate.sh` 默认从 `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/cache/openai-codex/codex/` 查找 companion，可用 `CODEX_COMPANION` 覆盖。`run BRIEF` 返回 JOB/STATUS，`wait JOB` 继续查询，`run BRIEF --resume` 仅适合明确要接续上一个任务时使用。长任务按当前宿主支持的等待方式处理，不通过新模型会话轮询。

## 控制 Codex 开销

Codex 按请求计费，每次请求都重新计入整段上下文；一个长制作任务可达上百次请求。实测经验：

- 来源巡查（`scripts/stage0_patrol.sh`）和审阅包（`scripts/make_review_pack.py`）由脚本完成，不经模型。
- 任务书自足、强制复用现有渲染脚本、避免轮询，返工不用 `--resume`。
- 用 `CODEX_MODEL` / `CODEX_EFFORT`（环境变量，或复制 `claude_prompts/codex.env.example` 为被忽略的 `codex.env`）给本流程单独指定较便宜的编码模型，不影响你在 Codex 中的默认配置。
- `python3 scripts/run_usage.py qa/<run>` 汇总一次运行的 Claude 费用与 Codex token。

## 环境排查

- Python 与本地运行时扩展的 ABI 必须匹配。若 cffi/NumPy 导入失败，检查解释器版本；`PYTHONPATH=.runtime` 不能修复二进制 ABI 冲突。不要假定系统 Python 的版本。
- 动画、公式、音频依赖见 [设置指南](setup.md)。`.runtime` 是可选本地安装目录，不代表这些依赖已经预装。
- 字体默认使用 Noto Sans CJK；检查系统字体文件是否存在。公式使用 `latex` 和 `dvisvgm`，不是把普通文字拼成数学。
- 若 LibreOffice 转换受非 ASCII 路径影响，可复制到临时 ASCII 路径诊断；转换后仍需逐页检查。
- 若使用 artifact-tool finalizer，按当前插件文档核对 Node/Python 运行时与模块路径；回执和成品分目录。导出长时间无输出时检查进程与日志，不凭文件存在宣称成功。
- 定时器的 PATH、模型登录状态、网络与交互终端可能不同；先在相同环境手动验证。无桌面登录时提醒器可能不可用。

## systemd 用户定时器示例

以下文件仅供手动配置，脚本不安装它们。把 `/path/to/paper-daily` 换成自己的仓库路径；时间是可修改的例子，归档日期当前按北京时间计算。启用前停用指向同一库的其他生成日程，避免同时写库。

`~/.config/systemd/user/paper-daily-claude.service`：

```ini
[Unit]
Description=Paper Daily via Claude Code

[Service]
Type=oneshot
WorkingDirectory=/path/to/paper-daily
Environment=CLAUDE_BIN=claude
ExecStart=/bin/bash /path/to/paper-daily/scripts/daily_entry.sh
TimeoutStartSec=12h
```

`~/.config/systemd/user/paper-daily-claude.timer`：

```ini
[Unit]
Description=Daily Paper Daily run (example schedule)

[Timer]
OnCalendar=*-*-* 06:00:00 Asia/Shanghai
Persistent=true
Unit=paper-daily-claude.service

[Install]
WantedBy=timers.target
```

使用者决定启用后执行 `systemctl --user daemon-reload` 和 `systemctl --user enable --now paper-daily-claude.timer`，再用 `systemctl --user list-timers` 核对实际下一次运行时间。`Persistent=true` 可能在恢复时补跑；关机时不会生成。是否启用 linger 由使用者自行决定，不假设注销后用户服务仍在运行。日志可用 `journalctl --user -u paper-daily-claude.service` 查看，并结合 `qa/` 中的阶段报告判断是否真正完成。
