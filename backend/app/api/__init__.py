"""API routers — Plan §29's public surface grows in GA; Phase 0 shipped the
copier settings + log streaming (§8.4) and the alert/calendar paths; Phase
1b adds the trading surface (§18.3, §35): venues, accounts, orders, the
risk calculator, the kill switch, reconciliation, the account stream."""

from .auth import router as auth_router
from .copiers import router as copiers_router
from .copier_logs import router as copier_logs_router
from .alerts import router as alerts_router
from .monitor import router as monitor_router
from .trading import router as trading_router
from .fleet import router as fleet_router
from .market import router as market_router
from .bots import router as bots_router
from .hardening import router as hardening_router
from .community import router as community_router
from .replay import router as replay_router
from .practice import router as practice_router
from .analysis import router as analysis_router
from .social import router as social_router
from .library import router as library_router
from .strategies import router as strategies_router

__all__ = ["alerts_router", "analysis_router", "auth_router", "bots_router",
           "community_router", "copier_logs_router", "copiers_router", "fleet_router",
           "hardening_router", "library_router", "market_router", "monitor_router",
           "practice_router", "replay_router", "social_router", "strategies_router",
           "trading_router"]
