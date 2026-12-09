"""Local PostgreSQL for development — no Docker, no installer.

Uses the PostgreSQL 16 binaries shipped by the ``pixeltable-pgserver`` wheel (a dev-only dependency,
see requirements-dev.txt) to run a real server on a fixed port with a persistent data directory.

    python scripts/dev_db.py start     # init (first time) + start + create role/database, prints the URL
    python scripts/dev_db.py status
    python scripts/dev_db.py stop
    python scripts/dev_db.py url

Production / Docker use a regular PostgreSQL; this script is only a convenience for local work.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("CODEGUARD_PGDATA", ROOT / ".devdata" / "postgres"))
LOG_FILE = DATA_DIR.parent / "postgres.log"
PORT_FILE = DATA_DIR.parent / "postgres.port"
HOST = "127.0.0.1"
DB_NAME, DB_USER, DB_PASSWORD = "codeguard", "codeguard", "codeguard"
EXE = ".exe" if os.name == "nt" else ""


class DevDbError(RuntimeError):
    pass


def _port_is_free(port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if hasattr(socket, "SO_EXCLUSIVEADDRUSE") else socket.SO_REUSEADDR, 1)
        try:
            s.bind((HOST, port))
        except OSError:
            return False
    return True


def get_port() -> int:
    """Stable port for this checkout: env override, else the remembered one, else the first free port >= 54340."""
    env = os.environ.get("CODEGUARD_PGPORT")
    if env:
        return int(env)
    if PORT_FILE.exists():
        try:
            return int(PORT_FILE.read_text().strip())
        except ValueError:
            pass
    port = 54340
    while not _port_is_free(port):
        port += 1
    PORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    PORT_FILE.write_text(str(port))
    return port


def bin_dir() -> Path:
    override = os.environ.get("PG_BIN_DIR")
    if override:
        return Path(override)
    try:
        import pixeltable_pgserver  # type: ignore[import-not-found]
    except ImportError as e:  # pragma: no cover
        raise DevDbError(
            "pixeltable-pgserver is not installed. Run: pip install -r requirements-dev.txt "
            "(or point PG_BIN_DIR at a PostgreSQL bin directory)."
        ) from e
    return Path(pixeltable_pgserver.__file__).parent / "pginstall" / "bin"


def _run(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(args), capture_output=True, text=True, check=check)


def is_running() -> bool:
    if not (DATA_DIR / "PG_VERSION").exists():
        return False
    r = _run(str(bin_dir() / f"pg_ctl{EXE}"), "-D", str(DATA_DIR), "status", check=False)
    return r.returncode == 0


def admin_url(db: str = "postgres") -> str:
    return f"postgresql://postgres@{HOST}:{get_port()}/{db}"


def app_url(db: str = DB_NAME, driver: str = "postgresql+psycopg") -> str:
    return f"{driver}://{DB_USER}:{DB_PASSWORD}@{HOST}:{get_port()}/{db}"


def start() -> str:
    b = bin_dir()
    if not (DATA_DIR / "PG_VERSION").exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        r = _run(str(b / f"initdb{EXE}"), "-D", str(DATA_DIR), "-U", "postgres", "-A", "trust", "-E", "UTF8", "--locale=C", check=False)
        if r.returncode != 0:
            raise DevDbError(f"initdb failed:\n{r.stdout}\n{r.stderr}")
    if not is_running():
        opts = f"-p {get_port()} -c listen_addresses={HOST}"
        # The daemon inherits our stdout/stderr, so never capture them with pipes (the call would never return).
        r = subprocess.run(
            [str(b / f"pg_ctl{EXE}"), "-D", str(DATA_DIR), "-l", str(LOG_FILE), "-o", opts, "-w", "-t", "60", "start"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if r.returncode != 0:
            tail = LOG_FILE.read_text(errors="replace")[-800:] if LOG_FILE.exists() else ""
            raise DevDbError(f"pg_ctl start failed (see {LOG_FILE}):\n{tail}")
    ensure_database()
    return app_url()


def stop() -> None:
    if is_running():
        _run(str(bin_dir() / f"pg_ctl{EXE}"), "-D", str(DATA_DIR), "-m", "fast", "-w", "stop", check=False)


def ensure_database(name: str = DB_NAME, recreate: bool = False) -> None:
    import psycopg
    import psycopg.sql  # noqa: F401  (attribute access below)

    for _ in range(30):
        try:
            conn = psycopg.connect(admin_url(), autocommit=True, connect_timeout=3)
            break
        except psycopg.OperationalError:
            time.sleep(0.5)
    else:  # pragma: no cover
        raise DevDbError("PostgreSQL did not accept connections in time.")
    with conn:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (DB_USER,))
        if not cur.fetchone():
            cur.execute(
                psycopg.sql.SQL("CREATE ROLE {} LOGIN SUPERUSER PASSWORD {}").format(
                    psycopg.sql.Identifier(DB_USER), psycopg.sql.Literal(DB_PASSWORD)
                )
            )
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
        exists = cur.fetchone() is not None
        if exists and recreate:
            cur.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
            exists = False
        if not exists:
            cur.execute(f'CREATE DATABASE "{name}" OWNER {DB_USER} ENCODING \'UTF8\' TEMPLATE template0 LC_COLLATE \'C\' LC_CTYPE \'C\'')


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "start"
    try:
        if cmd == "start":
            url = start()
            print(f"PostgreSQL is running on {HOST}:{get_port()}\nDATABASE_URL={url}")
        elif cmd == "stop":
            stop()
            print("PostgreSQL stopped.")
        elif cmd == "status":
            print("running" if is_running() else "stopped")
            return 0 if is_running() else 1
        elif cmd == "url":
            print(app_url())
        else:
            print(__doc__)
            return 2
    except DevDbError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
