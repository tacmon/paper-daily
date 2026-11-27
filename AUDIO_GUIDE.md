# 讲解视频的音量与响度验收

“有音轨、不是静音”不能代表声音足够大。必须测量最终 MP4 的人声响度，并明确是否实际试听。

## 本项目当前目标

- 整体响度目标 **−14 LUFS**，最终编码文件允许 **−15～−13 LUFS**。
- 处理时真峰值目标 **−1.5 dBTP**；AAC 编码后复测不得超过 **−1.0 dBTP**。
- LRA 处理目标 7 LU；保留合理的语气变化，不能把每句话压成一样响。
- 测量采用文件实际声道布局，`dual_mono=false`。这是项目为口语讲解选择的目标，**不是 B站官方强制标准**；换声道布局时重新测量，不混用双单声道补偿前后的数字。
- 仍需在常用耳机或音箱上试听。LUFS / 真峰值通过不能证明自然度、发音、理解效果或每台设备上的主观音量。

## 处理顺序

先测整片，再做两遍响度归一化和峰值限制，最后复测**编码后的**完整 MP4。源语音峰值可能已很接近上限，不能只乘固定增益。用 FFmpeg `loudnorm`；给定测量参数，条件不允许线性增益时会回退到动态处理。显式输出 48 kHz，避免动态处理内部升采样后意外保留 192 kHz。

工具依据：[FFmpeg loudnorm 官方说明](https://ffmpeg.org/ffmpeg-filters.html#loudnorm)。

已有视频的有保留修订：

```bash
python3 scripts/normalize_video_audio.py \
  papers/PAPER_ID/video.mp4 \
  papers/PAPER_ID/revisions/DATE-audio-v2/video.mp4 \
  --runtime .runtime
```

工具不覆盖输入或既有输出，只重新编码第一条音轨，复制第一条视频轨及已有字幕轨；适用于当前单讲解音轨视频，不用于多语言/多机位媒体自动合并。新文件通过响度与视频内容哈希核对后才发布。相邻 `.audio.json` 保存前后测量、模式、文件哈希和试听边界；`.before.log/.encode.log/.after.log` 为原始证据。

生产渲染器 `render_explained_animation.py` 与 `render_lesson.py` 已接入最终音轨处理。使用其他合成脚本的任务仍须显式执行本步骤。处理失败不能沿用原 `complete` 标记。

## 修订归档

旧版保留在原路径；验收后只更新该篇 metadata 的 video 与响度报告，并修正页面入口。不重做画面、不改字幕时间、不覆盖用户总结、不重置提醒。已发布的站外视频不因本地修订自动重传。
