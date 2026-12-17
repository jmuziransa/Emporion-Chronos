"""Domain models — the ~60-table Postgres schema by domain (Plan §19,
Table 9). Each module registers its tables on the shared Base; the migration
runner (db/) ships with every phase."""

from . import (identity, copying, trading, journal, news, market, fleet,
                bots, hardening, community, practice, social, library)

__all__ = ["identity", "copying", "trading", "journal", "news", "market", "fleet", "bots", "hardening", "community", "practice", "social", "library"]
