from app.modules.totp import generate_totp, match_totp

BASE_PERIOD_START = 1800000000
# Cycle start (0s), just past boundary (1s), midpoint (15s), before boundary (28s), end (29s)
CYCLE_POSITIONS = (0, 1, 15, 28, 29)
OFFSETS = range(-90, 91, 15)


def run():
    """Evaluate TOTP acceptance across 5 period positions, 13 offsets, and windows 0..2."""
    secret = b"12345678901234567890"  # public RFC test vector
    rows = []
    for window in range(3):
        for position in CYCLE_POSITIONS:
            server = BASE_PERIOD_START + position
            for offset in OFFSETS:
                client = server + offset
                otp = generate_totp(secret, client)
                result = match_totp(secret, otp, server, window=window)
                rows.append(
                    dict(
                        server_time=server,
                        client_time=client,
                        window=window,
                        matched_step=result.matched_step,
                        accepted=result.is_matched,
                    )
                )
    return rows
