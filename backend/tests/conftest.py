"""Integration tests run the real app over HTTP against a real MongoDB replica set.

Set TEST_MONGODB_URI to use yours. A database named twiggy_test_<port> is dropped and recreated.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("TEST_PORT", "8097"))  # Give parallel runs different ports
DB_NAME = f"twiggy_test_{PORT}"
MONGO = os.environ.get("TEST_MONGODB_URI", "mongodb://127.0.0.1:27099/?replicaSet=twiggytest")
os.environ.update(
    MONGODB_URI=MONGO,
    MONGODB_DB=DB_NAME,
    JWT_SECRET="test-secret-that-is-long-enough-for-hs256",
    GEMINI_API_KEY=" ",  # Blank, not empty: Windows drops empty variables and .env would fill the gap
    MCP_URL=f"http://127.0.0.1:{PORT}/mcp",
    SIM_TICK_SECONDS="0.2",
    SIM_STAGE_SECONDS='{"PLACED": 3, "ACCEPTED": 1, "PREPARING": 1, "OUT_FOR_DELIVERY": 1}',
)


@pytest.fixture(scope="session")
def mongo():
    client = MongoClient(MONGO, serverSelectionTimeoutMS=3000, tz_aware=True)
    try:
        client.admin.command("ping")
    except Exception:
        pytest.skip("No MongoDB replica set for integration tests (set TEST_MONGODB_URI)")
    client.drop_database(DB_NAME)
    yield client[DB_NAME]
    client.drop_database(DB_NAME)
    client.close()


@pytest.fixture(scope="session")
def server(mongo, tmp_path_factory):
    log = open(tmp_path_factory.mktemp("server") / "log.txt", "w+")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)],
        cwd=ROOT / "src",
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    url = f"http://127.0.0.1:{PORT}"
    for _ in range(80):
        try:
            if httpx.get(f"{url}/healthz", timeout=1).status_code == 200:
                break
        except httpx.TransportError:
            pass
        if process.poll() is not None:
            break
        time.sleep(0.25)
    else:
        process.terminate()
    if process.poll() is not None:
        log.seek(0)
        pytest.fail("Server did not start:\n" + log.read()[-3000:])
    yield url
    process.terminate()
    process.wait(10)


@pytest.fixture
def new_token(server):
    def make(**profile) -> str:
        body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500} | profile
        r = httpx.post(f"{server}/api/eval/token", json=body)
        assert r.status_code == 200, r.text
        assert list(r.json()) == ["token"]
        return r.json()["token"]

    return make
