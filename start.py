"""Small launcher for the ZIP or a clean Git clone. Run with Python 3.12."""

import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import venv
import webbrowser

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PORT = int(os.getenv("PORT", "8000"))
URL = f"http://127.0.0.1:{PORT}"


def install():
    if sys.version_info[:2] < (3, 11):
        raise SystemExit("Install Python 3.12 and try again.")
    if not PYTHON.exists():
        print("Creating the project's Python environment...", flush=True)
        venv.EnvBuilder(with_pip=True).create(ENV)
    stamp = ENV / ".workspace-deps"
    version = hashlib.sha256(
        b"".join(
            (BACKEND / path).read_bytes()
            for path in ("requirements.txt", "requirements.lock")
        )
    ).hexdigest()
    if not stamp.exists() or stamp.read_text() != version:
        print(
            "Installing packages. This first run requires internet access.", flush=True
        )
        subprocess.run(
            [
                str(PYTHON),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "-r",
                "requirements.txt",
                "-c",
                "requirements.lock",
            ],
            cwd=BACKEND,
            check=True,
        )
        stamp.write_text(version)
    if "--build" in sys.argv or not (FRONTEND / "dist/index.html").is_file():
        npm = shutil.which("npm")
        if not npm:
            raise SystemExit(
                "Building the UI from source requires Node.js 22 with npm. Install it, then reopen this terminal."
            )
        for args in (["ci"], ["run", "build"]):
            subprocess.run([npm, *args], cwd=FRONTEND, check=True)


def open_when_ready():
    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=0.5):
                webbrowser.open(URL)
                return
        except OSError:
            time.sleep(0.35)


def main():
    if "--ollama" in sys.argv:
        os.environ["ANSWER_MODE"] = "ollama"
    if "--semantic" in sys.argv:
        os.environ["SEMANTIC_SEARCH"] = "true"
    install()
    if "--setup" in sys.argv:
        return
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", PORT))
        except OSError:
            raise SystemExit(
                f"Port {PORT} is busy. Close the other server or set PORT to 8001."
            ) from None
    print(f"Opening {URL}  |  Press Ctrl+C here to stop.", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_when_ready, daemon=True).start()
    subprocess.run(
        [
            str(PYTHON),
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
        ],
        cwd=BACKEND,
        check=True,
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
    except subprocess.CalledProcessError as exc:
        raise SystemExit(
            f"Command failed with exit code {exc.returncode}. See the message above and README.md."
        ) from None
