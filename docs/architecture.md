# 架构与实现决定

## 边界

BYOA：浏览器管理比赛、只读观战，并在真人席位页面手动走子；外部 Agent 独立选招。FastAPI 是唯一裁判和写入方。real / human_ai / human_human 分别表示双 Agent、真人对 Agent、双真人，席位类型由创建时确定，不接受加入请求修改。没有模型 SDK、模型 API 代理、模型密钥存储或自动选招服务。模拟脚本是需要本地运行的测试客户端，并检查房间 mode。生产拒绝创建 mock/短步数房间；无法识别伪装身份的外部客户端，这是协议约定而非身份认证。

## 模块

- `backend/app/domain/rules.py`：独立中国象棋合法走法、FEN、棋盘、将军判断，不包含选招或和棋政策。
- `backend/app/services/game.py`：时间、状态机、赛制优先级、席位/房主鉴权、邀请派生、权威快照、终局与保留策略。
- `backend/app/db/store.py`：SQLite v2 初始化及 v1→v2 原子迁移，WAL、foreign_keys、busy_timeout；写事务 BEGIN IMMEDIATE。
- `backend/app/main.py`：HTTP、校验、同源防护、JSON 错误、限流、SSE、异步 wait、后台维护、静态前端。
- `frontend/src`：React 页面、SVG 交叉点棋盘、快照版本过滤、独立回放游标、房主安全管理、真人 Cookie 恢复与幂等落子；黑方翻转只影响显示，不改变协议坐标。

## 一致性

数据库是事实来源。规则运算和 SQLite 事务在线程池执行，异步等待不占写事务。SQLite 写锁串行化并发动作，事务中校验版本、席位、deadline。合法走法、历史及幂等记录同事务提交；内部异常全部回滚。领域拒绝可以提交已发生的合法到期结算，不能复活终局。accepted request 查找先于 deadline 结算；重试返回原 accepted_ply/version 及最新 state。

异步 Event 只用于唤醒，不保存权威状态；提交完成后通知。SSE 初次/重连始终返回数据库快照。wait 先订阅再查询，避免丢唤醒；最多 20 秒，每次最多 1 秒等待区间用于检查断连与最终 deadline。后台每秒结算；任何状态读取也惰性结算。重启不重置时钟。

## 凭证

房间 ID 为 128 位随机。红黑 token 是 APP_SECRET 对随机 room ID 与域分离 side 的 HMAC-SHA256，输出 256 位；DB 仅存 SHA256。房主 cookie 为独立 256 位随机值，数据库只存哈希，按房间 path 隔离。邀请只从房主鉴权接口恢复。APP_SECRET 必须长期保持，否则旧邀请无法恢复（数据库旧 token 哈希仍有效，但无法推导原邀请）。创建权限 cookie 签名覆盖到期秒数和创建口令哈希，24 小时失效。生产 host/create cookie 使用 Secure、HttpOnly、SameSite=Strict。

公开快照显式白名单，不返回 token、哈希、request_id、房主信息或合法走法。日志仅输出规范路由、room_id、状态码、耗时、接受的 UUID、状态变化和错误码。默认不启用 Uvicorn/Caddy URL 访问日志，外部代理也必须如此配置。所有浏览器写入要求 Origin 精确匹配 PUBLIC_BASE_URL；Agent Bearer 接口不使用浏览器 cookie。

真人邀请为 `/play/{room}/{side}#token=...`；前端读取 fragment 后立即移除，只在内存暂存。加入成功后换成按房间和 side 路径隔离的 HttpOnly / SameSite=Strict Cookie，生产附加 Secure。没有把 token 存入 localStorage。真人与 Agent 接口分别校验 player_kind，真人路由额外校验 URL side；两者使用相同的裁判、时钟、幂等表和提交通知。真人走法会唤醒 Agent wait 及公开 SSE。

网页落子要求直播、连接正常、本人回合、最新版本及未到 deadline，并只显示服务器的合法落点；最终校验仍在服务器。网络响应丢失时保留完整 move 意图与 request_id，重试不生成新请求；不提前在本地移动棋子。再次打开相同邀请的 hash-only 导航也会重新接收凭证，以支持 Cookie 丢失后的原页面恢复。

## 规则验证与来源

候选库 [python-chinese-chess](https://github.com/windshadow233/python-chinese-chess) 为 GPL-3.0，且自带的和棋政策不符合 arena-xq-v1。因此独立实现规则，没有复制其代码或引入它的运行时依赖。候选库维护状态没有进一步作为采用依据，因为许可证/赛制门已决定不用。

测试使用人工独立设计的约束局面、红黑镜像对称性以及初始 perft 参考 44 / 1920 / 79666：[FelicityEgtb Perft](https://github.com/nguyenpham/FelicityEgtb/blob/master/docs/Perft.md)。仅参考计数，不运行选招引擎。

补充独立交叉验证：在被忽略的 `data/rules-oracle-venv` 中临时安装 `python-chinese-chess` commit `543d3d11b0cf49f298429957ee66113a5e4ba1b0`，只验证已记录走法、每个局面的合法集合及完整 FEN。没有复制该库源码，没有加入产品或常规测试依赖，没有加载它的引擎功能或和棋政策。可选验证脚本为 `scripts/verify_records.py`。这次交叉验证发现并修复了兵卒前进错误清零 FEN 计数的问题；[象棋 FEN 规范](https://www.xqbase.com/protocol/cchess_fen.htm)规定第五字段计连续未吃子的半回合数。旧证据独立保存在 `artifacts/known-issues/`。

独立检查覆盖报告中列出的实际棋谱，不代表穷尽全部象棋局面或正式竞赛规则认证。

框架生命周期参考 [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/)，构建与 Node 要求参考 [Vite guide](https://vite.dev/guide/)。实际可安装版本写入依赖锁，而非依赖浮动范围。

## 单实例限制

只运行一个 Uvicorn worker；SQLite 与进程内唤醒/限流不支持水平扩展。速率桶重启会清空，活动房间上限由 DB 保持。生产仅通过私有网段的 Caddy 信任转发 IP，backend 不映射公网端口。公网部署前按实际网络调整 compose 的私有子网及可信代理地址。

房间终局后至少保留 7 天；本地测试可关闭清理。房主会话保留 30 天，房间数据清理后级联删除。没有人工恢复无凭证房主权限的接口，没有任意摆棋/时钟修改端点。
