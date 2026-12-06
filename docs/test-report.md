# AI Arena V1 本地验收报告

更新：2026-12-05，Asia/Shanghai。需求依据：[`AI_Arena_V1_PRD.md`](../AI_Arena_V1_PRD.md)。

**结论：本地产品与公网部署交付完成，阶段 0 本地真实双 Agent 短赛已通过；不是已满足全部发布门槛的 V1 正式版本。** 本次 1.1.0 增加人机与人人对战，甲骨文服务器已完成升级、48 项 ARM64 容器后端测试、旧库迁移及新模式验收。用户放行 80/443 后，正式证书签发、公开 HTTPS 与协议/浏览器流程已通过。真实 Codex + Claude Code 默认完整比赛、WorkBuddy 和目标资源容量测试仍未实测。

## 执行环境与结果

| 检查 | 实际结果 | 证据 |
| --- | --- | --- |
| 独立域名 HTTPS / 跳转 | **通过**；`arena.1gexingren.com` 正式证书、TLS 1.3、HTTP→HTTPS、旧 IP 308 保留路径/查询；个人网站仍在原服务器并返回 200 | [`domain-https.json`](../artifacts/domain-https.json) |
| 新域名 Agent 协议 | **通过**；双客户端加入、四步固定走法、wait/SSE、幂等、权限与新域名邀请，测试局已终止 | [`domain-deployment-check.json`](../artifacts/domain-deployment-check.json) |
| 新域名浏览器 | **2 个实际场景通过**；人机执黑、桌面/手机人人对战、复制、恢复、回放、认输；旧 IP 玩家邀请跳转后可入座，0 页面错误；非真实模型测试 | [`domain-browser-check.json`](../artifacts/domain-browser-check.json) |
| Python 后端验收 | **48 passed**；1 条 Starlette TestClient 对 httpx 的弃用提示，不是用例失败 | [`human-backend-tests.xml`](../artifacts/human-backend-tests.xml)，`python -m pytest -q` |
| React/TypeScript 生产构建 | **通过**，Vite 7.3.8；38 模块，JS 约 225 kB / gzip 约 73 kB | `frontend/dist/`，`npm run build` |
| Chrome 桌面 + 手机端 E2E | **16 passed**（8 场景 × 2 尺寸），28.0 秒 | [`human-browser-tests.txt`](../artifacts/human-browser-tests.txt)，`frontend/tests/arena.spec.ts`、`human.spec.ts` |
| 两个独立 Codex 子 Agent | **4 半回合真实短赛通过**；双方各选两招，无逐步人工催促 | [`phase0-real-game.json`](../artifacts/phase0-real-game.json)、双方报告 |
| 两个独立模拟进程 | **4 / 40 / 120 半回合比赛通过**，实际 HTTP，`max_ply` 和棋 | [`phase0-mock.json`](../artifacts/phase0-mock.json)、[`mock-game-40.json`](../artifacts/mock-game-40.json)、[`mock-game-120.json`](../artifacts/mock-game-120.json) |
| 独立裁判交叉验证 | **9 份棋谱 / 368 步通过**；每步合法集合与完整 FEN 相符 | [`independent-rules.json`](../artifacts/independent-rules.json) |
| 真实进程强制结束后恢复 | **通过**；已提交历史、deadline、权限与幂等保持，重启后继续至终局 | [`restart-test.json`](../artifacts/restart-test.json) |
| 5 局并发 / 50 SSE 观众 | **本机目标通过**；HTTP p95 **76.12 ms**，SSE p95 **92.36 ms** | [`load-test.json`](../artifacts/load-test.json) |
| npm 安全审计 | **0 个已报告漏洞**，包含开发依赖；不代表完整安全审计 | [`npm-audit.json`](../artifacts/npm-audit.json) |
| SQLite 在线备份 | **通过**；backup API + integrity_check=ok | `scripts/backup.py`；实际备份放在被忽略的 `data/backups/` |
| Python 3.12 / ARM64 Docker | **48 passed**，Python 3.12.16，8.82 秒；1.1.0 正式容器 UID 10001，健康 | [`server-human-backend-tests.xml`](../artifacts/server-human-backend-tests.xml) |
| 生产旧库迁移 | **通过**；schema 1→2、完整性检查通过，原 5 张表的全部旧列值一致 | [`server-human-migration.json`](../artifacts/server-human-migration.json) |
| 生产人机 / 人人 HTTP 流程 | **通过**；真人落子唤醒 Agent wait 和 SSE、幂等、Cookie 恢复、双方走子、认输；仅回环 HTTP，固定走法，不是模型选招 | [`server-human-flow.json`](../artifacts/server-human-flow.json) |
| 服务器容器重建 / 卷保留 | **通过**；认证房间、邀请、房主 cookie、棋盘和时限保持；随后终止测试房间 | [`server-persistence.json`](../artifacts/server-persistence.json) |
| 公网 HTTPS | **通过**；Let's Encrypt 正式 IP 证书、TLS 1.3、正常 CA 校验、HTTP 308、HSTS、健康检查 | [`public-https.json`](../artifacts/public-https.json) |
| 公网 Agent 协议 | **通过**；固定走法客户端四步、wait 交接、SSE、幂等、非法走法、创建保护、Cookie/CSRF、导出；不是模型对弈 | [`deployment-check.json`](../artifacts/deployment-check.json) |
| 公网真人浏览器 | **2 场景通过**；人机执黑与桌面/手机人人对战，复制、Secure Cookie 恢复、走子、观战、回放、认输；无页面错误 | [`public-browser-check.json`](../artifacts/public-browser-check.json) |

