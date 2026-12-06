from app.modules.security_lab.experiments import clock_drift_experiment, otp_guessing_simulation, replay_experiment
from app.modules.security_lab.schemas import DriftRow, ReplayRow, GuessingCounts

def test_rate_limit_component():
    result = otp_guessing_simulation.run()
    assert GuessingCounts(**result["after"]).checked == 5
    assert result["after"]["blocked"] == 15

def test_clock_drift_component():
    rows = [DriftRow(**row) for row in clock_drift_experiment.run()]
    assert len(rows) == 39
    assert all(row.accepted for row in rows if row.client_time == row.server_time)
    assert not any(row.accepted for row in rows if abs(row.client_time-row.server_time) == 90)

def test_replay_simulation():
    for row in replay_experiment.run():
        assert ReplayRow(**row).accepted == 1
