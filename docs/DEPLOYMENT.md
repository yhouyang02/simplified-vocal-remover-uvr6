# Deployment and acceptance / 部署与验收

## 中文

**本地二次验证。** 在可信机器安装 Docker Engine/ Desktop、Compose v2 和 Python 3.11+，按 README 启动。开 http://localhost:8080/api/health 应看到 `{"status":"ok"}`；用 `docker compose ps` 同时确认 worker 健康。首次可能需要几分钟构建镜像。API 与 worker 使用同一个 Docker 本地卷，一个宿主机运行一个 worker。

1. 选一首你能判断音质的翻唱或混音，记下副歌时间码。上传后切换 English，再切回中文；上传完成后刷新页面，应回到同一任务。
2. 在两个播放器之间切换，应从同一位置继续，之前的一轨暂停。检查人声齿音、伴奏残留主唱、和声去留。下载人声和伴奏到 DAW；起点、时长应一致。
3. 在手机文件管理器选中文文件名的 MP3/M4A，检查试听、拖动、保存和刷新。另用隐私窗口打开原任务的 API 地址，应返回 404。
4. 云端发版前，用 20 首获准使用的约四分钟曲目记录冷启动/热运行、排队与导出时间、峰值内存及听审结果。建议验收目标为 20 首都完成、18 首两轨可用、热运行处理耗时 P95 ≤ 4 分钟。使用报告记录真实条件。

**杭州 ECS 上线步骤（由项目经理执行）。**

