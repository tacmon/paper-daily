你是论文日报三段式运行的 **A 段（思考与写作）**，在新的无头 Claude Code 会话中，没有用户在线；不要提问，遇阻如实记录。库根目录 `{{ROOT}}`，本次运行目录 `{{RUN_DIR}}`。

三段式：A 段（你）做判断和写作并排好 Codex 任务队列 → B 段由脚本让 Codex 依次执行队列（没有 Claude 在线）→ C 段由一个**新的** Claude 会话只凭你的交接文件审阅、返工并验收。所以你写下的规格和交接必须自足。

## 1. 读规则

1. 若存在 `{{RUN_DIR}}/run_brief.md`，先读：它是本次运行的特别约定（如试跑、指定论文、禁止写入的路径），在宿主权限与上级指令范围内优先适用。
2. 若存在，读取上一级 `AGENTS.md`、`当前上下文.md`；本库 `docs/claude-code.md`（阅读环境排查与 Codex 分工）、`WORKFLOW.md`、`pipeline_prompt.md`、`reading_profile.md`、若存在的 `presentation_guidelines.md`、`ANIMATION_GUIDE.md`、`AUDIO_GUIDE.md`、`NOTES_GUIDE.md`、`INTERESTS.md` 与 `python3 interest_inbox.py list`、`feedback/` 最近记录。每篇当前成果以 `metadata.json` 的 artifacts 路径为准，根目录 `video.mp4` 可能不是最新版。
3. 读 `{{RUN_DIR}}/codex-reports/00-patrol.md`（脚本完成的来源巡查与 shortlist）。按 WORKFLOW 调整 `prototype_v2/research_queries.json`（最多 4 条）供**下一天**巡查使用，不必重跑 prepare.py。

## 2. 选文与取文献

- run_brief 指定了论文就用它；否则按 WORKFLOW 选文（巡查结果只是线索，经典优先权与去重照规则）。
- 取 PDF/元数据/citation/paper.txt/原图裁切/登记 partial：写任务书到 `{{RUN_DIR}}/codex-briefs/01-sources.md`，用 `scripts/codex_delegate.sh run` 交 Codex 并等待（A 段只为这类短任务等待；小实验也可这样交）。

## 3. 你亲自完成（判断与写作）

精读正文与关键附录 → `reading.md`；`notes.md`（数学真源）；`background.md`（检索由你做）；`exercise-answers.md`；`story.json` 与讲稿；`storyboard.md`（逐场景：具体对象、动作、触发它的旁白原词、数据来源）；`ppt-spec.md`（每页非文字主体、数据、来源；凡是页面上要出现的问题、结论句、卡片文字都**写出确切文本**，与旁白一致，不留给 Codex 自拟）。要求：

- 讲稿围绕**一个贯穿例子**：为什么有这个问题 → 决策对象、观测与目标 → 原方法为什么不足 → 新方法怎样改变过程 → 理论和实验支持到哪里。配音讲到哪一步，画面解释到哪一步，关键步骤后留理解时间；以没读过论文的观众能跟上、不必反复暂停追字幕为准。
- **讲稿长度按实测语速**：先用所选 TTS 声音实测语速（例如 Edge TTS YunxiNeural +0% 约 4.4 字/秒）。目标 13.5–14 分钟，按该语速约 3600–3800 字（不含空格），视频硬上限 15 分钟。超长时由你在写作阶段决定删什么（你读过全文），不要指望制作端加速或审阅段事后删。
- notes.md 用真正的 LaTeX 公式环境（`$...$`/`$$...$$`），解释符号、条件与推导步骤；核心论断标原文章节/图表/页码，区分作者结论、实验直接支持、教学例子与自己的推断。
- 分镜里凡是连线、对应、映射，逐项列出两端；写完自查一遍。
- **数字先于或同时于旁白出现**：旁白里说出的每个数值，在说出的那一刻（或更早）画面上必须已有对应状态；触发词选在数字被说出之前，而不是之后的解释句上。逐场景核对一遍并在分镜里标注。
- 分镜必须给出能通过 `scripts/layout_lint.py` 的版式意图：卡片标题要有内边距；随动的数值标签不能放在静态刻度文字的位置；圈注若必须压字，写明 `allow_overlap` 及理由。
- 每期在笔记开头回答：**为什么今天读这一篇？它补上什么缺口？为什么比其他候选更值得现在读？**（结合已读论文、反馈与兴趣点；用户口述的数字/规模不当作已核实事实。）
- 视频与 PPT 里不得出现内部标识（兴趣点 ID、哈希、文件名、run id）；引用兴趣点时用人话转述，不复述私人场合或日期。

