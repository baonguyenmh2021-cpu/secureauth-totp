"""Create a clean, sanitized submission folder matching ĐT16 deliverables (REL-01).

Never copies .venv, node_modules, __pycache__, .pytest_cache, dist, .git, backend/.env,
or personal/secret files.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]

EXCLUDED_NAMES = {
    ".venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "dist",
    ".git",
    ".env",
    ".env.local",
    ".env.development.local",
    ".env.production.local",
    ".env.test.local",
    "htmlcov",
    ".mypy_cache",
    ".ruff_cache",
    ".coverage",
    "coverage",
    ".vite",
    "Thumbs.db",
    ".DS_Store",
}


def _ignore(_src: str, names: list[str]) -> set[str]:
    ignored: set[str] = set()
    for name in names:
        if name in EXCLUDED_NAMES:
            ignored.add(name)
        elif name.startswith(".env.") and name != ".env.example":
            ignored.add(name)
        elif name.endswith((".pyc", ".pyo", ".tmp.html", ".log", ".pem", ".key", ".sqlite", ".sqlite3")):
            ignored.add(name)
    return ignored


def build_submission(dest: Path, *, overwrite: bool = False) -> Path:
    if dest.exists():
        if not overwrite:
            raise SystemExit(f"Target exists: {dest}. Pass --overwrite or choose another directory.")
        shutil.rmtree(dest)

    dest.mkdir(parents=True, exist_ok=True)
    src_dir = dest / "src"
    config_dir = dest / "config"
    tests_dir = dest / "tests"

    # 1. Source code (backend app + frontend src + root launcher)
    shutil.copytree(ROOT / "backend" / "app", src_dir / "backend_app", ignore=_ignore)
    shutil.copytree(ROOT / "backend" / "alembic", src_dir / "backend_alembic", ignore=_ignore)
    shutil.copytree(ROOT / "backend" / "sql", src_dir / "backend_sql", ignore=_ignore)
    shutil.copytree(ROOT / "backend" / "scripts", src_dir / "backend_scripts", ignore=_ignore)
    shutil.copytree(ROOT / "frontend" / "src", src_dir / "frontend_src", ignore=_ignore)
    shutil.copytree(ROOT / "frontend" / "public", src_dir / "frontend_public", ignore=_ignore)
    shutil.copytree(ROOT / "scripts", src_dir / "scripts", ignore=_ignore)

    # 2. Config manifests & sanitized templates (NO .env!)
    config_dir.mkdir(parents=True, exist_ok=True)
    for src_file, target_name in (
        (ROOT / "backend" / ".env.example", "backend.env.example"),
        (ROOT / "backend" / "requirements.txt", "requirements.txt"),
        (ROOT / "backend" / "requirements-lock.txt", "requirements-lock.txt"),
        (ROOT / "backend" / "alembic.ini", "alembic.ini"),
        (ROOT / "frontend" / "package.json", "package.json"),
        (ROOT / "frontend" / "package-lock.json", "package-lock.json"),
        (ROOT / "frontend" / "tsconfig.json", "tsconfig.json"),
        (ROOT / "frontend" / "vite.config.ts", "vite.config.ts"),
        (ROOT / "frontend" / ".oxlintrc.json", "oxlintrc.json"),
        (ROOT / "frontend" / "index.html", "index.html"),
    ):
        if src_file.is_file():
            shutil.copy2(src_file, config_dir / target_name)

    # 3. Tests (backend tests + frontend tests)
    shutil.copytree(ROOT / "backend" / "tests", tests_dir / "backend_tests", ignore=_ignore)
    shutil.copytree(ROOT / "frontend" / "src" / "tests", tests_dir / "frontend_tests", ignore=_ignore)

    # 4. Data, Evidence, and Docs
    shutil.copytree(ROOT / "data", dest / "data", ignore=_ignore)
    shutil.copytree(ROOT / "evidence", dest / "evidence", ignore=_ignore)
    shutil.copytree(ROOT / "docs", dest / "docs", ignore=_ignore)

    # 5. Root README.txt inside submission bundle
    readme_txt = """SECUREAUTH-TOTP (DE TAI DT16) - GOI NOP BAI DO AN CUOI KY AN TOAN THONG TIN
==============================================================================

Cau truc thu muc nop bai:
- src/        : Ma nguon Backend (FastAPI + RFC 6238 TOTP), Alembic/SQL, Frontend (React + Vite) va scripts/
- config/     : Manifest dependencies va template .env.example (KHONG chua .env that hoac bi mat)
- tests/      : Bo kiem thu Backend pytest va Frontend Vitest
- data/       : RFC test vectors (RFC 4226 / RFC 6238) va du lieu thuc nghiem CSV/JSON
- evidence/   : Ket qua kiem thu, provenance va bieu do da loai bo du lieu nhay cam
- docs/       : Tai lieu ky thuat, Threat Model, so do he thong va research_evidence.md

Tai lieu bo sung can dat tai thu muc goc truoc khi nen nop:
- BaoCao.pdf  : Bao cao do an (10-20 trang + phu luc)
- Slide.pptx  : Slide thuyet trinh (hoac Slide.pdf)
- DemoVideo.* : Video demo toi da 5 phut (fallback)

Huong dan khoi dong nhanh tu repository goc:
1. Tao backend/.venv va cai dependencies:
   cd backend
   py -3.11 -m venv .venv
   .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt -c requirements-lock.txt
2. Tao backend/.env tu backend/.env.example va dien thong tin PostgreSQL + keys local.
3. Cai dat Frontend:
   cd frontend
   npm.cmd ci
4. Kiem tra tien dieu kien va khoi dong 1 lenh tu thu muc goc:
   backend\\.venv\\Scripts\\python.exe scripts/start_local.py --check-only
   backend\\.venv\\Scripts\\python.exe scripts/start_local.py
"""
    (dest / "README.txt").write_text(readme_txt, encoding="utf-8")
    return dest


def check_deliverables(dest: Path) -> list[str]:
    missing: list[str] = []
    if not (dest / "BaoCao.pdf").is_file():
        missing.append("BaoCao.pdf")
    if not ((dest / "Slide.pdf").is_file() or (dest / "Slide.pptx").is_file()):
        missing.append("Slide.pdf / Slide.pptx")
    has_video = any(
        p.is_file() and p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}
        for p in dest.iterdir()
    )
    if not has_video:
        missing.append("Demo Video (<= 5 min, .mp4/.mkv/.webm)")
    return missing


def main() -> int:
    parser = argparse.ArgumentParser(description="Package clean submission bundle (without .venv/node_modules/.env)")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT.parent / "secureauth-totp-submission",
        help="Destination folder outside repository root",
    )
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing destination folder")
    args = parser.parse_args()
    out = build_submission(args.output.resolve(), overwrite=args.overwrite)
    print(f"Submission bundle created at: {out}")
    missing = check_deliverables(out)
    if missing:
        print("SUBMISSION_STATUS: INCOMPLETE (NOT READY FOR OFFICIAL SUBMISSION)")
        for item in missing:
            print(f"  - MISSING_REQUIRED_DELIVERABLE: {item}")
    else:
        print("SUBMISSION_STATUS: COMPLETE (all required deliverables present)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
