from app.modules.security_lab.experiments import clock_drift_experiment, otp_guessing_simulation, replay_experiment
from app.modules.security_lab.schemas import DriftRow, ReplayRow, GuessingCounts

def test_rate_limit_component():
    result = otp_guessing_simulation.run()
    assert GuessingCounts(**result["after"]).checked == 5
    assert result["after"]["blocked"] == 15

def test_clock_drift_component():
    rows = [DriftRow(**row) for row in clock_drift_experiment.run()]
    # 3 windows * 5 positions in the 30s cycle (0, 1, 15, 28, 29) * 13 offsets (-90..+90 step 15)
    assert len(rows) == 195
    assert {row.server_time for row in rows} == {1800000000, 1800000001, 1800000015, 1800000028, 1800000029}
    assert all(row.accepted for row in rows if row.client_time == row.server_time)
    assert not any(row.accepted for row in rows if abs(row.client_time - row.server_time) == 90)
    by_window = {
        w: sum(1 for row in rows if row.window == w and row.accepted)
        for w in (0, 1, 2)
    }
    assert by_window == {0: 10, 1: 30, 2: 50}
    # Boundary offsets (+/-15s at W0) exhibit partial acceptance depending on period position
    w0_plus15 = [row.accepted for row in rows if row.window == 0 and (row.client_time - row.server_time) == 15]
    assert sum(w0_plus15) == 2 and len(w0_plus15) == 5

def test_replay_simulation():
    for row in replay_experiment.run():
        assert ReplayRow(**row).accepted == 1