其他环境：Windows，Node **24.14.1**，npm **11.11.0**，Codex CLI `0.173.0-alpha.4.1`。真实棋手实际为 Codex 桌面独立子 Agent，CLI 版本仅为同机已安装工具的版本，不声称棋手由该 CLI 启动。浏览器测试使用本机 Chrome，桌面 1440×1080，手机模拟 iPhone 13 的视口；未使用真机 Safari。

## 阶段 0 实际观察

真实棋局开始于 2026-12-03，通过同机 `http://localhost:8000`，4 半回合开发短赛，单步 600 秒。红黑各自只读取自己的私有邀请，实际 GET 说明、POST join、wait、state、move；Python 仅作 HTTP 传输和证据保存，没有脚本替棋手选招。

| 半回合 | 棋手 | 独立选择 | 接受版本 |
| --- | --- | --- | --- |
| 1 | 红方 Codex | b2e2 | 3 |
| 2 | 黑方 Codex | b9c7 | 4 |
| 3 | 红方 Codex | h0g2 | 5 |
| 4 | 黑方 Codex | h9g7 | 6 |

结果：`finished / draw / max_ply`，无人工逐步催促；双方在终局停止请求。中途新 HTTP 进程使用原 token 再 join，原身份、version、deadline 保持。长轮询观察到无变化返回和对手落子唤醒。双方没有额外联网审批提示；客户端观察到约 2 秒的 localhost 连接开销，因此“20 秒长轮询”的端到端观测约 22 秒，不能将连接开销当成服务端多等 2 秒。后续测试使用 IPv4 回环地址以避免该开销。

- [红方脱敏报告](../artifacts/phase0-red-report.json)
- [黑方脱敏报告](../artifacts/phase0-black-report.json)
- [未经改写的真实短赛棋谱](../artifacts/phase0-real-game.json)

两个棋手来自同一 Codex 账号的两个独立模型任务，**不等同于 Codex + Claude Code 的默认完整赛 T17**，也没有验证任务额度耗尽后的恢复或公网网络权限。

## PRD 验收矩阵

