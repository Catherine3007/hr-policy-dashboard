# 公网访问部署说明

## 已支持的公网参数

服务现在支持这些环境变量：

- `HOST=0.0.0.0`：允许云服务器或部署平台从公网访问。
- `PORT=8000`：服务端口，很多平台会自动注入 `PORT`。
- `ACCESS_TOKEN=你的口令`：公网点击“刷新数据”时需要输入的口令。
- `DATA_DIR=/data`：数据库保存目录。云服务器建议设置到持久化磁盘。
- `MANUAL_DATA_PATH=/app/data/manual_data.json`：人工兜底数据文件路径，可选。

本机直接运行时仍可使用：

```bash
python3 app.py
```

## 云服务器部署

在服务器安装 Docker 后，在项目目录运行：

```bash
docker build -t hr-policy-dashboard .
docker run -d \
  --name hr-policy-dashboard \
  -p 8000:8000 \
  -e HOST=0.0.0.0 \
  -e PORT=8000 \
  -e ACCESS_TOKEN=换成你的强口令 \
  -e DATA_DIR=/data \
  -v hr-policy-data:/data \
  hr-policy-dashboard
```

然后访问：

```text
http://服务器公网IP:8000
```

建议再配置域名和 HTTPS。公网使用时不要把 `ACCESS_TOKEN` 发给不需要刷新数据的人。

## 平台部署

如果使用 Render、Railway、Fly.io、腾讯云、阿里云等平台，选择 Docker 部署即可。

需要配置环境变量：

```text
HOST=0.0.0.0
ACCESS_TOKEN=换成你的强口令
DATA_DIR=平台提供的持久化目录
```

如果平台自动提供 `PORT`，不要手动固定端口。

## 重要提醒

- 页面展示的数据来自公开官方信息，但“刷新数据”会触发采集任务，公网必须设置 `ACCESS_TOKEN`。
- 如果部署平台没有持久化磁盘，服务重启后 SQLite 数据库可能丢失；页面会重新从人工兜底文件和官方源生成数据。
- 建议使用 HTTPS。不要在纯 HTTP 公网上传输常用密码。
