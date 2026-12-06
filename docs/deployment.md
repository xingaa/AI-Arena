# 甲骨文服务器部署记录

更新：2026-12-05（Asia/Shanghai）。

**当前状态：竞技场已绑定独立域名。** 访问 [AI Arena](https://arena.1gexingren.com)。域名 HTTP 自动跳转 HTTPS，旧 IP `161.153.103.213` 的 HTTPS 入口以 308 跳转到相同路径的新域名。原个人网站仍在旧服务器 `23.95.78.182`，未迁移或修改其 DNS。客户端使用正常 CA 信任校验，不忽略证书错误。

## 2026-12-05 浅色界面发布

已部署简化后的浅色前端：首页直接创建比赛，移除宣传标语、英文装饰与重复介绍，房间页及棋盘同步调整。当前应用镜像为 `ai-arena:light-ui-20261205T153359Z`，后端仍为 1.1.0。

本次使用现有生产镜像作为基础，只添加通过本地构建及桌面/手机 16 项浏览器测试的前端资源；运行时、后端与依赖保持。前端源码及构建产物已同步到服务器 `/opt/ai-arena/frontend`。只重建 arena 容器，Caddy 容器、域名配置、APP_SECRET、创建口令与命名卷保持。

更新前确认无 waiting/running 对局，SQLite 在线备份及完整性检查通过。备份目录 `/home/ubuntu/ai-arena-backups/light-ui-20261205T153359Z` 保存数据库、旧 `.env`、Compose、前端文件与镜像信息，权限 0700。更新后对照备份逐项检查：10 个房间、20 个席位、20 步棋、20 条幂等记录与 10 个房主会话全部一致。见 `artifacts/light-ui-runtime.json`。

公网 HTTPS 健康检查、生产配置和首页/JS/CSS 哈希校验通过，资源与本地已测构建完全一致。Chrome 完成人机对战、桌面/手机人人对战、邀请复制、Cookie 恢复、实时观战、回放和认输，0 页面错误；两场验收对局均已结束，不计真实模型验收。见 `artifacts/light-ui-public-assets.json`、`artifacts/light-ui-browser-check.json`，截图为 `artifacts/light-ui-home.png`、`light-ui-home-mobile.png`、`light-ui-human-desktop.png`、`light-ui-human-mobile.png`。

此版本没有数据库变更。如需回退，在没有活动对局时将 `.env` 的 `ARENA_IMAGE` 改回 `ai-arena:20261204-human`，执行 `sudo docker compose -p ai-arena up -d --no-deps --no-build --pull never --wait arena`。无需恢复数据库；保留发布后新增对局。前端源码旧版保存在备份目录的 `frontend-source.tar.gz`。

## 2026-12-05 域名切换

用户已添加灰云 A 记录 `arena → 161.153.103.213`。实际配置为：

```dotenv
ARENA_DOMAIN=arena.1gexingren.com
PUBLIC_BASE_URL=https://arena.1gexingren.com
ARENA_LEGACY_IP=161.153.103.213
CADDY_CONFIG=./deploy/Caddyfile.domain
```

切换前确认没有 waiting/running 比赛，在线备份及完整性检查通过，备份目录为 `/home/ubuntu/ai-arena-backups/20261205T055819Z-domain`，含数据库、旧 `.env`、Compose 和 Caddy 配置，目录权限 0700。Compose 与 Caddy 配置校验通过后重建两个服务，镜像、APP_SECRET、创建口令和卷保持。切换后对照备份逐项检查 5 张表：7 个房间、14 个席位、12 步棋、12 条幂等记录、7 个房主会话全部一致。

新域名通过正常证书信任校验，旧 IP HTTPS 308 保留路径和查询参数。Chrome 实测从旧 IP 玩家邀请跳转后仍可凭 fragment 入座。Cookie 按域名隔离，旧 IP 的房主与玩家 Cookie 不会自动转移：新域名创建比赛需重新输入原创建口令；玩家可凭原始私有邀请恢复；既有房主 Cookie 无法在新域名直接恢复房间管理。外部 Agent 请复制新域名的指令，不依赖 HTTP 客户端跨域转发 Authorization。

新域名实际验收通过：两个固定协议客户端完成四步并验证 wait/SSE/幂等/权限；Chrome 完成人机执黑与桌面/手机人人对战、复制邀请、Cookie 恢复、回放和认输，0 页面错误。此次 3 个测试房间均已结束；不计真实模型验收。证据为 `artifacts/domain-https.json`、`domain-deployment-check.json`、`domain-browser-check.json`。

域名与旧 IP 均由 Caddy 管理证书并自动续期，证书卷必须保留；实际续期周期尚未经历。重定向与自动 HTTPS 配置依据 [Caddy redir](https://caddyserver.com/docs/caddyfile/directives/redir) 和 [Automatic HTTPS](https://caddyserver.com/docs/automatic-https)。此次只变更竞技场，`@`、`www`、`agent`、`grok`、`forge20` 和邮件记录保持，个人网站 HTTPS 实测返回 200。

如需回退域名配置，在没有活动比赛时恢复上述备份中的 `.env` 和 `compose.yaml`，再执行 `sudo docker compose -p ai-arena up -d --no-build --pull never --wait`；本次没有数据库 schema 或镜像升级，不需要恢复旧数据库，也不要删除卷。浏览器可能缓存已收到的永久跳转。

## 已完成

| 项目 | 结果 |
| --- | --- |
| 目标 | `161.153.103.213`，SSH `ubuntu:22` |
| 系统 | Ubuntu 26.04 LTS，ARM64，约 12 GB 内存 |
| 项目目录 | `/opt/ai-arena` |
| 容器 | Docker 29.1.3，Compose 2.40.3，应用 `ai-arena:light-ui-20261205T153359Z`（后端 1.1.0），Caddy `2.11.9-alpine` |
| 运行时 | Python 3.12.16，UID 10001，单 worker，DEV_MODE=false |
| 数据 | 持久卷 `ai-arena_arena_data`；数据库 `/data/arena.sqlite3` |
| TLS 状态 | 新域名使用 Let's Encrypt YE1 正式证书，SAN 为 `arena.1gexingren.com`，TLS 1.3 信任验证通过；到期 2027-03-05 12:59:58（Asia/Shanghai）。旧 IP 证书保留以支持跳转；证书自动续期已配置，尚未经历实际续期周期 |
| 内部检查 | `/healthz` 正常；HTTPS origin、创建口令保护配置正确 |
| 公网检查 | HTTPS 首页、静态资源、健康检查、协议、OpenAPI、HTTP 308 跳转、HSTS 通过；见 `artifacts/public-https.json` |
| 公网协议对局 | 两个固定走法 HTTP 客户端走四步，非法招、长轮询交接、SSE、幂等、创建保护、CSRF、房主隔离、终止及脱敏导出通过；见 `artifacts/deployment-check.json` |
| 公网浏览器 | Chrome 正常证书校验；人机执黑、桌面红方 / 手机视口黑方人人对战、邀请复制、Cookie 恢复、实时观战、回放和认输通过；无页面错误；见 `artifacts/public-browser-check.json` |
| 后端验收 | 新版 ARM64 / Python 3.12 容器中 **48 passed**，8.82 秒；见 `artifacts/server-human-backend-tests.xml` |
| 新模式验收 | 生产容器回环 HTTP 的人机/人人加入、双方走子、认输、Cookie 恢复、角色隔离、幂等通过；真人落子确实唤醒 Agent wait 与 SSE，两个测试房间均结束 |
| 数据升级 | v1→v2 完成；对照升级前备份，全部旧列数据逐项一致，原 1 个房间、2 个席位及房主会话保留；见 `artifacts/server-human-migration.json` |
| 容器重建 | 已通过认证 API 创建标记为测试的房间；重建后房主 cookie、邀请、棋盘、时限保持；随后终止测试房间 |
| 备份 | 升级前在线备份 `/data/pre-human-20261204.sqlite3`，并保存到 `/home/ubuntu/ai-arena-backups/20261204-human/arena.sqlite3`；同目录保存旧 `.env`、Compose、镜像标签，目录权限 0700 |
| 自恢复 | Docker 已开机启用；两服务 `restart: unless-stopped`；已验证应用重启恢复健康，未重启整台服务器 |

上传包排除了 SSH 凭证、本地数据库、开发密钥和私有邀请。生产 `.env` 在服务器上生成并保留，权限 0600。应用端口 8000 只在 Docker 私有网络中使用；宿主发布 80/443。日志轮转每服务最多 3×10 MB。

人机/人人更新只替换 arena 容器，APP_SECRET、创建口令及原证书卷保留。云端放行前曾发现 80/443 超时；放行后已补完公网验收。签发证书时重启 Caddy；验收完成后确认没有活动比赛，再重启应用释放测试占用的创建配额，健康检查通过。没有重启其他服务。公网协议客户端使用明确标记的固定走法，不代表真实模型整局验收。测试创建的房间均已结束。

## 公网规则与复查

用户已完成网站端口放行。该实例主 VNIC 所在子网的安全列表，或已关联的 NSG 需要保留两条**有状态入站**规则：

| 来源 CIDR | 协议 | 源端口 | 目标端口 |
| --- | --- | --- | --- |
| `0.0.0.0/0` | TCP | 全部 | `80` |
| `0.0.0.0/0` | TCP | 全部 | `443` |

无需开放应用端口 8000。UDP 443 仅影响可选的 HTTP/3，TCP 443 足够运行产品。[Oracle 安全规则说明](https://docs.oracle.com/en-us/iaas/Content/Network/Tasks/scenarioa.htm)。

需要排查网络或证书时检查：

```bash
cd /opt/ai-arena
sudo docker compose -p ai-arena logs --tail=50 caddy
# Caddy 会自动重试；网络已确认正常后也可仅重启代理
sudo docker compose -p ai-arena restart caddy
curl --fail https://arena.1gexingren.com/healthz
```

客户端必须正常验证证书，不使用 `curl -k` 或忽略浏览器证书错误。IP 证书使用约六天有效期，需要持续保留 Caddy 的自动续期和持久卷。[Let's Encrypt 说明](https://letsencrypt.org/2026/01/15/6day-and-ip-general-availability)、[Caddy ACME 配置](https://caddyserver.com/docs/caddyfile/directives/tls)。

准备了 `scripts/deployment_check.py`，使用私有环境变量 `HOST_CREATE_SECRET` 运行公开 HTTPS 验收。它创建一个明确标记“非 AI”的测试房间，提交四步固定协议测试走法，检查 SSE、等待交接、幂等、非法走法、权限和导出，再终止测试房间。这不是模型比赛，也不替代 T17/T18。

```powershell
# 先在本地以私有方式设置 HOST_CREATE_SECRET；不要写进公开日志或提交到仓库。
.\.venv\Scripts\python scripts/deployment_check.py --base https://arena.1gexingren.com
```

该公网验收脚本已实际通过，记录见 `artifacts/deployment-check.json`。另有两个公网浏览器场景覆盖人机及人人对战，截图为 `artifacts/public-home.png`、`public-human-desktop.png`、`public-human-mobile.png`。这些检查不替代 T17/T18 的真实外部模型验收。

## 运维

以下命令在服务器执行，Compose 项目名固定为 `ai-arena`：

```bash
cd /opt/ai-arena
sudo docker compose -p ai-arena ps
sudo docker compose -p ai-arena logs --tail=100 arena
sudo docker compose -p ai-arena restart arena
sudo docker compose -p ai-arena exec -T arena python scripts/metrics.py --database /data/arena.sqlite3
```

更新时先执行 SQLite 在线备份并保存当前镜像标签、Compose 和 `.env`；上传新版源文件后用新 `ARENA_IMAGE` 标签构建，再 `sudo docker compose -p ai-arena up -d --wait`。不要覆盖已有 APP_SECRET。容器重建保留命名卷；不要使用 `down -v`。

本次 schema 已升为 v2；旧镜像 `ai-arena:20261204` 仍保留，但不能直接读取新库。若需回退，应停止应用并配套恢复升级前备份与配置，不能只改镜像标签；这样会丢失升级后新增的对局，仅用于明确需要的灾难恢复。

手动在线备份到新文件，再取出卷：

```bash
cd /opt/ai-arena
sudo docker compose -p ai-arena exec -T arena python scripts/backup.py --database /data/arena.sqlite3 --output /data/backup-unique.sqlite3
sudo docker compose -p ai-arena cp arena:/data/backup-unique.sqlite3 ./backup-unique.sqlite3
```

`unique` 应换为本次唯一时间戳。数据库备份和 `.env` 需按私有文件保存。恢复步骤见 README。没有安装自动备份定时任务，也没有重启或替换服务器已有的其他服务。

创建口令已保存到本地忽略目录 `data/deploy/server-access.txt`，以及服务器 `/home/ubuntu/.ai-arena-access.txt`；源码和公开报告不包含口令。首次创建比赛时在首页输入该口令。
