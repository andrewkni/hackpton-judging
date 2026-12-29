"""Run the local API and optional production proxy in isolated processes."""
import os
import shutil
import socket
import subprocess
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT.parent / "backend"
FRONTEND = ROOT.parent / "frontend"
PYTHON = BACKEND / ".venv/bin/python"
LOCUST = ROOT / ".venv/bin/python"
API = "http://127.0.0.1:8001"
PROXY = "http://127.0.0.1:3001"


def build_frontend(destination):
    # Rewrites bake API_ORIGIN into the build. Preserve the developer's .next directory.
    shutil.copytree(FRONTEND, destination, ignore=shutil.ignore_patterns(
        ".next", "node_modules", ".env*", "*.tsbuildinfo"))
    (destination / "node_modules").symlink_to(FRONTEND / "node_modules", target_is_directory=True)
    subprocess.run(["npm", "run", "build"], cwd=destination, check=True,
                   env=dict(os.environ, API_ORIGIN=API, NEXT_TELEMETRY_DISABLED="1", NODE_ENV="production"))


@contextmanager
def process(command, **kwargs):
    proc = subprocess.Popen(command, **kwargs)
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def wait_ready(client, running):
    import httpx

    for _ in range(150):
        if any(proc.poll() is not None for proc in running.values()):
            raise RuntimeError("Benchmark server stopped during startup")
        try:
            if client.get("/api/organizer-accounts/session", timeout=1).status_code == 401:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.1)
    raise RuntimeError("Benchmark servers did not become ready")


@contextmanager
def servers(env, frontend):
    import httpx

    for port in ([8001, 3001] if frontend else [8001]):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", port))
    with ExitStack() as stack:
        api = stack.enter_context(process(
            [PYTHON, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8001",
             "--workers", "1", "--no-access-log", "--timeout-keep-alive", "15"], cwd=BACKEND, env=env))
        running = {"api": api}
        client = stack.enter_context(httpx.Client(base_url=API, trust_env=False, timeout=30))
        wait_ready(client, running)
        if frontend:
            running["frontend"] = stack.enter_context(process(
                ["node", "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1",
                 "-p", "3001", "--keepAliveTimeout", "15000"], cwd=frontend,
                env=dict(os.environ, API_ORIGIN=API, NEXT_TELEMETRY_DISABLED="1", NODE_ENV="production")))
            client = stack.enter_context(httpx.Client(base_url=PROXY, trust_env=False, timeout=30))
            wait_ready(client, running)
        yield client, {name: proc.pid for name, proc in running.items()}
