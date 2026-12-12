# 08. Tài liệu Tham khảo (References)

> Chỉ liệt kê các chuẩn kỹ thuật, tài liệu bảo mật chính thống và tài liệu nội bộ trực tiếp được sử dụng trong thiết kế, cài đặt và kiểm chứng hệ thống SecureAuth-TOTP (ĐT16).

## 1. Chuẩn mật mã & Giao thức (IETF RFCs / NIST)

1. **IETF RFC 4226** — D. M'Raihi, M. Bellare, F. Hoornaert, D. Naccache, O. Ranen, *HOTP: An HMAC-Based One-Time Password Algorithm*, December 2005. *(Cơ sở thiết kế [`hotp.py`](../../../backend/app/modules/totp/hotp.py) và 10 test vector tại [`rfc4226_vectors.json`](../../../data/test_vectors/rfc4226_vectors.json)).*
2. **IETF RFC 6238** — D. M'Raihi, S. Machani, M. Pei, J. Rydell, *TOTP: Time-Based One-Time Password Algorithm*, May 2011. *(Cơ sở thiết kế [`totp.py`](../../../backend/app/modules/totp/totp.py), mô hình `window`, `calculate_time_step()` và 18 test vector SHA1/SHA256/SHA512 tại [`rfc6238_vectors.json`](../../../data/test_vectors/rfc6238_vectors.json)).*
3. **IETF RFC 2104** — H. Krawczyk, M. Bellare, R. Canetti, *HMAC: Keyed-Hashing for Message Authentication*, February 1997. *(Nền tảng thuật toán HMAC được dùng qua thư viện chuẩn Python `hmac`).*
4. **IETF RFC 9106** — A. Biryukov, D. Dinu, D. Khovratovich, S. Josefsson, *Argon2 Memory-Hard Function for Password Hashing and Proof-of-Work Applications*, September 2021. *(Thuật toán băm mật khẩu Argon2id thông qua `pwdlib[argon2]`, [`core/security.py`](../../../backend/app/core/security.py)).*
5. **NIST Special Publication 800-63B** — *Digital Identity Guidelines: Authentication and Lifecycle Management*. *(Tham chiếu khái niệm xác thực đa yếu tố, giới hạn thử sai trực tuyến và hạn chế chống phishing của OTP — xem phân tích tại [`docs/theory/totp_security.md`](../../theory/totp_security.md)).*

## 2. Hướng dẫn Bảo mật Ứng dụng Web (OWASP)

6. **OWASP Authentication Cheat Sheet** — Khuyến nghị chống liệt kê người dùng (*user enumeration*), tốc độ giới hạn đăng nhập/OTP và quản lý thông báo lỗi đồng nhất ([`auth/router.py`](../../../backend/app/modules/auth/router.py)).
7. **OWASP Session Management Cheat Sheet** — Bảo vệ cookie phiên bằng `HttpOnly`, `SameSite=Lax`, prefix `__Host-` khi dùng HTTPS và hủy phiên ở phía máy chủ khi đổi trạng thái xác thực.
8. **OWASP Cross-Site Request Forgery Prevention Cheat Sheet** — Kiểm tra exact `Origin` kết hợp custom request header (`X-CSRF-Guard: 1`) đối với các endpoint thay đổi trạng thái.

## 3. Tài liệu Thư viện & Nền tảng Kỹ thuật sử dụng trong mã nguồn

9. **Python Standard Library (`hmac`, `hashlib`, `secrets`, `math`)** — Python 3.11.9 Documentation.
10. **cryptography (Fernet Symmetric Encryption)** — `cryptography` 50.0.2 Documentation ([`two_factor/encryption.py`](../../../backend/app/modules/two_factor/encryption.py)).
11. **FastAPI 0.165.0, Pydantic 2.14.4, SQLAlchemy 2.1.9, psycopg 3.3.9, Alembic 1.20.1, PostgreSQL 18.6** — Tài liệu cấu hình & transactional locking (`SELECT ... FOR UPDATE`, advisory locks).
12. **React, TypeScript, Vite 8.3.8, Recharts, Vitest 5.1.2, Testing Library** — Nền tảng Frontend SPA và kiểm thử giao diện.

## 4. Tài liệu Thiết kế Nội bộ Repository (ĐT16)

13. [PROJECT_STRUCTURE.md](../../../PROJECT_STRUCTURE.md) — Kiến trúc thư mục tổng thể V4.
14. [docs/architecture/system_architecture.md](../../architecture/system_architecture.md) — Kiến trúc Modular Monolith & topology local.
15. [docs/database/data_dictionary.md](../../database/data_dictionary.md) & [erd.dbml](../../database/erd.dbml) — Đặc tả 7 bảng schema V3.
16. [docs/guides/api_contract.md](../../guides/api_contract.md) — Hợp đồng API Auth, Two-Factor và Security Lab.
17. [docs/threat_model/threat_model.md](../../threat_model/threat_model.md) — Phân tích tài sản, ranh giới tin cậy và STRIDE.
18. [docs/report/research_evidence.md](../research_evidence.md) — Tổng hợp số liệu thực nghiệm & provenance.
