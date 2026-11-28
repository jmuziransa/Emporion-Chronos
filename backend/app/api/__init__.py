"""API routers."""
from . import accounts, admin, analytics, auth, copiers, events, market, trading

ALL_ROUTERS = (
    auth.router,
    accounts.router,
    copiers.router,
    trading.router,
    analytics.router,
    market.router,
    events.router,
    admin.router,
)
