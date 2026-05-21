"""Single-command launcher: seed DBs, start the gateway, start the Streamlit UI."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"


def run_seed() -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    print("[run_all] seeding databases…")
    result = subprocess.run(
        [sys.executable, "-m", "loan_approval.db.seed"],
        env=env,
        cwd=str(ROOT),
    )
    if result.returncode != 0:
        sys.exit(result.returncode)


def main() -> None:
    run_seed()

    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")

    gateway_port = env.get("GATEWAY_PORT", "8080")
    streamlit_port = env.get("STREAMLIT_PORT", "8501")

    gateway = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "loan_approval.gateway.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            gateway_port,
        ],
        env=env,
        cwd=str(ROOT),
    )
    print(f"[run_all] gateway pid={gateway.pid} on http://127.0.0.1:{gateway_port}")

    # Give uvicorn a beat so its first log line doesn't interleave with streamlit's banner.
    time.sleep(1.0)

    ui = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(SRC / "loan_approval" / "ui" / "app.py"),
            "--server.port",
            streamlit_port,
            "--server.headless",
            "true",
        ],
        env=env,
        cwd=str(ROOT),
    )
    print(f"[run_all] streamlit pid={ui.pid} on http://127.0.0.1:{streamlit_port}")

    def shutdown(signum, _frame):
        print(f"\n[run_all] received signal {signum}, shutting down…")
        for proc in (ui, gateway):
            if proc.poll() is None:
                proc.terminate()
        for proc in (ui, gateway):
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    while True:
        for name, proc in (("gateway", gateway), ("streamlit", ui)):
            ret = proc.poll()
            if ret is not None:
                print(f"[run_all] {name} exited with code {ret}, shutting down…")
                shutdown(signal.SIGTERM, None)
        time.sleep(1.0)


if __name__ == "__main__":
    main()
