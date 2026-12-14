"""Database engine, Alembic lifecycle and conservative SQLite backup/restore helpers."""
from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path
from threading import RLock
from urllib.parse import quote

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker


ALEMBIC_CONFIG = Path(__file__).with_name("alembic.ini")


class Database:
    def __init__(self, url: str):
        self.url = url
        self.parsed_url = make_url(url)
        self._migration_lock = RLock()
        self._prepare_sqlite_directory()
        connect_args = {"check_same_thread": False, "timeout": 30} if self.parsed_url.drivername.startswith("sqlite") else {}
        self.engine = create_engine(url, pool_pre_ping=True, connect_args=connect_args)
        if self.engine.dialect.name == "sqlite":
            event.listen(self.engine, "connect", self._configure_sqlite)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False, class_=Session)

    def _prepare_sqlite_directory(self) -> None:
        if not self.parsed_url.drivername.startswith("sqlite") or not self.parsed_url.database:
            return
        database_path = self.parsed_url.database
        if database_path == ":memory:" or database_path.startswith("file:"):
            return
        path = Path(database_path).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            path.parent.chmod(0o700)
        except OSError:
            pass

    @staticmethod
    def _configure_sqlite(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA secure_delete=ON")
        cursor.close()

    @property
    def dialect(self) -> str:
        return self.engine.dialect.name

    def upgrade(self) -> None:
        """Apply packaged Alembic migrations before the API starts serving requests."""
        with self._migration_lock:
            config = Config(str(ALEMBIC_CONFIG))
            config.set_main_option("sqlalchemy.url", self.url.replace("%", "%%"))
            command.upgrade(config, "head")
            if self.engine.dialect.name == "sqlite":
                self._restrict_sqlite_permissions()

    def _restrict_sqlite_permissions(self) -> None:
        if self.parsed_url.database and self.parsed_url.database != ":memory:" and not self.parsed_url.database.startswith("file:"):
            try:
                Path(self.parsed_url.database).expanduser().chmod(0o600)
            except OSError:
                pass

    def session(self) -> Session:
        return self.session_factory()

    def dispose(self) -> None:
        self.engine.dispose()

    def integrity_check(self) -> str:
        if self.dialect == "sqlite":
            with self.engine.connect() as connection:
                return str(connection.exec_driver_sql("PRAGMA integrity_check").scalar())
        with self.engine.connect() as connection:
            connection.execute(__import__("sqlalchemy").text("SELECT 1"))
        return "ok"

    def _sqlite_path(self) -> Path:
        if self.dialect != "sqlite" or not self.parsed_url.database or self.parsed_url.database == ":memory:":
            raise ValueError("built-in backup and restore currently support file-backed SQLite databases only")
        return Path(self.parsed_url.database).expanduser().resolve()

    @staticmethod
    def _validate_backup(path: Path) -> None:
        connection = sqlite3.connect(f"file:{quote(str(path))}?mode=ro", uri=True, timeout=10)
        try:
            result = connection.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise ValueError("backup failed SQLite integrity_check")
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "alembic_version" not in tables or "wifiscope_v2_users" not in tables:
                raise ValueError("source is not a WiFiScope X V2 database")
        finally:
            connection.close()

    def backup(self, destination: str | Path) -> Path:
        """Write a consistent, integrity-checked SQLite snapshot with restrictive permissions."""
        source = self._sqlite_path()
        target = Path(destination).expanduser().resolve()
        if source == target:
            raise ValueError("backup destination must differ from the live database")
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, temporary_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
        os.close(fd)
        temporary = Path(temporary_name)
        try:
            src = sqlite3.connect(f"file:{quote(str(source))}?mode=ro", uri=True, timeout=30)
            dst = sqlite3.connect(temporary, timeout=30)
            try:
                src.backup(dst)
                dst.commit()
                result = dst.execute("PRAGMA integrity_check").fetchone()
                if not result or result[0] != "ok":
                    raise ValueError("created backup failed SQLite integrity_check")
            finally:
                dst.close()
                src.close()
            temporary.chmod(0o600)
            os.replace(temporary, target)
            target.chmod(0o600)
        finally:
            temporary.unlink(missing_ok=True)
        return target

    def restore(self, source: str | Path) -> tuple[Path, Path]:
        """Replace a SQLite database after validating the backup; preserve a pre-restore copy."""
        live = self._sqlite_path()
        backup = Path(source).expanduser().resolve()
        if live == backup:
            raise ValueError("restore source must differ from the live database")
        if not backup.is_file():
            raise FileNotFoundError(f"backup file not found: {backup}")
        self._validate_backup(backup)
        live.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        pre_restore = live.with_name(f"{live.name}.pre-restore-{__import__('datetime').datetime.now().strftime('%Y%m%d-%H%M%S-%f')}")
        if live.exists():
            try:
                checkpoint = sqlite3.connect(live, timeout=10)
                checkpoint.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                checkpoint.close()
            except sqlite3.Error:
                pass
            self.backup(pre_restore)
        self.engine.dispose()
        fd, temp_name = tempfile.mkstemp(prefix=f".{live.name}.", suffix=".restore", dir=live.parent)
        os.close(fd)
        temporary = Path(temp_name)
        try:
            src = sqlite3.connect(f"file:{quote(str(backup))}?mode=ro", uri=True, timeout=30)
            dst = sqlite3.connect(temporary, timeout=30)
            try:
                src.backup(dst)
                dst.commit()
            finally:
                dst.close()
                src.close()
            self._validate_backup(temporary)
            temporary.chmod(0o600)
            for suffix in ("-wal", "-shm"):
                Path(str(live) + suffix).unlink(missing_ok=True)
            os.replace(temporary, live)
            live.chmod(0o600)
        finally:
            temporary.unlink(missing_ok=True)
        return live, pre_restore
