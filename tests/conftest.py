import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx
import pytest


@contextmanager
def api_process(database_url=""):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {key: value for key, value in os.environ.items() if not key.startswith("BPIUM_")}
    env.update(BPIUM_ENVIRONMENT="test", BPIUM_API_TOKEN="", BPIUM_DATABASE_URL=database_url)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "bpium_edu.api.app:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-access-log",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if process.poll() is not None:
                pytest.fail("Live API exited before startup")
            try:
                if httpx.get(f"{url}/health", timeout=0.5).status_code == 200:
                    break
            except httpx.RequestError:
                pass
            time.sleep(0.1)
        else:
            pytest.fail("Live API startup timed out")
        yield url
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


pytest_plugins = ["tests.db_fixtures"]


@pytest.fixture(scope="session")
def live_api():
    with api_process() as url:
        yield url


@pytest.fixture(scope="session")
def live_db_api(database):
    from scripts.seed_content import seed

    seed(database.owner)
    with api_process(database.settings.database_url.get_secret_value()) as url:
        yield url
