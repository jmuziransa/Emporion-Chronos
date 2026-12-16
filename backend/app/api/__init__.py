"""API routers — Plan §29's public surface grows in GA; Phase 0 ships the
copier settings + log streaming (§8.4) and the alert/calendar paths."""

from .auth import router as auth_router
from .copiers import router as copiers_router
from .copier_logs import router as copier_logs_router
from .alerts import router as alerts_router
from .monitor import router as monitor_router

__all__ = ["auth_router", "copiers_router", "copier_logs_router", "alerts_router", "monitor_router"]
