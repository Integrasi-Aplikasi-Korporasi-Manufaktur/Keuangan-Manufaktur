from pathlib import Path

from .repository import append_audit, append_journal, snapshot

DASHBOARD_PAGE = Path(__file__).resolve().parent / "static" / "index.html"

__all__ = ["DASHBOARD_PAGE", "append_audit", "append_journal", "snapshot"]
