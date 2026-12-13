# Private development validation / 私有版本验证记录

**2026-12-12.** Real model weights, upstream commit `d0b7d2a99c4dbf75258deb40e17877717621d638`, Linux x86_64, Python 3.12 and CPU inference. No user recordings, paid API or Alibaba Cloud resources were used.

| Model | Four-minute warm separation | Process peak RSS across short + long runs |
|---|---:|---:|
| VR6 Baseline | 104.46 s | 1.96 GiB |
| UVR-MDX-NET Inst HQ 5 | 202.95 s | 1.80 GiB |

Each model ran once on a 240 s fixture made from a repeated generated speech-and-tones mix. Each process was restricted to four logical CPUs, with two Torch threads. The candidates ran on separate four-CPU affinity sets of the same development machine. These timings cover the upstream separation call, including its intermediate WAV writes. They exclude web upload, queuing, MP3 export and user download. They are single observations. Measure the target ECS independently before promising throughput.

**Why the default is VR6 Baseline.** It completed faster here, and UVR6 lists an author and license for the weight. Both candidates also processed an 18 s excerpt from Karissa Hobbs, *Let's Go Fishin'*. Human listening and the planned 20-track target-cloud acceptance set are pending. Candidate authorship and license details are in NOTICES.md.

**Regression fixed during integration.** For inputs not ending at a 1,024-sample hop, the VR baseline can synthesize fewer samples than the source (200 missing from a real 18 s test). SVR now pads the input before inference and crops only the generated padding when writing both final stems. The browser test checks exact exported frame counts. On the separate MDX reference fixture, wrapper and official CLI outputs differed by less than one PCM16 step on both stems (float intermediate vs PCM16 reference).

**API and audio tests.** Eight unittest cases cover input validation/size, actual decoding of four formats including mono, corrupt/overlong input, idempotent submission, one active job per session, race-safe claim/reclaim, stale-attempt fencing, retry, exact-owner access, partial content, preview/download disposition, expiry and cleanup. The OSS signature test covers fixed key, exact length and overwrite restrictions; live OSS credentials and CORS remain a deployment check.

**Browser test.** Chromium called the actual API and worker with no inference stub. The 18 s real-music run took 22.16 s in the worker, 26.7 s through browser verification. Tested file picker, Chinese filename, language switch and refresh during processing, two audio players with position handoff, both downloadable WAVs with exact frame counts, cross-session denial, a 390 px viewport, and invalid desktop drop. Chromium reported no page errors in the completed run. A second browser run uploaded the 240 s WAV: 137.35 s in the worker and 144.8 s from file selection through playback and verification of both downloads. Both WAVs contained exactly 10,584,000 stereo frames. No page errors were reported. Physical iOS/Android and the mainland network remain release tests.

**Build and execution.** Vite production build and TypeScript check passed. A clean Python virtual environment installed the headless worker dependencies and ran the service tests; only the two supported upstream inference paths are claimed. Both local and production Compose configurations passed Docker Compose 2.39.4 config validation. The development host had no Docker daemon. A subsequent private GitHub Actions run built and started all three images with Docker Compose and local object storage. The browser uploaded a 12-second synthesized WAV, observed queue, inference and export stages, verified playback and exact frame counts for both downloads, and reported zero page errors (16.84 seconds end to end). [Container acceptance run](https://github.com/yhouyang02/simplified-vocal-remover-uvr6/actions/runs/49044824955). Actual ECS, HTTPS certificates, OSS direct uploads and real RAM policies need operator acceptance.

## Reproduce / 复验

```sh
# From the repository root, with FFmpeg, ffprobe, Python 3.12 and Node 24.
python -m pip install -r requirements-api.txt numpy==2.3.5 soundfile==0.14.0 httpx==0.28.1
python -m unittest discover -v
(cd web && npm ci && npm run build)

# Run the real browser test against a running private stack.
python -m pip install playwright
python -m playwright install chromium
SVR_TEST_URL=http://localhost:8080 SVR_TEST_AUDIO=/absolute/path/authorized-pcm.wav python -m tests.browser_smoke
```

中文摘要：两个预训练模型都跑通，四分钟合成样本热推理耗时见表。真实歌曲片段走通了上传、推理、双语状态、切轨试听和 WAV 下载。端到端测试也发现并修复了 VR 模型末尾不足一个分析窗时的时长偏差。四分钟样本从浏览器选取文件到验证两份下载共 144.8 秒，其中工作进程耗时 137.35 秒。私有 GitHub Actions 已在干净环境中构建并启动三个 Docker 镜像，浏览器用 12 秒合成片段走完真实分离、试听和两轨下载，全程 16.84 秒。开发机数据仅用于选择首轮默认模型；目标云机实测、多曲目听审和手机真机验收由部署阶段完成。

Music test source: Karissa Hobbs, *Let's Go Fishin'*, distributed in the librosa example collection under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). We excerpted 35–53 seconds, converted channel format, separated stems and encoded comparison MP3s. [Recording source and attribution](https://librosa.org/data/audio/Karissa_Hobbs_-_Lets_Go_Fishin.txt).
