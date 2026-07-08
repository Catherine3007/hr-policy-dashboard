# 社保缴费与上海就业补贴政策看板

这是一个本地可运行的网页原型，用 Python 标准库实现服务、SQLite 数据库、每日刷新和原生网页。

## 启动

```bash
python3 app.py
```

打开：

```text
http://127.0.0.1:8000
```

## 公网访问

本项目已支持公网部署。公网运行时建议至少设置：

```bash
HOST=0.0.0.0 ACCESS_TOKEN=换成你的强口令 python3 app.py
```

公网部署建议使用 Docker，并配置 HTTPS、访问口令和持久化数据目录。详细步骤见 `DEPLOY_PUBLIC.md`。

## 跨设备操作

如果手机、平板、另一台电脑和这台电脑在同一个 Wi-Fi 下，可以运行：

```bash
python3 start_cross_device.py
```

启动后终端会显示类似这样的地址：

```text
http://192.168.1.23:8020
```

在其他设备浏览器打开这个地址即可查看和操作。默认点击“刷新数据”不需要输入口令。

默认跨设备模式不需要刷新口令。如果你希望重新开启刷新保护，可以这样启动：

```bash
REFRESH_AUTH=token ACCESS_TOKEN=换成你的强口令 python3 start_cross_device.py
```

如果设备不在同一个 Wi-Fi，推荐安装 Tailscale。电脑和手机都登录同一个 Tailscale 账号后，再运行 `python3 start_cross_device.py`，用电脑的 Tailscale IP 加端口访问即可。

## 数据说明

- 页面会在启动时刷新一次，服务持续运行时每 24 小时刷新一次。
- 上海就业补贴政策会在刷新时自动检索上海人社和上海市政府官方页面，覆盖政策、通知、问答、办事指南、政策清单等类型。
- 政策检索重点关注一次性扩岗补助、一次性吸纳就业补贴、稳岗返还/稳岗补贴、就业见习补贴、职业技能提升补贴等，并只展示 2023 年以来的记录。
- 点击“刷新数据”后，如果发现新增或内容更新，页面顶部会提示新增/更新数量；没有变化时会提示已完成官方源检查。
- 政务网站可能限制脚本访问；采集失败时会保留已有数据，并在页面显示“待核验”。
- 可以编辑 `data/manual_data.json` 录入已人工核验的官方数据和来源链接，字段格式参考 `data/manual_data.example.json`。

## 接口

- `GET /`：仪表盘页面
- `GET /api/city-metrics`：城市指标数据
- `GET /api/shanghai-employment-policies`：上海就业补贴政策
- `POST /api/refresh`：手动刷新；本机可直接使用，公网需要 `ACCESS_TOKEN`
