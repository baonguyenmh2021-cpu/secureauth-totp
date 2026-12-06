from pathlib import Path
import sys, subprocess, hashlib
from datetime import datetime, timezone
from uuid import uuid4
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.modules.security_lab.experiments import clock_drift_experiment, otp_guessing_simulation, replay_experiment
from app.modules.security_lab.schemas import RateLimitResult, ClockDriftResult, ReplayResult
from app.modules.security_lab.analysis.result_exporter import export

def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)

def main():
    commit = git("rev-parse", "HEAD").decode().strip()
    patch = git("diff", "--binary", "HEAD", "--", "backend")
    if git("ls-files", "--others", "--exclude-standard", "backend").strip():
        raise SystemExit("Stage reviewed new backend files before running")
    common = dict(run_id=uuid4().hex, commit=commit, measured_at=datetime.now(timezone.utc),
                  dirty=bool(patch), patch_sha256=hashlib.sha256(patch).hexdigest() if patch else None)
    def meta(component, iterations, window=1):
        return dict(**common, source="simulation" if component == "simulation" else "measured", component=component,
                    config=dict(profile=dict(algorithm="SHA1", digits=6, period=30,t0=0,window=window), iterations=iterations,
                                policy=dict(account_failures=5,ip_failures=30,window_seconds=60,block_seconds=60)))
    drift = clock_drift_experiment.run()
    models = {"rate_limit_results.json": RateLimitResult(**meta("rate_limiter",20), **otp_guessing_simulation.run()),
              "clock_drift_results.json": ClockDriftResult(**meta("core_totp",len(drift),2), rows=drift),
              "replay_results.json": ReplayResult(**meta("simulation",20), rows=replay_experiment.run())}
    for name, model in models.items():
        export(ROOT / "data" / "experiments" / name, model)
        print(name, "PASS", model.source, model.component)
if __name__ == "__main__":
    main()
