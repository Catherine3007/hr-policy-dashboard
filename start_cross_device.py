#!/usr/bin/env python3
import os
import socket
import sys
from pathlib import Path


DEFAULT_PORT = int(os.environ.get("PORT", "8020"))


def find_port(start):
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("0.0.0.0", port))
            except OSError:
                continue
            return port
    raise RuntimeError("没有找到可用端口，请关闭占用端口的程序后重试")


def local_addresses():
    addresses = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            addresses.add(sock.getsockname()[0])
    except OSError:
        pass
    try:
        for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = item[4][0]
            if not address.startswith("127."):
                addresses.add(address)
    except OSError:
        pass
    return sorted(addresses)


def main():
    root = Path(__file__).resolve().parent
    port = find_port(DEFAULT_PORT)
    env = os.environ.copy()
    env["HOST"] = "0.0.0.0"
    env["PORT"] = str(port)
    env.setdefault("REFRESH_AUTH", "none")

    print("\n跨设备模式已准备启动", flush=True)
    print("同一个 Wi-Fi 下，在其他设备浏览器打开：", flush=True)
    addresses = local_addresses()
    if addresses:
        for address in addresses:
            print(f"  http://{address}:{port}", flush=True)
    else:
        print("  请先连接 Wi-Fi，再查看本机局域网 IP", flush=True)
    if env.get("REFRESH_AUTH", "").lower() in ("none", "off", "disabled"):
        print("\n点击刷新数据不需要输入口令。", flush=True)
    elif env.get("ACCESS_TOKEN"):
        print("\n点击刷新数据时使用你设置的 ACCESS_TOKEN。", flush=True)
    print("\n按 Control+C 可停止服务。\n", flush=True)

    os.execvpe(sys.executable, [sys.executable, str(root / "app.py")], env)


if __name__ == "__main__":
    main()
