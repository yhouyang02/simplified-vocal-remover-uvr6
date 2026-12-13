# Simplified Vocal Remover (SVR) - based on UVR6

声呜 (SVR) - 基于UVR6算法的人声分离器

[中文](#zh) · [English](#en) · [使用指南 / User guide](USER_GUIDE.md) · [部署与验收 / Deployment and acceptance](docs/DEPLOYMENT.md)

<a id="zh"></a>
## 中文

上传一首歌，自动生成可分别试听和下载的人声与伴奏。支持 MP3、WAV、FLAC、M4A，最长 8 分钟、最大 100 MB。中文 / English 可在处理或播放时切换。结果保留 24 小时，下载为对齐的 44.1 kHz 双声道 PCM16 WAV，试听为 128 kbps MP3。状态为私有开发测试版。

前端使用 React、Vite、TypeScript；后端采用 FastAPI、SQLite 与单个 CPU 推理进程。默认模型为 **VR6 Baseline (tsurumeso)**，可在部署配置中选择 **UVR-MDX-NET Inst HQ 5**。两者都直接调用固定版本 UVR6 的推理管线和真实进度回调。模型在服务器磁盘上验证并在进程内复用，用户音频在选定部署环境内处理。

**本机启动**需要 Docker Compose 和 Python 3.11+。在仓库根目录执行下方命令，打开 <http://localhost:8080>。模型只需预置一次；首轮构建需要联网。云上可改用私有 OSS 内网镜像。

```sh
cp .env.example .env
python3 -m scripts.fetch_model --model vr-baseline
docker compose up --build -d
docker compose ps
```

**验证**：上传自己的短歌曲，看到两条音轨后，在同一句歌词处切换试听，分别下载两个 WAV。浏览器刷新后可回到同一任务。完整步骤、测试范围与部署前提见 [部署文档](docs/DEPLOYMENT.md) 和 [验证记录](docs/VALIDATION.md)。

<a id="en"></a>
## English

Upload a song to preview and download its vocals and instrumental. Accepted formats are MP3, WAV, FLAC and M4A, up to 8 minutes and 100 MB. Switch languages during processing or playback. Results are available for 24 hours. Downloads are time-aligned 44.1 kHz stereo PCM16 WAV; previews are 128 kbps MP3. This is a private development build.

React, Vite and TypeScript power the frontend. FastAPI manages jobs in SQLite. A single CPU worker calls the upstream UVR6 inference pipeline with real progress reporting. **VR6 Baseline (tsurumeso)** is the default; **UVR-MDX-NET Inst HQ 5** is an operator-selectable candidate. Weights are checked on disk and reused by the worker. Audio stays in the configured deployment.

**Run locally** with Docker Compose and Python 3.11+. Run the four commands in the Chinese section from the repository root and visit <http://localhost:8080>. The initial build needs network access. Weights can be staged once or fetched from a private OSS mirror.

**Verify** by uploading an authorized track, comparing the same passage in each preview, downloading both WAV files and refreshing the page. See the [deployment guide](docs/DEPLOYMENT.md) and [validation record](docs/VALIDATION.md).

## Credits / 致谢

音频分离使用 Ultimate Vocal Remover 6 的开源推理代码。感谢 Anjok07、UVR 贡献者及模型作者。SVR uses the upstream code at commit `d0b7d2a99c4dbf75258deb40e17877717621d638`. Models are downloaded separately; their terms are independent of the UVR code license. [Upstream](https://github.com/Anjok07/ultimatevocalremovergui) · [Notices](docs/NOTICES.md)
