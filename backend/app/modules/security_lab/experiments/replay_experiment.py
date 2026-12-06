"""In-memory simulation, not a database atomicity measurement."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from app.modules.two_factor.replay_protection import is_new_step

def run():
    rows = []
    for case in ("sequential", "concurrent"):
        lock = Lock()
        last = 99
        def consume(_):
            nonlocal last
            with lock:
                if not is_new_step(100, last):
                    return False
                last = 100
                return True
        if case == "concurrent":
            with ThreadPoolExecutor(max_workers=4) as pool:
                accepted = sum(pool.map(consume, range(10)))
        else:
            accepted = sum(map(consume, range(10)))
        rows.append(dict(case_id=case, attempts=10, accepted=accepted, rejected=10-accepted))
    return rows
