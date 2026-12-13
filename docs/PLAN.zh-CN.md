# 人声与伴奏分离网站｜开发、部署与维护方案

2026 年 12 月 12 日 · 面向中国内地访问 · 金额均为人民币

**中文名**　声呜　·　**英文名**　Simplified Vocal Remover　·　**简称**　SVR　·　**仓库名**　`simplified-vocal-remover-uvr6`

当前实现与实测结果见 [验证记录](VALIDATION.md)，上线步骤见 [部署文档](DEPLOYMENT.md)。以下为立项时的方案及预算。

## 1. 建议与边界

可以做。首版用一个中英双语单页接收上传，阿里云上的 Python 工作进程调用 UVR6 的预训练分离网络。用户只选一次文件，等待后即可分别试听与下载。浏览器只负责上传文件与播放音频，手机也可以用。整个推理过程没有 LLM 或第三方音频 API 调用费。

建议先在杭州按量测试 **x86、4 vCPU、8 GiB、单任务 CPU 推理**，通过后再购买长期实例。这是候选规格。现有证据能确认代码支持该执行路径，不能据此推断四分钟歌曲的实际耗时或峰值内存。首版面向工作室小流量、允许排队的场景。若每月只有几十首且访问零散，见第 6 节的函数计算方案。

## 2. 仓库中真正要用的部分

本次按 UVR6 的提交 `d0b7d2a99c4dbf75258deb40e17877717621d638` 分析。上游同时保留 UVR5。UVR6 已重写，Python 版本要求为 3.11 或以上。README 所列现成桌面安装包以 Windows 为先，Linux 云容器应从源码验证。以下链接固定到审阅版本。

