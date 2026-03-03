from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Request

from ..config import (
    ALERT_EMAIL_TO,
    ALERT_MIN_INTERVAL_SECONDS,
    ALERT_ON_5XX,
    ALERT_ON_EXCEPTION,
    ALERT_SLOW_MS,
    ALERT_WEBHOOK_URL,
    DATABASE_URL,
    EXPORTS_DIR,
    LOGIN_LOCKOUT_MINUTES,
    LOGS_DIR,
    MAX_FAILED_LOGIN_ATTEMPTS,
    STORAGE_DIR,
    UPLOADS_DIR,
)
from ..models import User
from ..security import require_owner


router = APIRouter(prefix="/ops", tags=["ops"])


def _safe_dir_stats(path: Path) -> dict:
    if not path.exists():
        return {"path": str(path), "exists": False, "files": 0, "bytes": 0}
    files = 0
    total = 0
    for file_path in path.rglob("*"):
        if file_path.is_file():
            files += 1
            try:
                total += file_path.stat().st_size
            except OSError:
                pass
    return {"path": str(path), "exists": True, "files": files, "bytes": total}


@router.get("/status")
def ops_status(
    request: Request,
    _: User = Depends(require_owner),
) -> dict:
    now = datetime.now(UTC).replace(tzinfo=None)
    started_at = getattr(request.app.state, "started_at", None)
    uptime_seconds = None
    if isinstance(started_at, datetime):
        uptime_seconds = max(0, int((now - started_at).total_seconds()))

    backups_dir = STORAGE_DIR / "backups"
    backups = sorted(backups_dir.glob("*.sql"), key=lambda p: p.stat().st_mtime, reverse=True) if backups_dir.exists() else []
    latest_backup = backups[0] if backups else None

    db_scheme = DATABASE_URL.split("://", maxsplit=1)[0] if "://" in DATABASE_URL else DATABASE_URL
    return {
        "status": "ok",
        "utc_now": now.isoformat(),
        "started_at": started_at.isoformat() if isinstance(started_at, datetime) else None,
        "uptime_seconds": uptime_seconds,
        "database_scheme": db_scheme,
        "storage": {
            "root": _safe_dir_stats(STORAGE_DIR),
            "uploads": _safe_dir_stats(UPLOADS_DIR),
            "exports": _safe_dir_stats(EXPORTS_DIR),
            "logs": _safe_dir_stats(LOGS_DIR),
        },
        "backups": {
            "directory": str(backups_dir),
            "count": len(backups),
            "latest_file": latest_backup.name if latest_backup else None,
            "latest_mtime": datetime.fromtimestamp(latest_backup.stat().st_mtime, UTC).isoformat()
            if latest_backup
            else None,
            "latest_size_bytes": latest_backup.stat().st_size if latest_backup else None,
        },
        "alerts": {
            "enabled": bool(ALERT_WEBHOOK_URL or ALERT_EMAIL_TO),
            "webhook_configured": bool(ALERT_WEBHOOK_URL),
            "email_configured": bool(ALERT_EMAIL_TO),
            "on_5xx": bool(ALERT_ON_5XX),
            "on_exception": bool(ALERT_ON_EXCEPTION),
            "slow_ms": ALERT_SLOW_MS,
            "min_interval_seconds": ALERT_MIN_INTERVAL_SECONDS,
        },
        "security": {
            "max_failed_login_attempts": MAX_FAILED_LOGIN_ATTEMPTS,
            "login_lockout_minutes": LOGIN_LOCKOUT_MINUTES,
        },
    }
