"""API routers."""
from . import (accounts, admin, analytics, auth, copiers, events, groups, market,
               monitoring, smart, strategies, trading)

ALL_ROUTERS = (
    auth.router,
    accounts.router,
    copiers.router,
    groups.router,
    strategies.router,
    smart.router,
    trading.router,
    analytics.router,
    market.router,
    monitoring.router,
    events.router,
    admin.router,
)