| 源码 | 在网站中的用途 |
|---|---|
| [cli.py](https://github.com/Anjok07/ultimatevocalremovergui/blob/d0b7d2a99c4dbf75258deb40e17877717621d638/uvr6/cli.py) | 有独立的命令行入口，支持列出模型、CPU 模式、重置默认配置、指定输出目录和格式。先用它生成对照结果。 |
| [pipeline.py](https://github.com/Anjok07/ultimatevocalremovergui/blob/d0b7d2a99c4dbf75258deb40e17877717621d638/uvr6/inference/pipeline.py) | `run_separation` 接受任务、路径、模型注册表、元数据和 reporter，可传入模型缓存。长驻 worker 用同一入口，按返回结果确认输出。 |
| [backends/mdx.py](https://github.com/Anjok07/ultimatevocalremovergui/blob/d0b7d2a99c4dbf75258deb40e17877717621d638/uvr6/inference/backends/mdx.py) | 经典 MDX-Net 对重叠音频片段做短时傅里叶变换、网络预测，再用 Hann 窗拼接。默认残差路径由原混音减去预测主轨得到另一轨。支持 ONNX Runtime CPU，取决于运行时开关和片段尺寸是否匹配模型。 |
| [progress.py](https://github.com/Anjok07/ultimatevocalremovergui/blob/d0b7d2a99c4dbf75258deb40e17877717621d638/uvr6/inference/progress.py) | 实现 `ProgressReporter.on_progress(value)` 接收 0–100 进度。推理循环已有回调，不必根据时间猜进度。 |
| [模型目录](https://github.com/Anjok07/ultimatevocalremovergui/blob/d0b7d2a99c4dbf75258deb40e17877717621d638/uvr6/data/model_catalog.json) 与 [模型元数据](https://github.com/Anjok07/ultimatevocalremovergui/blob/d0b7d2a99c4dbf75258deb40e17877717621d638/uvr6/models/metadata.py) | 模型主轨类别、别名、FFT 参数和音量补偿均影响结果。权重与配套表一起固定，切勿按输出顺序猜哪一轨是人声。 |

**模型选择。** 首先验证官方 CLI 示例中的 `UVR-MDX-NET Inst HQ 5`，文件名为 `UVR-MDX-NET-Inst_HQ_5.onnx`。目录将它归为伴奏模型，适合先验证翻唱伴奏，另一轨也要独立试听。以目录中的 `VR6 Baseline | (by tsurumeso)` 作第二候选；该条目列出 MIT 和作者来源。两者均为 UVR 支持的已训练模型。将质量、速度、内存和授权都过关的一款设为后台默认值。首版“自动选择”意味着每次自动使用这个经过验证的默认模型，用户无须选模型，也不需要分析曲风或多模型投票。

**授权。** UVR 自有代码为 MIT，须保留版权和许可文本。上游另行说明模型各有许可，并要求产品采用自己的名称、图标，标明上游贡献。固定版本中 Inst HQ 5 的目录条目未填写 license，不能只凭代码 MIT 判定公开托管或收费使用已获许可。归档作者或下载中心针对具体权重的条款、来源及散列，再确定公开默认模型。对第二候选也核对实际文件与目录指向的作者发布版本。 [仓库许可说明](https://github.com/Anjok07/ultimatevocalremovergui#license) · [第三方声明](https://github.com/Anjok07/ultimatevocalremovergui/blob/master/THIRD_PARTY_NOTICES.md)

## 3. 用户流程与默认输出

| 页面状态 | 页面行为 |
|---|---|
| 上传 | 单一大按钮“选择音频”，桌面可拖入同一区域。接受 MP3、WAV、FLAC、M4A，建议首版每首最多 8 分钟、100 MB。文件选取器的过滤仅作提示，服务端按实际解码结果验证。 |
| 已选中 | 立即上传并显示文件名、上传百分比。上传完成自动提交，无需再按“开始”。同一任务重复确认只入队一次。 |
| 处理中 | 排队时显示前方任务数；解码时显示阶段；分离时显示模型真实进度；生成试听和上传结果时显示“正在导出”。仅在所有结果就绪后显示完成。刷新能在同一浏览器恢复。 |
| 已完成 | 两行分别为“人声”和“伴奏”，各带原生播放器和独立下载按钮。播放另一轨时暂停当前轨并接续相同时间点，方便对比副歌。手机纵向排列。 |
| 异常或过期 | 区分不支持的编码、超长、上传中断、处理失败、结果过期。可恢复时显示重试；过期后可重新上传。 |

下载默认 **WAV、44.1 kHz、立体声、PCM 16-bit**，保留原时间轴，保留用户原始文件名的主体，按下载时的界面语言添加后缀，例如“歌名-人声.wav”或“歌名-vocals.wav”；伴奏对应“伴奏”或“instrumental”。试听单独生成 **128 kbps MP3**，两个播放器只在用户操作时请求音频。用 WAV 下载可直接拖进混音软件，试听则省去拉取两份大文件的等待。上游处理用浮点保留余量，导出前检查峰值；如需防削波，对两轨采用同一增益并记录，不做逐轨响度归一化。对混响、和声或现场声，人声和伴奏之间可能有残留，应以这些难例决定默认模型。

## 4. 技术栈和数据流

| 模块 | 首版选择 | 实施要点 |
|---|---|---|
| 网页 | React、Vite、TypeScript、react-i18next、原生 audio | 单页，无需账号。用 XMLHttpRequest 读上传进度，轮询小 JSON 获取任务状态。静态资源自托管。 |
| 入口与 API | Nginx、FastAPI、Uvicorn | Nginx 提供页面、HTTPS 和 API 反代。API 负责上传签名、任务归属、查询、结果签名；音频直传 OSS。 |
| 状态与调度 | SQLite（WAL）、独立 Python worker | 只在单 ECS 的本地持久卷上使用。事务原子领取一首，带任务租约和心跳，重启后回收过期租约。单进程加载模型，初始并发 1。 |
| 推理与音频 | Python 3.11、UVR6、CPU 版 PyTorch、ONNX Runtime CPU、FFmpeg/ffprobe、libsndfile | 依上游 CPU 依赖构建镜像并固定版本。保留上游需要的导入依赖；先在无显示器 Linux 验证，再决定能否裁剪桌面库。 |
| 存储与交付 | 同地域私有 OSS 标准存储、域名、TLS | 浏览器用限时上传策略；worker 在内网端点读写，试听和下载经签名公网链接。预览域名配置 CORS、Range、正确 MIME，下载响应指定 attachment。 |
| 部署与观察 | Docker Compose、云监控、日志轮转 | 三个服务为 web、api、worker。模型只读挂载。指标记录耗时、峰值内存、队列、失败原因和流量，日志去除上传者文件名及签名 URL。 |

**接口约定**

1. `POST /api/jobs` 创建待上传记录，返回任务 ID、只允许本次对象键的短期 OSS POST 策略和大小限制。匿名所有者由安全会话 cookie 识别。
2. 浏览器直传后调用 `POST /api/jobs/{id}/submit`。API 校验归属、对象存在、大小和版本，经幂等状态转换入队。固定该对象版本或生成不可覆写的工作副本，防止确认后的内容变化。
3. worker 使用 ffprobe 检查实际时长和音轨，限制解码后的样本数、CPU 时间与临时空间，解码到统一采样率。模型、设置和临时目录由服务器指定。按上游标签识别人声/伴奏，检查两轨长度与输入一致，生成两份试听。
4. `GET /api/jobs/{id}` 返回阶段、百分比、排队位置和过期时间。前端每 2 秒轮询，浏览器恢复可见时立即刷新。产物全部校验并写入后，事务性发布该次尝试的清单。不向浏览器暴露部分成功的文件。
5. `GET /api/jobs/{id}/files/{stem}?use=preview|download` 校验会话，再签发短期访问地址。结果保留 24 小时；链接到期但任务仍有效时可重新签发。任务完成即删云端输入和本地中间文件；清理程序回收失败任务和无人确认的上传。OSS 生命周期作兜底。用户音频、临时盘及输出不纳入长期备份。

每个任务有独立目录和尝试编号。暂时性故障自动重试一次，格式错误直接退回；心跳失效的旧 worker 无权覆盖新结果。设置队列上限、同会话活动任务上限和每 IP 速率限制，避免单一用户耗尽算力。 [OSS 直传接口](https://help.aliyun.com/zh/oss/developer-reference/postobject) · [OSS 预览和下载](https://help.aliyun.com/zh/oss/how-to-make-sure-that-an-oss-object-is-downloaded-when-it-is-accessed-by-using-a-custom-domain-name)

## 5. 从开发到上线

| 阶段 | 单人工作量估计 | 可验证的出口 |
|---|---:|---|
| 模型和容器验证 | 1–2 天 | 固定上游提交、CPU 依赖、权重散列、上游模型参数和许可。杭州按量机上从零构建，在禁止外网拉取模型的环境中产出两轨。 |
| 后端与任务队列 | 2 天 | 实现上述接口、工作进程和进度回调。上传中断、重复提交、进程重启、对象过期均可恢复或给出明确信息。 |
| 单页、试听与下载 | 1–2 天 | 桌面拖放、移动文件选择、刷新恢复、两轨试听和下载均通过。验证 iOS Safari、安卓 Chrome 和桌面浏览器；若主要在微信分享，加测内置浏览器的试听与保存流程。 |
| 双语界面与文档验收 | 1 天 | 对齐中英资源键，在上传、排队、分离及试听时切换语言；检查移动端英文排版，并按双语 README 和用户指南逐项复核。 |
| 云部署、压测和验收 | 2–3 天 | 运行下面的测试集。设置清理和账单告警，演练用上一版镜像及模型清单回滚。用中国内地网络完整上传、试听、拖动进度并下载。 |

合计约 **7–10 人日**，域名备案办理和可能的权重许可确认另计。顺序上先做推理实验，可以在投入页面开发之前发现机器选型或音质问题。

**第一天可执行的推理对照。** 在容器内装好锁定版本的上游、CPU 依赖和 ONNX Runtime，将模型放在 `/models/MDX_Net_Models/`，配置配套表。用有权处理的测试混音执行：

```bash
python -m uvr6.cli --models-dir /models list-models
python -m uvr6.cli --models-dir /models separate \
  --method mdx --model "UVR-MDX-NET Inst HQ 5" --cpu --defaults \
  --set is_use_onnx_runtime=true --format WAV --output /work/reference /work/mix.wav
```

检查日志确认实际执行后端和片段配置。生产 worker 对同一输入调用 `run_separation`，与 CLI 对照轨的时长、声道、主次轨标签和音频差值；允许编码或数值舍入误差。将模型、依赖、参数随镜像清单锁定，每次升级重新跑对照。 [上游构建说明](https://github.com/Anjok07/ultimatevocalremovergui/blob/master/docs/BUILDING_FROM_SOURCE.md) · [CLI 说明](https://github.com/Anjok07/ultimatevocalremovergui/blob/master/docs/COMMAND_LINE.md)

**验收建议。** 准备 20 首已获授权的约四分钟歌曲，覆盖清唱、中文流行、密集和声、重混响、摇滚、现场录音，尽量包含已知干声与伴奏的混音。每个候选先听同一批副歌，再比较整曲冷启动、热运行、峰值 RSS、导出时间和重复任务后的内存。记录人声串音、齿音损伤、鼓点和和声残留。分开记录排队、处理和用户下载时间。

可先约定：20 首全部能导出且无内存耗尽；工作进程峰值低于 6 GiB 并记录整机剩余内存；至少 18 首两轨都能用于目标用途；热运行“开始解码至结果可用”P95 ≤ 4 分钟。这些是上线目标。若速度不达标但内存充足，先对比稳定型 4 核和 8 核 CPU；若内存超限，先检查模型缓存、片段、批量和临时数组，再测 16 GiB。若要求一分钟以内或出现持续高峰，再以同一批歌曲实测按需 GPU。

**内地部署顺序。** 先用杭州同地域 ECS 和私有 OSS 内测；正式公开域名按阿里云指引完成 ICP 备案，核对所购资源是否符合备案接入资格。域名解析到 ECS，音频子域绑定 OSS，配置证书、CORS 和签名权限。ECS 用实例角色获取 OSS 访问权限，浏览器仅获得短期签名。镜像、前端资源、已获准托管的权重和元数据预置在国内，线上不访问 GitHub、Hugging Face 或海外字体服务。部署后从内地移动网络验证整个链路。 [阿里云 ICP 备案要求](https://help.aliyun.com/zh/icp-filing/basic-icp-service/product-overview/icp-filing-requirements-for-a-regular-website)

## 6. 维护预算与选型

**方案 A：单台常驻 ECS + OSS。** 推荐给有持续订单、希望维持简单发布流程的工作室。按经济型 e、4 核 8 GiB 的社区参考价 **约 216 元/月** 做算例。系统盘建议起步 40–60 GB，公网仅承载网页与 API；系统盘、轻量公网、域名月摊、备份和日志等合计暂留 **35–95 元/月**。固定预算取整 **250–310 元/月**。该数字是规划估算，地域、续费价、带宽计费和套餐含盘情况都可能改变结果，购买时以同一购物车的总价核对，避免重复计费。OSS 存储及请求另留 1–10 元/月（按短保留期的小规模使用估计）。 [4 核 8 GiB 参考价](https://developer.aliyun.com/article/1712190) · [ECS 官网计费边界](https://help.aliyun.com/zh/ecs/instance-types)

**每首的流量。** 四分钟双声道 44.1 kHz、16-bit WAV 每轨约 42.34 MB，两轨 84.67 MB。128 kbps MP3 每轨约 3.84 MB，两份共 7.68 MB。按每首都完整试听并下载两轨各一次计，共 92.35 MB，约 0.09235 GB（十进制容量估算）。按 OSS 忙时 0.50 元/GB 保守估算，约 **0.046 元/首**。重复播放、二次下载、重试和超长文件会增加外网流量；内网 worker 与同地域 OSS 互传应使用内网端点。 [OSS 外网流量](https://help.aliyun.com/zh/oss/traffic-fees/) · [单价算例](https://help.aliyun.com/zh/oss/user-guide/cost-optimization) · [存储计费](https://help.aliyun.com/zh/oss/understanding-billing/)

| 月完成量 | 用户侧外网流量 | 流量费估算 | 方案 A 云费用/月，含固定项和存储请求预留 |
|---:|---:|---:|---:|
| 100 首 | 约 9.2 GB | 约 5 元 | 约 256–325 元 |
| 1,000 首 | 约 92 GB | 约 46 元 | 约 297–366 元 |
| 3,000 首 | 约 277 GB | 约 139 元 | 约 390–459 元 |

3,000 首一行仅说明账单，不代表单机能够应付相应高峰。例：若实测每首处理 4 分钟，单 worker 满载约 15 首/小时；六人同时提交时，第六首约 24 分钟后才完成。用高峰时段到达率和排队 P95 判断是否加 worker。平台预算不含税费差异、人工、商业模型授权费和购买域名首年的一次性差额。

**方案 B：低频用量的阿里云函数计算 FC。** 若网站平时空闲，改用静态页面、轻量 API 函数、异步推理函数、OSS 与按量任务状态存储（例如表格存储）。大文件仍直传 OSS。固定模型的自定义容器放同地域，最小实例数设 0，限制最大并发，压测须包含冷启动、镜像启动、模型加载、执行超时及异步重试。函数间用持久任务记录交接，不复用 ECS 的本地 SQLite。

按阿里云一阶未折扣单价 0.00011 元/CU，活跃 vCPU 每秒系数 1，内存每 GB 秒系数 0.15。4 vCPU、8 GB 运行 240 秒的单次算例为 `(4 + 8 × 0.15) × 240 × 0.00011 ≈ 0.137 元`；若实际计费时长为 480 秒，约 0.275 元。按 240 秒算例，100 首的**推理活跃资源 + 一轮试听下载**约 18 元，1,000 首约 183 元。两项小计之外，另加 API、状态库、镜像、存储、调用、最低计费及可能的闲置资源费用。240 秒用于演示价格公式，实际 FC 时间须独立测定。若流量只有几十至一百首/月，优先评估这条路线，备案资源资格也单独核对。 [阿里云 FC 计费表](https://help.aliyun.com/zh/functioncompute/pay-as-you-go-billing-methods)

**人工维护。** 小规模稳定后按每月 1–3 小时规划，主要用于查看失败任务、排队和账单，检查删除与备份，更新依赖、证书及模型回归。自行维护可以单列工时；外包若按 150 元/小时预算，则另加 150–450 元/月。此处单价是预算假设。先花 1–2 天取得四分钟歌曲在目标云机上的速度、音质和内存结果，再定月租或按量计费。


## 7. 品牌、语言与仓库交付

**正式命名**

| 用途 | 定稿 |
|---|---|
| 中文界面标题 | 声呜 (SVR) - 基于UVR6算法的人声分离器 |
| 英文界面标题 | Simplified Vocal Remover (SVR) - based on UVR6 |
| GitHub 仓库名 | `simplified-vocal-remover-uvr6` |

**上游署名。** 首页页脚、README 与用户指南的致谢使用同一来源链接。中文写“声呜的音频分离功能基于 Ultimate Vocal Remover 6（UVR6）的开源推理代码。感谢 Anjok07 和 UVR 项目贡献者。”英文写“SVR uses open-source inference code from Ultimate Vocal Remover 6 (UVR6). Thanks to Anjok07 and the UVR contributors.” 发布时保留对应代码的许可与版权声明，并单列实际部署的模型和作者。产品图标采用独立设计。 [上游项目及名称使用说明](https://github.com/Anjok07/ultimatevocalremovergui#license)

**双语 UI。** 页头右侧常驻“中文 / English”，首次优先使用已保存选择，再匹配浏览器首选语言；无匹配时默认简体中文。切换即时更新页面标题、页面 lang 属性、上传区、任务状态、数字与复数、错误提示、试听和下载按钮、无障碍名称及帮助链接。上传请求、任务 ID、轮询和播放器状态独立于语言，切换只更新文案。保留文件名、播放轨、播放位置和播放/暂停状态。使用原生 audio 时，浏览器自带的控件提示可能随系统语言显示；网站自己的操作控件由翻译表控制。

| 中文 | English |
|---|---|
| 选择音频 / 或将文件拖到这里 | Choose audio / or drop a file here |
| 正在上传 / 正在分离 / 正在导出 | Uploading / Separating / Exporting |
| 人声 / 伴奏 | Vocals / Instrumental |
| 下载人声 / 下载伴奏 | Download vocals / Download instrumental |
| 结果已过期，请重新上传 | Your results have expired. Upload the file again. |

**英文开发规范。** 项目自有源代码的变量、函数、类、文件名、注释、docstrings、API 字段、错误码、开发日志、测试名和提交信息全部用英文。例如 TypeScript 使用 `activeStem`，Python 使用 `separate_audio`，API 返回 `AUDIO_TOO_LONG`。所有面向用户的文字存放在 `locales/zh-CN.json` 和 `locales/en.json`；复数使用 i18n 规则，后端返回错误码和参数，前端按语言显示。中文文件名、测试用的中文输入、翻译及用户文档保留原文。

**文档与验收。** 仓库根目录交付 `README.md` 与 `USER_GUIDE.md`。每份文件都提供完整中英文段落和语言导航。两种语言同步维护功能、运行条件、操作、限制、保留期和上游署名；公开时补入实测过的部署命令和实际权重信息。CI 检查两种语言的翻译键、占位符一致及文档相对链接有效。验收至少覆盖上传中、排队中和播放中切换语言，刷新后记住选择，以及中文文件名在英文界面的下载。
