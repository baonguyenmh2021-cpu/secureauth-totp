from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from app.database.models import User
from app.modules.two_factor.repository import CredentialRepository
from app.modules.security_lab.analysis.metrics import percentile95
from app.modules.security_lab.analysis.result_exporter import export
from app.modules.security_lab.experiments.otp_guessing_simulation import run
from app.modules.security_lab.schemas import GuessingCounts


def test_metrics():
    assert percentile95(range(1, 21)) == 19.0
    assert percentile95([]) is None
    with pytest.raises(ValueError):
        percentile95([-1])
    assert run()["p95_ms"] >= 0


def test_export_roundtrip(tmp_path):
    model = GuessingCounts(total=2, checked=1, blocked=1, accepted=0)
    path = tmp_path / "result.json"
    export(path, model)
    assert GuessingCounts.model_validate_json(path.read_bytes()) == model
    export(path, model)
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("concurrent", [False, True])
def test_repository_replay(lab_db, lab_identity, fake_clock, concurrent):
    now = fake_clock.now()
    with lab_db.session() as db, db.begin():
        user = User(**lab_identity, password_hash="synthetic-placeholder")
        db.add(user)
        db.flush()
        uid = user.id
        repo = CredentialRepository(db)
        user, credential = repo.lock_for_user(uid)
        credential = repo.store_pending(user=user, credential=credential,
            ciphertext="synthetic-placeholder", now=now, expires_at=now + timedelta(minutes=5))
        repo.activate(credential, step=99, now=now)
        cid = credential.id
    barrier = Barrier(4) if concurrent else None
    def consume(_):
        if barrier is not None:
            barrier.wait(timeout=10)
        with lab_db.session() as db, db.begin():
            repo = CredentialRepository(db)
            repo.lock_for_user(uid)
            return repo.consume_login_step(user_id=uid, credential_id=cid, step=100)
    if concurrent:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(consume, range(4)))
    else:
        results = list(map(consume, range(4)))
    assert sum(results) == 1
    with lab_db.session() as db, db.begin():
        _, credential = CredentialRepository(db).lock_for_user(uid)
        assert credential.last_used_time_step == 100
