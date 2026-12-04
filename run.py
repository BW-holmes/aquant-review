"""在本机同时启动 FastAPI 与 Streamlit，Ctrl+C 关闭两个进程。"""
import argparse
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent


def free_port(port):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise SystemExit(f"端口 {port} 已被占用。可用 --port 和 --api-port 另选本机端口。") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8501)
    parser.add_argument("--api-port", type=int, default=8000)
    args = parser.parse_args()
    if args.api_port == args.port or not all(0 < p < 65536 for p in (args.api_port, args.port)):
        parser.error("请使用两个不同的有效端口。")
    for port in (args.api_port, args.port):
        free_port(port)
    api_url = f"http://127.0.0.1:{args.api_port}"
    env = {**os.environ, "AQUANT_API_URL": api_url, "AQUANT_WEB_PORT": str(args.port), "PYTHONUNBUFFERED": "1"}
    processes = []
    try:
        backend = subprocess.Popen([sys.executable, "-m", "uvicorn", "review.api:app", "--host", "127.0.0.1",
                                    "--port", str(args.api_port)], cwd=ROOT, env=env)
        processes.append(backend)
        deadline = time.monotonic() + 80
        with httpx.Client(trust_env=False, timeout=2) as client:
            while time.monotonic() < deadline:
                if backend.poll() is not None:
                    raise SystemExit("后端启动失败，请查看上方错误。")
                try:
                    if client.get(api_url + "/health").json().get("service") == "aquant-review":
                        break
                except (httpx.RequestError, ValueError):
                    pass
                time.sleep(0.3)
            else:
                raise SystemExit("后端启动超时。")
        web = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py", "--server.address", "127.0.0.1",
                                "--server.port", str(args.port)], cwd=ROOT, env=env)
        processes.append(web)
        print(f"复盘台 http://127.0.0.1:{args.port}  |  API 文档 {api_url}/docs", flush=True)
        while all(p.poll() is None for p in processes):
            time.sleep(0.5)
        return next((p.returncode for p in processes if p.returncode is not None), 0)
    except KeyboardInterrupt:
        return 0
    finally:
        for child in reversed(processes):
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    sys.exit(main())