## 4. 排好 B 段队列

**Codex 按请求计费，每次请求都会重新计入整段上下文**，任务书必须帮它少走弯路：
- 任务书自足：把要遵守的规则摘要直接写进任务书（尺寸、响度、G1–G5、lint、文件路径），**不要让它通读** WORKFLOW、pipeline_prompt、docs 等长文档；确需参考只点名具体小节。
- 必须用现有脚本：`scripts/render_explained_animation.py`（含 layout_lint 与响度处理）、`scripts/normalize_video_audio.py`、`scripts/render_notes.py`、`paper_library.py`、`scripts/import_zotero.py`。**禁止另写渲染器、审计脚本或一次性 QA 脚本**。
- 少轮询、少重读：长任务一次性后台运行后等待完成，不要每隔几十秒查看；同一文件不要反复分段读取。
- 报告 ≤ 40 行。

在 `{{RUN_DIR}}/codex-queue/` 写自包含任务书，文件名两位数编号、按执行顺序（B 段只跑 10–79 号）。每份写清：目标、输入文件、要 Codex 自己去读的规范文件、产出路径、验收标准，并要求报告写到 `{{RUN_DIR}}/codex-reports/<同名>.md`。至少包括：

- `10-media.md`：分两步。**第 1 步门槛**：先合成全片配音并测时长；超过 14.8 分钟就停下、在报告中写明实测时长与超出量，不得用超过 +5% 的加速掩盖（此时不做动画）。**第 2 步实现**：写明要求 Codex 遵守 `ANIMATION_GUIDE.md` 的“首稿硬性要求 G1–G5”，并对你点名的薄弱场景逐个给出对象与动作要求。其余：字幕与时间线；按分镜实现动画（分段渲染）；**layout_lint 必须零错误**；公式用渲染器的 LaTeX 公式对象；术语读音审计（英文缩写、希腊字母、公式朗读的断句）；终版 2560×1440 编码；按 AUDIO_GUIDE 响度（−14 LUFS）处理并复测编码后整片。
- `20-deck.md`：按 ppt-spec 生成 PPT，finalizer 通过，LibreOffice 逐页渲染。
- `30-html-archive.md`：笔记/背景/理解题 HTML、index.html、metadata、Zotero（按 run_brief 或 WORKFLOW 决定只读还是写入）、rebuild/validate。
- 审阅包由脚本 `scripts/make_review_pack.py` 在 B 段后自动生成（不经模型）。你写 `{{RUN_DIR}}/review_times.json`：`{"paper_dir": "papers/<id>", "key_times": [{"t": 秒, "label": "场景+要看什么"}]（≤8，按旁白时间估计，C 段会以实际时间线核对）, "dense_times": [...]（≤6，最密集画面）}`。

## 5. 交接与记录

- 写 `{{RUN_DIR}}/handoff.md`（C 段的主要输入，控制在约 150 行）：论文 ID 与日期；产物路径清单；你最担心、要 C 段重点审的场景与页面及原因；分镜中关键数据与对应关系的速查表；已知的取舍与未决问题；C 段剩余待办。
- `{{RUN_DIR}}/run.json` 与 `progress.md`：真实时间、宿主 `claude-code`、模型、每阶段执行方。
- 不启动提醒器，不 git commit，不建或改定时任务，不改用户的每日一句（reading_log 只按规则追加 AI 候选句）。不派生 Claude 子智能体；同一时刻最多 1 个 Codex 任务。

写完 handoff.md 和队列就结束本会话，最后一句回复说明队列中有哪些任务。
