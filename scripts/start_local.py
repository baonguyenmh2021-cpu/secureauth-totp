"""One-command preflight checker and local launcher for SecureAuth-TOTP (REL-01).

Usage from repository root:
    python scripts/start_local.py --check-only
    python scripts/start_local.py

Safety guarantees:
- Never creates, modifies, or overwrites backend/.env.
- Never modifies, migrates, drops, or stamps any PostgreSQL database.
- Never prints secrets, keys, passwords, or raw tokens from .env.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"


def _venv_python() -> Path:
    if sys.platform == "win32":
        return BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
    return BACKEND_DIR / ".venv" / "bin" / "python"


def _npm_command() -> str:
    return "npm.cmd" if sys.platform == "win32" else "npm"


def _read_non_secret_env(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    allowed_keys = {"APP_ENV", "DB_HOST", "DB_PORT", "DB_NAME", "TEST_DB_NAME"}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, val = stripped.split("=", 1)
        key = key.strip()
        if key in allowed_keys:
            values[key] = val.strip().strip('"').strip("'")
    return values


def _check_tcp(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _port_in_use(host: str, port: int) -> bool:
    return _check_tcp(host, port, timeout=0.5)


def run_preflight() -> tuple[bool, list[str], dict[str, str]]:
    errors: list[str] = []
    notes: list[str] = []

    if sys.version_info < (3, 11):
        errors.append(f"Python >= 3.11 required (found {sys.version.split()[0]}).")
    else:
        notes.append(f"[OK] Python {sys.version.split()[0]}")

    venv_py = _venv_python()
    if not venv_py.is_file():
        errors.append(
            "Missing backend/.venv. Create it with:\n"
            "  cd backend && py -3.11 -m venv .venv && "
            ".\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt -c requirements-lock.txt"
        )
    else:
        notes.append(f"[OK] Backend venv: {venv_py.relative_to(ROOT)}")

    env_path = BACKEND_DIR / ".env"
    if not env_path.is_file():
        errors.append(
            "Missing backend/.env (not auto-created to protect existing configurations).\n"
            "  Copy backend/.env.example to backend/.env and configure DB credentials + local keys."
        )
    else:
        notes.append("[OK] backend/.env present (contents preserved)")

    node_bin = shutil.which("node")
    npm_bin = shutil.which(_npm_command())
    if not node_bin or not npm_bin:
        errors.append("Node.js / npm not found in PATH.")
    else:
        notes.append("[OK] Node.js & npm available")

    if not (FRONTEND_DIR / "node_modules").is_dir():
        errors.append("Missing frontend/node_modules. Install with: cd frontend && npm.cmd ci")
    else:
        notes.append("[OK] frontend/node_modules present")

    env_meta = _read_non_secret_env(env_path)
    db_host = env_meta.get("DB_HOST", "localhost")
    try:
        db_port = int(env_meta.get("DB_PORT", "5432"))
    except ValueError:
        db_port = 5432

    if not _check_tcp(db_host, db_port):
        errors.append(
            f"PostgreSQL not reachable at {db_host}:{db_port}. Start the PostgreSQL service before running."
        )
    else:
        notes.append(f"[OK] PostgreSQL TCP reachable at {db_host}:{db_port}")

    if venv_py.is_file():
        pip_res = subprocess.run(
            [str(venv_py), "-m", "pip", "check"],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
        )
        if pip_res.returncode != 0:
            errors.append(f"pip check failed:\n{pip_res.stdout.strip()}\n{pip_res.stderr.strip()}")
        else:
            notes.append("[OK] pip check passed")

        heads_res = subprocess.run(
            [str(venv_py), "-m", "alembic", "heads"],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
        )
        if heads_res.returncode != 0 or "0001_schema_v3" not in heads_res.stdout:
            errors.append(f"Unexpected Alembic head state: {heads_res.stdout.strip()} {heads_res.stderr.strip()}")
        else:
            notes.append(f"[OK] Alembic head: {heads_res.stdout.strip()}")

    return (len(errors) == 0, notes + [f"[FAIL] {item}" for item in errors], env_meta)


def _terminate_process_tree(proc: subprocess.Popen[bytes] | subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            capture_output=True,
            text=True,
        )
    else:
        proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def launch_servers(backend_port: int, frontend_port: int) -> int:
    if _port_in_use("127.0.0.1", backend_port):
        print(f"[FAIL] Port {backend_port} is already in use.", file=sys.stderr)
        return 1
    if _port_in_use("127.0.0.1", frontend_port):
        print(f"[FAIL] Port {frontend_port} is already in use.", file=sys.stderr)
        return 1

    venv_py = _venv_python()
    npm_cmd = _npm_command()

    backend_cmd = [
        str(venv_py),
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(backend_port),
    ]
    frontend_cmd = [npm_cmd, "run", "dev", "--", "--port", str(frontend_port)]

    popen_kwargs: dict[str, object] = {}
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

    print(f"Starting Backend on http://127.0.0.1:{backend_port} ...")
    backend_proc = subprocess.Popen(backend_cmd, cwd=BACKEND_DIR, **popen_kwargs)
    print(f"Starting Frontend on http://localhost:{frontend_port} ...")
    frontend_proc = subprocess.Popen(frontend_cmd, cwd=FRONTEND_DIR, **popen_kwargs)

    stop_requested = False

    def _shutdown(*_args):
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _shutdown)

    try:
        while not stop_requested:
            if backend_proc.poll() is not None:
                print(f"Backend exited with code {backend_proc.returncode}", file=sys.stderr)
                return backend_proc.returncode or 1
            if frontend_proc.poll() is not None:
                print(f"Frontend exited with code {frontend_proc.returncode}", file=sys.stderr)
                return frontend_proc.returncode or 1
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        _terminate_process_tree(frontend_proc)
        _terminate_process_tree(backend_proc)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="SecureAuth-TOTP clean preflight & local launcher")
    parser.add_argument("--check-only", action="store_true", help="Verify prerequisites only without starting servers")
    parser.add_argument("--backend-port", type=int, default=8000, help="Backend port (default: 8000)")
    parser.add_argument("--frontend-port", type=int, default=5173, help="Frontend port (default: 5173)")
    args = parser.parse_args()

    ok, messages, _meta = run_preflight()
    for msg in messages:
        print(msg)
    if not ok:
        print("\nPreflight checks failed. Resolve the items above and retry.", file=sys.stderr)
        return 1

    if args.check_only:
        print("\nAll preflight prerequisites satisfied (no database or config modified).")
        return 0

    return launch_servers(args.backend_port, args.frontend_port)


if __name__ == "__main__":
    raise SystemExit(main())
