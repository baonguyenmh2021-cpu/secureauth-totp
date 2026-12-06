from app.modules.totp import generate_totp, match_totp

def run():
    secret = b"12345678901234567890"  # public RFC test vector
    rows = []
    for window in range(3):
        for offset in range(-90, 91, 15):
            server = 1800000015
            client = server + offset
            otp = generate_totp(secret, client)
            result = match_totp(secret, otp, server, window=window)
            rows.append(dict(server_time=server, client_time=client, window=window,
                             matched_step=result.matched_step, accepted=result.is_matched))
    return rows
