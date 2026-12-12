from pathlib import Path
import sys, subprocess, hashlib
from datetime import datetime, timezone
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.modules.security_lab.experiments import clock_drift_experiment, otp_guessing_simulation, replay_experiment
from app.modules.security_lab.schemas import RateLimitResult, ClockDriftResult, ReplayResult
from app.modules.security_lab.analysis.result_exporter import export

SOURCE_SCOPES = ("backend", "data/test_vectors", "scripts")
_IGNORED_UNTRACKED_PARTS = {".venv", "__pycache__", ".pytest_cache", "node_modules", ".mypy_cache", ".ruff_cache", ".env"}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def _is_source_untracked(rel_path: str) -> bool:
    parts = set(Path(rel_path).parts)
    if parts & _IGNORED_UNTRACKED_PARTS:
        return False
    return not rel_path.endswith((".pyc", ".pyo"))


def compute_source_provenance(*, allow_untracked_non_backend: bool = True) -> dict:
    commit = git("rev-parse", "HEAD").decode().strip()
    if git("ls-files", "--others", "--exclude-standard", "backend").strip():
        raise SystemExit("Stage reviewed new backend files before running")

    backend_patch = git("diff", "--binary", "HEAD", "--", "backend")
    full_patch = git("diff", "--binary", "HEAD", "--", *SOURCE_SCOPES)
    raw_untracked = git("ls-files", "--others", "--exclude-standard", "--", *SOURCE_SCOPES).decode("utf-8", errors="replace").splitlines()
    untracked_files = sorted(p for p in raw_untracked if p.strip() and _is_source_untracked(p.strip()))

    if untracked_files and not allow_untracked_non_backend:
        raise SystemExit(f"Stage reviewed new experiment source files before running: {untracked_files}")

    hasher = hashlib.sha256()
    hasher.update(full_patch)
    for rel_path in untracked_files:
        file_path = ROOT / rel_path
        if file_path.is_file():
            hasher.update(f"\nUNTRACKED:{rel_path}\n".encode("utf-8"))
            hasher.update(file_path.read_bytes())

    dirty = bool(full_patch) or bool(untracked_files)
    return {
        "commit": commit,
        "source_scopes": list(SOURCE_SCOPES),
        "backend_dirty": bool(backend_patch),
        "dirty": dirty,
        "patch_sha256": hasher.hexdigest() if dirty else None,
        "backend_patch_sha256": hashlib.sha256(backend_patch).hexdigest() if backend_patch else None,
        "untracked_source_files": untracked_files,
    }


def export_api_artifacts(
    *,
    run_id: str,
    measured_at: datetime,
    provenance: dict,
    rate_limit_data: dict,
    drift_rows: list[dict],
    replay_rows: list[dict],
) -> None:
    common = dict(
        run_id=run_id,
        commit=provenance["commit"],
        measured_at=measured_at,
        dirty=provenance["dirty"],
        patch_sha256=provenance["patch_sha256"],
    )

    def meta(component, iterations, window=1):
        return dict(
            **common,
            source="simulation" if component == "simulation" else "measured",
            component=component,
            config=dict(
                profile=dict(algorithm="SHA1", digits=6, period=30, t0=0, window=window),
                iterations=iterations,
                policy=dict(account_failures=5, ip_failures=30, window_seconds=60, block_seconds=60),
            ),
        )

    models = {
        "rate_limit_results.json": RateLimitResult(**meta("rate_limiter", 20), **rate_limit_data),
        "clock_drift_results.json": ClockDriftResult(**meta("core_totp", len(drift_rows), 2), rows=drift_rows),
        "replay_results.json": ReplayResult(**meta("simulation", 20), rows=replay_rows),
    }
    for name, model in models.items():
        export(ROOT / "data" / "experiments" / name, model)
        print(name, "PASS", model.source, model.component)


def main():
    provenance = compute_source_provenance(allow_untracked_non_backend=True)
    export_api_artifacts(
        run_id=uuid4().hex,
        measured_at=datetime.now(timezone.utc),
        provenance=provenance,
        rate_limit_data=otp_guessing_simulation.run(),
        drift_rows=clock_drift_experiment.run(),
        replay_rows=replay_experiment.run(),
    )


if __name__ == "__main__":
    main()
