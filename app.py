#!/usr/bin/env python3
import hmac
import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from collector import (
    DB_PATH,
    STATIC_DIR,
    collect_all,
    get_latest_city_metrics,
    get_latest_policies,
    init_db,
)


HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
ACCESS_TOKEN = os.environ.get("ACCESS_TOKEN", "").strip()
REFRESH_AUTH = os.environ.get("REFRESH_AUTH", "token").strip().lower()
REFRESH_INTERVAL_SECONDS = 24 * 60 * 60


def now_iso():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def json_response(handler, payload, status=200):
    body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def text_response(handler, body, status=200, content_type="text/plain; charset=utf-8"):
    encoded = body.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(encoded)))
    handler.end_headers()
    handler.wfile.write(encoded)


def is_local_client(handler):
    return handler.client_address[0] in ("127.0.0.1", "::1")


def request_access_token(handler):
    header_token = handler.headers.get("X-Access-Token", "").strip()
    if header_token:
        return header_token
    auth = handler.headers.get("Authorization", "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def can_refresh(handler):
    if is_local_client(handler):
        return True
    if REFRESH_AUTH in ("none", "off", "disabled"):
        return True
    if not ACCESS_TOKEN:
        return False
    return hmac.compare_digest(request_access_token(handler), ACCESS_TOKEN)


class AppHandler(BaseHTTPRequestHandler):
    server_version = "SocialPolicyDashboard/0.1"

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.serve_static("index.html", "text/html; charset=utf-8")
            return
        if parsed.path == "/api/city-metrics":
            json_response(self, get_latest_city_metrics())
            return
        if parsed.path == "/api/shanghai-employment-policies":
            json_response(self, get_latest_policies())
            return
        if parsed.path.startswith("/static/"):
            name = parsed.path.removeprefix("/static/")
            content_type = "application/octet-stream"
            if name.endswith(".css"):
                content_type = "text/css; charset=utf-8"
            elif name.endswith(".js"):
                content_type = "application/javascript; charset=utf-8"
            self.serve_static(name, content_type)
            return
        text_response(self, "Not found", status=404)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/refresh":
            text_response(self, "Not found", status=404)
            return
        if not can_refresh(self):
            if ACCESS_TOKEN:
                json_response(
                    self,
                    {"ok": False, "error": "刷新数据需要访问口令", "requires_token": True},
                    status=401,
                )
            else:
                json_response(
                    self,
                    {"ok": False, "error": "跨设备刷新未开启；如需免口令请设置 REFRESH_AUTH=none"},
                    status=403,
                )
            return
        result = collect_all(trigger="manual")
        json_response(self, {"ok": True, "refreshed_at": now_iso(), "result": result})

    def serve_static(self, name, content_type):
        safe_name = Path(name).name
        path = STATIC_DIR / safe_name
        if not path.exists() or not path.is_file():
            text_response(self, "Not found", status=404)
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.log_date_time_string(), fmt % args))


def scheduler_loop():
    while True:
        time.sleep(REFRESH_INTERVAL_SECONDS)
        try:
            collect_all(trigger="scheduled")
        except Exception as exc:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute(
                    """
                    INSERT INTO collection_logs(source, result, error, run_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    ("scheduler", "failed", str(exc), now_iso()),
                )
                conn.commit()

def main():
    init_db()
    collect_all(trigger="startup")
    thread = threading.Thread(target=scheduler_loop, daemon=True)
    thread.start()
    server = ThreadingHTTPServer((HOST, PORT), AppHandler)
    if HOST in ("0.0.0.0", "::"):
        print(f"服务已监听所有网卡，公网/内网访问地址取决于部署平台，端口 {PORT}")
    else:
        print(f"打开 http://{HOST}:{PORT} 查看社保与就业补贴仪表盘")
    server.serve_forever()


if __name__ == "__main__":
    main()