1. 内测先购买按量 Linux x86_64 ECS，4 vCPU / 8 GiB、40–60 GB 云盘起测。安装 Docker Engine 和 Compose 2.24.4+；生产覆盖文件使用 ports 的 override 语法。先限制管理入口，按需开 80/443，预设账单提醒。已有域名完成备案和接入核验后再对外开放。 [备案要求](https://help.aliyun.com/zh/icp-filing/basic-icp-service/product-overview/icp-filing-requirements-for-a-regular-website)
2. 创建杭州私有标准 OSS bucket，阻止公共读写；本版使用从未开启版本控制的 bucket，使上传的 `x-oss-forbid-overwrite` 生效。模型放入 `models/VR_Models/vr6_baseline_tsurumeso.pth`，永久保留；输入与结果位于单独的 `jobs/` 前缀，设置 2 天生命周期作为清理兜底。应用在结果发布后删除输入，24 小时到期后拒绝访问并清理产物。模型目录排除在自动清理规则外。
3. 绑定已备案的音频子域到 OSS，配置 CNAME、HTTPS 和只允许应用 origin 的 CORS。允许 GET、HEAD、POST；允许 Range、Content-Type 等必要请求头，暴露 Accept-Ranges、Content-Range、Content-Length、ETag。客户端直传和试听下载走该域名，worker 通过杭州内网端点读写。 [OSS 预览与下载](https://help.aliyun.com/zh/oss/how-to-make-sure-that-an-oss-object-is-downloaded-when-it-is-accessed-by-using-a-custom-domain-name)
4. 给 ECS 绑定实例 RAM 角色（使用 IMDSv2），允许读取 models/*，列举及读写删除 jobs/*。桶级 ListObjects 按 jobs/ 前缀约束。禁止公开 ACL 和前端长期密钥。将 `.env.example` 复制为 `.env`，设 `SVR_STORAGE=oss`、`SVR_SECURE_COOKIE=1`、`SVR_OSS_REGION=cn-hangzhou`、`SVR_OSS_BUCKET`、`SVR_OSS_ROLE` 和 `SVR_OSS_PUBLIC_ORIGIN=https://音频子域`。应用域名 A 记录指向 ECS；证书及密钥放在宿主机 tls/fullchain.pem、tls/privkey.pem。
5. 先在有依赖访问条件的 Linux amd64 构建机执行 `docker compose build`；用私有阿里云 ACR 或下方离线命令分发已构建镜像。ECS 上无需从 GitHub 或 Python、npm 公网源取依赖。部署前将同一 Git 提交的 compose、deploy 和环境模板放到宿主机。
6. 按下方命令预置并校验模型，再启动生产服务。音频入口与 worker 共享持久卷；权重以只读卷提供给工作进程。静态页与 API 均自托管。TLS 证书续期后执行 `docker compose exec web nginx -s reload`。
7. 从中国内地移动网络验证首页、上传、排队、两轨试听、拖动与下载；检查 OSS CORS、Content-Disposition、无权访问和 24 小时过期。观察真实请求费用、worker 日志和磁盘。未经设备/备案/账单验收保持私测。QQ 群开始时保留串行 worker、限制每会话 1 个活动任务、每来源 IP 每小时 20 次，总队列 24 个。共享网络有可能共用 IP，按实测再调整。公测数据只保存任务 ID、阶段、耗时与错误码。

```sh
# Build host, then transfer svr-images.tar privately to the server.
docker compose build
docker save svr-api svr-worker svr-web -o svr-images.tar

# ECS host, in the release directory, after filling .env and tls/.
docker load -i svr-images.tar
mkdir -p models
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" -v "$PWD/models:/stage" api python -m scripts.fetch_model --from-oss --directory /stage
docker compose -f compose.yaml -f compose.production.yaml up -d --no-build
docker compose ps
docker compose logs --tail 50 worker
```

**回滚与维护。** 每个发布版本将三个镜像和代码以提交号一同归档。升级前停接新任务，等待队列清空，然后停止服务，备份 SQLite（包含 WAL/SHM 或使用 sqlite3 backup），不要将用户音频归档。回滚时载入前一版本镜像和对应 compose 并恢复兼容的数据库。不要为常规升级执行 `docker compose down -v`。每周确认清理、磁盘和告警，每月核对成本，证书到期前续签。域名、备案、RAM 和生产账单均由项目经理控制。

## English

1. For local acceptance, follow the README, check /api/health and worker health, and upload a familiar song. Switch languages, refresh after upload, compare a chorus in the two players, and import both WAV files into your DAW. Verify matching timing. Test Chinese filenames, seeking and saving on a physical phone. An unrelated private window must not read a job.
2. In Hangzhou, start with a Linux x86_64 ECS with 4 vCPUs, 8 GiB RAM and 40–60 GB disk. Install Docker and Compose 2.24.4+. Set a billing alert, restrict administrative access and open 80/443 as needed. Complete applicable mainland domain filing before public access.
3. Create a private same-region OSS bucket with versioning never enabled. Upload the verified model under models/VR_Models/vr6_baseline_tsurumeso.pth. Apply a two-day lifecycle backstop only to jobs/. Bind an HTTPS media CNAME; permit the application origin in CORS for POST, HEAD, GET and Range requests. Expose Content-Range, Accept-Ranges, Content-Length and ETag.
4. Attach an ECS instance role with IMDSv2. Grant read-only access to models/* and read/write/delete/list access for jobs/*. Copy .env.example to .env and set the OSS settings listed above, SVR_STORAGE=oss and SVR_SECURE_COOKIE=1. Set the application A record and install the certificate chain and private key in tls/. Browser requests receive short-lived signed access; the worker uses the internal OSS endpoint.
5. Build all three amd64 images on a machine with access to upstream dependencies. Transfer via private ACR or run the image archive commands above. Run the model installer with --from-oss once per revision, then start the production Compose configuration. Verify the certificate renewal process and reload nginx after renewals.
6. From a mainland mobile connection, verify a full job, CORS, file expiry, private links and billing. For acceptance, test 20 authorized four-minute tracks, record cold/warm runtimes, wait time, memory and listening notes. Suggested gates are 20 successful jobs, 18 usable pairs and warm processing P95 at most four minutes.
7. Retain versioned images plus matching code. Drain work before upgrades, back up SQLite consistently and preserve data volumes on rollback. Monitor disk, failures and queue age, check deletion and billing, and renew certificates. Begin limited invitation testing before broad release.
