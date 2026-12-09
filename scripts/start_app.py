"""Start the local demo without visible helper consoles or changing Windows services."""

import os
import socket
import subprocess
import sys
import time

import httpx

from scripts.local_db import LOCAL, ROOT, start


def launch(args: list[str], port: int, health_path: str, log_name: str) -> None:
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(f"Port {port} is already occupied; no process was replaced")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with (LOCAL / log_name).open("ab") as output:
        process = subprocess.Popen(
            [sys.executable, *args],
            cwd=ROOT,
            stdout=output,
            stderr=output,
            creationflags=flags,
        )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SystemExit(f"Process failed; inspect .local/{log_name}")
        try:
            response = httpx.get(f"http://127.0.0.1:{port}{health_path}", timeout=1)
            if response.status_code == 200:
                print(f"Started process {process.pid} on 127.0.0.1:{port}")
                return
        except httpx.RequestError:
            pass
        time.sleep(0.2)
    process.terminate()
    process.wait(timeout=10)
    raise SystemExit(f"Startup timed out; inspect .local/{log_name}")


def main() -> None:
    start()
    launch(
        [
            "-m",
            "uvicorn",
            "bpium_edu.api.app:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
            "--no-access-log",
        ],
        8000,
        "/health",
        "api.log",
    )
    launch(
        [
            "-m",
            "streamlit",
            "run",
            "streamlit_app.py",
            "--server.address",
            "127.0.0.1",
            "--server.port",
            "8501",
            "--server.headless",
            "true",
        ],
        8501,
        "/_stcore/health",
        "streamlit.log",
    )
    print("Bpium Edu: http://127.0.0.1:8501")


if __name__ == "__main__":
    main()