| ID | 状态 | 覆盖与限制 |
| --- | --- | --- |
| T01 创建/复制 | 通过 | 独立 256 位红黑凭证、32 初始棋子、动态指令剪贴板、公开快照无凭证 |
| T02 加入/启动 | 通过 | waiting→running，红先，重复 join 不重启、不改变身份 |
| T03 坐标/FEN | 通过 | b2e2→b9c7，ply、行棋方、FEN 正确；额外修复并回归无吃子计数 |
| T04 真实行棋规则 | 通过（测试覆盖范围内） | 马腿、象眼、不过河、炮架、九宫、过河兵、飞将、自陷将军；perft 44/1920/79666；独立裁判交叉验证 |
| T05 将死/困毙 | 通过 | 独立固定局面，禁止吃将帅，无合法招方负；无生产摆棋入口 |
| T06 重复/步数 | 通过 | 第三次同布局同行棋方计入初始；max_ply；将死/困毙优先于上限 |
| T07 权限 | 通过 | 未加入、错误阵营、无凭证、跨房 token、房主/席位隔离拒绝 |
| T08 幂等 | 通过 | 同 ID 同正文返回原接受信息，内容变化 409；终局后重放不再落子 |
| T09 并发 | 通过 | 同版本两提交最多接受一条；同 ID 并发仅一次落子 |
| T10 等待 | 通过 | 变更/自己回合/终局唤醒，无变化超时；重复挂起 429；TCP 断连释放席位 |
| T11 时间边界 | 通过 | 注入时钟，deadline 前可提交，等于边界超时；加入过期只结算一次 |
| T12 断连/重启 | 通过 | 原 token 恢复；实际强制终止专用服务后重启，历史/deadline/幂等/邀请保留；未模拟硬件掉电 |
| T13 观战/回放 | 通过 | SSE 真实断开重连获最新快照；回放中收到新招保持游标；可返回直播 |
| T14 输入/安全 | 通过 | 浏览器将恶意 HTML/comment 作为文字；异常/越权 token、16 KiB body、长度、限流、CSRF 防护；脱敏文件扫描 |
| T15 终止/认输/重开 | 通过 | 原局终局不可逆、原因准确；重开新房间与凭证；浏览器确认终止 |
| T16 模拟完整赛 | 通过 | 两个独立 OS 进程 HTTP 对局，完整 120 半回合；另有浏览器双 HTTP 客户端驱动观战终局 |
| T17 Codex+Claude Code 完整赛 | **未测试，发布门槛未满足** | 未发现 Claude Code，用户暂未提供；不能以两个 Codex 短赛或模拟赛替代 |
| T18 WorkBuddy 兼容 | **未测试** | 未提供可用工具环境，不宣称已支持 |
| T19 并发/资源 | 本机通过，部署环境待测 | 5 局×10 观众，400 HTTP 样本、2,000 更新样本；连接上限/释放另测。未在 1–2 vCPU / 1–2 GB 主机上压测 |
| T20 Cookie 丢失 | 通过 | 丢失房主 cookie 不能恢复邀请/管理；玩家仍可凭自己的 token 恢复 |

## 实际发现并修复的问题

人机迭代浏览器测试发现并修复：在同一玩家页面重新打开原邀请时，浏览器只更新 fragment，不重新挂载 React。原先只在初始化读取 token，导致 Cookie 丢失后恢复表单不出现。增加 hashchange 接收和即时清理 fragment，原失败场景在桌面、手机及红/黑两侧均通过。

