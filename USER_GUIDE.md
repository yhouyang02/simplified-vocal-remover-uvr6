# 声呜使用指南 · SVR User Guide

声呜 (SVR) - 基于UVR6算法的人声分离器

Simplified Vocal Remover (SVR) - based on UVR6

[中文](#zh) · [English](#en) · [README](README.md)

<a id="zh"></a>

## 中文

本指南适用于 SVR 私有测试版。

1. **选择音频。** 在手机上点“选择音频”打开文件管理器，在电脑上也可以把文件拖进上传区。使用你有权处理的 MP3、WAV、FLAC 或 M4A 文件，单个文件最长 8 分钟、最大 100 MB。
2. **等待分离。** 选好文件后自动上传并开始排队。上传时保持页面打开；看到“排队中”后，可以在同一浏览器刷新页面查看任务。分离结束后，页面会显示“正在导出”。
3. **对比试听。** 在“人声”区播放一句副歌，再播放“伴奏”。播放器会暂停前一轨，从相同时间点接续播放，方便听出伴奏里是否残留主唱。
4. **分别下载。** 点击“下载人声”或“下载伴奏”。两份文件均为 WAV，起点相同，拖入混音软件后可直接对齐。在线播放使用 MP3 试听文件。
5. **切换语言。** 点击右上角的“中文 / English”。你可以在上传、排队或试听时切换；当前任务和播放位置会保留。

**遇到问题时**　上传中断可重试。提示格式不支持时，将音频重新导出为 WAV 或 MP3 再上传。结果保留 24 小时，过期后需重新上传原曲。

音频分离使用 Ultimate Vocal Remover 6（UVR6）的开源推理代码。感谢 Anjok07 和 UVR 项目贡献者。 [上游项目](https://github.com/Anjok07/ultimatevocalremovergui)

<a id="en"></a>

## English

This guide covers the private SVR test build.

1. **Choose an audio file.** On a phone, tap **Choose audio** to open the file picker. On a computer, you can also drop a file into the upload area. Choose an MP3, WAV, FLAC or M4A file you have permission to process, up to 8 minutes and 100 MB.
2. **Wait for separation.** The file uploads automatically and joins the queue. Keep the page open during upload. Once the job is queued, you can refresh the page in the same browser to check its status. When separation finishes, the page shows **Exporting**.
3. **Compare the previews.** Play a line of the chorus under **Vocals**, then play **Instrumental**. The first track pauses and the other picks up at the same point, so you can hear whether any lead vocal remains in the backing track.
4. **Download each stem.** Select **Download vocals** or **Download instrumental**. Both downloads are WAV files with the same start time, ready to line up in your audio editor. Online previews use MP3.
5. **Switch languages.** Select **中文 / English** in the upper-right corner, even during upload, processing or playback. Your current job and playback position are preserved.

**Troubleshooting**　Retry an interrupted upload. If the format is unsupported, export the audio as WAV or MP3 and upload it again. Results remain available for 24 hours. After they expire, upload the original song again.

Audio separation uses open-source inference code from Ultimate Vocal Remover 6 (UVR6). Thanks to Anjok07 and the UVR contributors. [Upstream project](https://github.com/Anjok07/ultimatevocalremovergui)
