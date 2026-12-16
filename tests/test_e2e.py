"""Запуск Uvicorn отдельным процессом на временной базе PostgreSQL."""

import socket
import subprocess
import sys
import time

import httpx

from examples.e2e import scenario


def test_http_scenario(database):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--port", str(port)]
    )
    try:
        for _ in range(100):
            try:
                if httpx.get(url + "/health").status_code == 200:
                    break
            except httpx.ConnectError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Uvicorn не запустился")
        scenario(url)
    finally:
        server.terminate()
        server.wait(timeout=10)
