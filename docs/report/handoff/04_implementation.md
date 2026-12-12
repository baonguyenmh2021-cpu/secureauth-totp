# 04. Cài đặt Mã nguồn Trọng tâm (Implementation Highlights)

> Toàn bộ trích dẫn dưới đây ánh xạ chính xác tới các tệp mã nguồn đang chạy trên nhánh `develop`.

## 1. Lõi HOTP / TOTP (RFC 4226 & RFC 6238)

### 1.1. Dynamic Truncation & HOTP (`backend/app/modules/totp/hotp.py`)

```python
def dynamic_truncate(hmac_digest: bytes) -> int:
    """Extract the unsigned 31-bit value using the digest's last nibble."""
    if not isinstance(hmac_digest, bytes) or len(hmac_digest) not in (20, 32, 64):
        raise ValueError("expected a SHA-1/256/512 digest")
    offset = hmac_digest[-1] & 0x0F
    return int.from_bytes(hmac_digest[offset:offset + 4], "big") & 0x7FFFFFFF


def generate_hotp(secret: bytes, counter: int, digits: int = DEFAULT_DIGITS,
                  algorithm: str = DEFAULT_ALGORITHM) -> str:
    """Generate a fixed-width decimal OTP from an unsigned 64-bit counter."""
    _validate_profile(secret, digits, algorithm)
    if type(counter) is not int or not 0 <= counter <= MAX_COUNTER:
        raise ValueError("counter must be an unsigned 64-bit integer")
    digest = hmac.digest(secret, counter.to_bytes(8, "big"), algorithm)
    return str(dynamic_truncate(digest) % (10 ** digits)).zfill(digits)
```

- **Điểm kỹ thuật:** Chuyển bộ đếm `counter` thành `8` byte big-endian (`counter.to_bytes(8, "big")`), trích xuất 4 byte tại `offset` và mask bit dấu `& 0x7FFFFFFF` trước khi lấy dư theo $10^d$ và `zfill(digits)` để không làm mất số `0` ở đầu mã (ví dụ `07081804` ở RFC 6238).

### 1.2. Time-Step, Constant-Time Comparison & `AMBIGUOUS` (`backend/app/modules/totp/totp.py`)

```python
    normalized_algorithm = algorithm.lower() if isinstance(algorithm, str) else algorithm
    _validate_profile(secret, digits, normalized_algorithm)
    if type(window) is not int or window not in (0, 1, 2):
        raise ValueError("window must be 0, 1 or 2")
    step = calculate_time_step(timestamp, period, t0)
    if not isinstance(otp, str) or len(otp) != digits or not otp.isascii() or not otp.isdecimal():
        return TOTPMatchResult(status=TOTPMatchStatus.NO_MATCH, matched_step=None)
    matches: list[int] = []
    for candidate in range(max(0, step - window), min(MAX_COUNTER, step + window) + 1):
        expected = generate_hotp(secret, candidate, digits, normalized_algorithm)
        if hmac.compare_digest(otp, expected):
            matches.append(candidate)
    if len(matches) == 0:
        return TOTPMatchResult(status=TOTPMatchStatus.NO_MATCH, matched_step=None)
    if len(matches) == 1:
        return TOTPMatchResult(status=TOTPMatchStatus.MATCHED, matched_step=matches[0])
    return TOTPMatchResult(status=TOTPMatchStatus.AMBIGUOUS, matched_step=None)
```

- **Điểm kỹ thuật:**
  - `calculate_time_step()` dùng `(math.floor(now) - t0) // period` (số học nguyên) tránh lỗi làm tròn IEEE-754 tại timestamp lớn.
  - Chuẩn hóa `algorithm.lower()` thống nhất giữa `match_totp()`, `match_totp_step()` và `verify_totp()`.
  - Quét hết toàn bộ cửa sổ và đối chiếu bằng `hmac.compare_digest` tránh side-channel timing, đồng thời trả `AMBIGUOUS` nếu $\ge 2$ step sinh cùng OTP.

## 2. Guard HTTP Boundary & Xác thực Mật khẩu

