# 缩卷 · 报纸缩微胶片重扫定位

报纸缩微卷盘号和页帧经在线校验后生成经校尺残差及卷盘修订复核的重扫像素单。主要处理断片页、条带方向不一致、校尺重读时均保留待人工定位而不签派。

## 启动和演示

```sh
python3 -m app demo
python3 -m app seed
python3 -m app commands --role operator
python3 -m app call locate-page --role viewer --body '{"issue":"News-1951-09","page":1}'
python3 -m unittest -q
```

Docker 启动使用 `docker compose up -d --build --wait`。Gateway 监听 `http://127.0.0.1:19820`，可用 `GET /health` 探测。`SERVICE_PORT` 可覆盖端口，`SERVICE_DATABASE` 可覆盖本地 SQLite 路径。`./data/service.sqlite3` 为默认本地文件。结束时运行 `docker compose down`；仅需清除本地状态时追加 `-v`。

HTTP 先 `POST /session` 取得短期令牌，然后将 JSON 发送给 `POST /commands/<命令>`。角色和本地演示口令对应 `admin/admin-demo`、`operator/operator-demo`、`viewer/viewer-demo`。详细 HTTP 协议见 [接口说明](docs/http.md)，通用配置见 [.env.example](.env.example)。

## 业务操作

- 三角色均可用 `reels-on-shelf`、`reel-record`、`reel-gaps`、`strip-history`、`strip-record`、`strips-by-pass`、`marker-list`、`inspect-ruler`、`issue-pages`、`locate-page`、`caption-lookup`、`inspect-locate`、`rescan-queue`、`rescan-record`、`station-instructions`。
- 操作员和管理员可用 `record-break`、`capture-strip`、`read-marker`、`ruler-variants`、`ruler-audit`、`catalog-page`、`locate-log`、`plan-rescan`。
- 管理员专用 `register-reel`、`withdraw-reel`、`reject-strip`、`fit-ruler`、`issue-rescan`、`reconcile-rescans`。

[值班交接](docs/shift.md)列出工作流、业务规则和故障分支。实例数据放在 `fixtures/day.json`，业务处理位于 `domain/`，`runtime/` 提供本地 HTTP、授权、审计与 SQLite WAL，`tests/` 包含回归测试。开班抽检的规则与字段见[值班交接的开班抽检一节](docs/shift.md#开班抽检)。

## 运行环境

使用 Python 3.11.2 标准库及 SQLite WAL。Compose 启动 API、Gateway、Worker、存储健康检查和审计五个服务，共用名为 `state` 的持久化卷。自带 `unittest` 测试套件，也可用环境已有的 `pytest -q` 执行。许可见 [MIT LICENSE](LICENSE)。