1. **50 路观战触发写锁争用**：原公开快照使用 BEGIN IMMEDIATE；压测发现 `database is locked`。改为 WAL 并发只读快照，真正写操作在单实例写队列中串行。修复后 5 局 50 观众全部终局，最终 p95 如上。
2. **FEN 无吃子计数错误**：独立规则库发现兵卒前进误清零。核对[象棋 FEN 规范](https://www.xqbase.com/protocol/cchess_fen.htm)后改为仅吃子清零，补回归测试，实际重新运行所有受影响模拟赛及压测。旧证据见 [`known-issues/`](../artifacts/known-issues/README.md)，未修改历史真实棋谱冒充修复后测试。
3. **惰性超时结算的 SSE 通知**：读接口可能先于后台任务结算，原事件通知会延迟。按已提交 version 唤醒订阅者，不对同版本反复广播；真实 SSE 测试覆盖。
4. **Vite 开发依赖漏洞**：首次 npm audit 发现旧版 Vite 的已知问题，升级锁定到 7.3.8 后再审计，0 报告漏洞。
5. **浏览器测试标题空白匹配**：标题换行产生可访问名称空格，原精确字符串不匹配；修正测试选择器后复制、重开完整流程通过。
6. **运行环境限制**：pip/npm 网络、子进程、pytest 临时目录和 TCP 部分操作被沙箱拒绝，经正常审批运行。一次自动审批因额度不足无法执行，用户续接后重试成功。npm 官方仓库元数据流超时，安装采用 npm 镜像及锁文件完整性校验；审计仍查询官方 npm。

## 独立校验与性能边界

独立库为 `windshadow233/python-chinese-chess` commit `543d3d11b0cf49f298429957ee66113a5e4ba1b0`，仅安装到 `data/rules-oracle-venv`。产品代码没有复制该库源码，runtime requirements 和 Docker 镜像不包含它；不调用选招引擎，也不采用它的和棋判定。仅对**已有**棋谱检查走法合法性、合法集合及 FEN。

压测客户端使用测试配额允许同一 IP 建立 50 流；正常生产仍每 IP 最多 5、每房最多 20，测试另行验证配置上限与连接释放。SSE 延迟从客户端提交开始计算至观众收到对应 version，包含服务处理/本机传输，不含 AI 推理。报告没有声称能测量模型 token 用量，也没有将本机 p95 当作公网承诺。

## 截图与交付物

- [首页桌面](../artifacts/home-desktop.png) / [手机](../artifacts/home-mobile.png)
- [人人对战桌面](../artifacts/human-red-desktop.png) / [手机](../artifacts/human-red-mobile.png)；[人机执黑桌面](../artifacts/human-ai-black-desktop.png) / [手机](../artifacts/human-ai-black-mobile.png)
- 公网实测：[首页](../artifacts/public-home.png) / [真人桌面](../artifacts/public-human-desktop.png) / [真人手机视口](../artifacts/public-human-mobile.png)
- [房主管理桌面](../artifacts/host-desktop.png) / [手机](../artifacts/host-mobile.png)
- [观战桌面](../artifacts/arena-desktop.png) / [手机](../artifacts/arena-mobile.png)；观战截图故意保留 XSS 测试文字，用于证明文本转义，非真实模型身份
- [README](../README.md)、[HTTP 协议](agent-protocol.md)、[架构说明](architecture.md)、[开发进度](progress.md)
- [Dockerfile](../Dockerfile)、[Compose](../compose.yaml)、[Caddy HTTPS 配置](../deploy/Caddyfile)、[环境变量示例](../.env.example)、[CI](../.github/workflows/ci.yml)

私有邀请、DB、备份、开发密钥与日志目录均被 Git/Docker 排除；对公开 JSON/文档进行实际私有 token 比对，未发现泄漏。CI 配置已写入但尚未在远程 GitHub runner 执行。

## 尚未完成的发布门槛

1. 有权限的真实 Codex + Claude Code 默认 120 半回合对局，含原会话中断恢复，保留真实版本与人工干预记录。
2. WorkBuddy 替换一方的兼容性短赛。
3. 真实外部模型经公网工具的授权、持续运行与恢复。公网 HTTPS、SSE 代理及固定走法 HTTP 客户端连通性已通过；证书自动续期尚未经历实际周期。
4. 1–2 vCPU、1–2 GB 环境的容量/性能实测；操作系统或硬件掉电时的恢复演练。

这些缺项已按用户确认保留，没有用模拟成功或静态演示替代。