- **CSRF Origin + Guard Header ([`AuthRoute`](../../../backend/app/modules/auth/router.py#L81-L100)):** Kiểm tra mọi `POST` trước khi FastAPI parse body: yêu cầu chính xác 1 header `Origin` thuộc allowlist `get_auth_policy().origins` ([dependencies.py](../../../backend/app/core/dependencies.py#L29-L49)), `X-CSRF-Guard: 1` (`403 CSRF_REJECTED`) và `Content-Type: application/json` (`415 UNSUPPORTED_MEDIA_TYPE`).
- **Argon2id & Anti-Enumeration ([`core/security.py`](../../../backend/app/core/security.py#L38-L88)):** Lưu mật khẩu bằng `PasswordHash.recommended()` không cắt khoảng trắng; khi tài khoản không tồn tại, [`AuthService.login()`](../../../backend/app/modules/auth/service.py#L215-L226) vẫn gọi `verify_dummy_password(password)` để cân bằng chi phí tính toán rồi trả mã `INVALID_CREDENTIALS` thống nhất.
- **Trusted Peer IP ([`request_context()`](../../../backend/app/core/dependencies.py#L62-L67)):** Chỉ đọc `ip_address(request.client.host)` từ socket ASGI peer và không phân giải `X-Forwarded-For` tùy tiện.

## 3. Vòng đời 2FA & Chống Replay ở PostgreSQL

- **Policy tăng đơn điệu (`replay_protection.py`):**

```python
MAX_DB_STEP = (1 << 63) - 1  # PostgreSQL signed BIGINT, not HOTP's uint64

def is_new_step(matched_step: int, last_used_time_step: int) -> bool:
    """ENABLED credentials must already have a consumed enrollment step."""
    validate_step(matched_step)
    validate_step(last_used_time_step)
    return matched_step > last_used_time_step
```

- **Atomic Repository Lock & State Transition ([`CredentialRepository`](../../../backend/app/modules/two_factor/repository.py#L15-L84)):**
  - `lock_for_user(user_id)` khóa `User` trước (`with_for_update()`), sau đó mới khóa `TotpCredential`.
  - Khi kích hoạt (`/api/2fa/enable`), `activate()` ghi `status = 'ENABLED'`, xóa `pending_expires_at` và lưu ngay `last_used_time_step = step` của bước enrollment để OTP đó không thể dùng lại ngay tại lần đăng nhập cùng chu kỳ.
  - Mọi session cũ và challenge mở của user đều bị thu hồi ngay sau khi bật hoặc tắt 2FA (`reauthentication_required=true`).

## 4. Rate Limiting Bền vững & Security Adapter

- **Khóa tuần tự tránh Deadlock & Kiểm tra ngưỡng ([`RateLimiter`](../../../backend/app/modules/security_lab/defenses/rate_limiter.py#L41-L100), [`SecurityAdapter`](../../../backend/app/modules/security_lab/service.py#L55-L88)):**
  - Định danh user chưa đăng nhập được băm khóa bằng `HMAC-SHA256(key, "secureauth:identifier:v1:" + normalize_username(username))` (không lưu username thô vào `rate_limit_states`).
  - `_admit()` sắp xếp toàn bộ khóa `(scope, scope_key)` trước khi `SELECT ... FOR UPDATE` trên PostgreSQL, tách 3 scope độc lập (`PASSWORD`, `OTP`, `ENROLLMENT`) và phân biệt ngưỡng tài khoản (`5` lần/60s) với ngưỡng IP (`30` lần/60s).
  - Sau khi bị chặn (`blocked_until > now`), `RateLimiter.decide()` từ chối trước verifier với `Retry-After = max(1, ceil(remaining))`. Khi đăng nhập thành công (`SUCCESS`), bộ đếm tài khoản/identifier được reset nhưng bộ đếm `ip:` dùng chung vẫn giữ nguyên.

## 5. Frontend Auth Context & Bảo vệ Giao diện

- **Tuần tự hóa tác vụ Auth & Hủy phản hồi lỗi thời ([`AuthContext.tsx`](../../../frontend/src/contexts/AuthContext.tsx#L29-L100)):**

```ts
  const enqueueAuth = useCallback(<T,>(task: () => Promise<T>): Promise<T> => {
    const next = authQueueRef.current.then(task, task)
    authQueueRef.current = next.then(() => undefined, () => undefined)
    return next
  }, [])
```

  - `operationRef` tăng đồng bộ trước khi đẩy vào `authQueueRef` cho `refreshSession`, `login`, `verifyOTP`, `logout`, bảo đảm hai yếu tố: (1) thứ tự HTTP ghi cookie trên server không bị đảo lộn khi người dùng bấm đăng xuất giữa chừng; (2) mọi phản hồi `/me` hoặc request cũ về trễ sau một thao tác mới đều bị bỏ qua.
  - Khởi tạo phiên ban đầu (`useEffect`) chạy ngoài hàng đợi với cờ cleanup `active` để tương thích React `StrictMode` mà không gây kẹt hàng đợi.
  - HTTP timeout cố định `10000 ms` qua [`apiClient.ts`](../../../frontend/src/services/apiClient.ts), [`parseRetryAfter()`](../../../frontend/src/services/apiErrors.ts) đọc cả JSON `retry_after` lẫn header `Retry-After`, và toàn bộ form auth/2FA khóa gửi trùng lặp đồng bộ bằng `useRef`.
