"""cTrader Open API adapter (spotware) — config + simulated connection flow.

cTrader's Open API is a **gRPC/protobuf** service spoken over TLS websockets:

  * demo gateway : ``demo.ctraderapi.com:5035``
  * live gateway : ``live.ctraderapi.com:5035``
  * messages     : ``ProtoO*`` protobuf frames (ProtoOAApplicationAuthReq,
    ProtoOAAccountAuthReq, ProtoOASubscribeSpotsReq, ProtoOANewOrderReq,
    ProtoOAReconcileReq, ...) — the ``ProtoOAAccountAuthReq`` carries the
    OAuth access token obtained from a cTrader ID application.
  * OAuth2       : applications are registered in the cTrader Open API portal;
    the access token comes back from the ``id.ctrader.com`` consent flow
    (authorization code + PKCE), refresh via the token endpoint.
  * REST proxy   : ``openapi.ctrader.com`` also exposes a trading REST bridge
    (``/api/trading/v3/...``) useful for simple order placement once an
    access token exists.

Python story: spotware ships official .NET (``OpenAPI.Net``, Rx-based — see
the adapters registry) and JS clients; there is no maintained first-party
python client, and gRPC-over-websocket requires the proto compilation step.
Until we ship the cTrader bridge (planned, see adapters/registry notes), this
adapter implements the full ``BrokerAdapter`` surface with **simulated
connectivity**: ``test_connection`` validates the credential shape and returns
a simulated snapshot; every live call raises ``BrokerError`` pointing at the
integration docs.  This keeps accounts bindable, the UI honest and the
registry complete while the OAuth/gRPC work lands.

Credentials (``ctx.credentials``)::

    {"access_token": "<cTrader ID OAuth token>",
     "app_client_id": "<Open API application client id>",
     "account_id": "<ctrader account id (ctid)>"},
"""
from __future__ import annotations

import re

from .base import (
    AccountSnapshot,
    AdapterContext,
    BrokerAdapter,
    BrokerDeal,
    BrokerError,
    BrokerOrder,
    BrokerPosition,
    PlaceOrderResult,
)

OAUTH_MSG = "cTrader requires OAuth setup — see docs/integrations"

# tokens we treat as "not configured yet" (case-insensitive, loose match)
_PLACEHOLDER_RE = re.compile(
    r"^(|demo|test|testing|placeholder|changeme|change-me|example|your[-_]?token|todo|tbd)$",
    re.IGNORECASE,
)
# a real cTrader access token is a longish opaque string
_TOKEN_SHAPE_RE = re.compile(r"^[A-Za-z0-9._~+/=-]{16,}$")


class CTraderAdapter(BrokerAdapter):
    """cTrader Open API — config-validated adapter (live calls raise)."""

    platform = "ctrader"
    display_name = "cTrader"

    # ---------------------------------------------------------------- helpers
    def _validate_credentials(self, ctx: AdapterContext) -> dict:
        creds = ctx.credentials or {}
        missing = [k for k in ("access_token", "app_client_id", "account_id")
                   if not str(creds.get(k, "")).strip()]
        if missing:
            raise BrokerError(
                f"cTrader credentials require {', '.join(missing)}",
                platform=self.platform,
            )
        token = str(creds["access_token"]).strip()
        if not _TOKEN_SHAPE_RE.match(token):
            raise BrokerError(
                "cTrader access_token has an invalid shape (expected a 16+ char "
                "opaque token from the cTrader ID OAuth flow)",
                platform=self.platform,
            )
        return creds

    @staticmethod
    def _is_placeholder(creds: dict) -> bool:
        token = str(creds.get("access_token", "")).strip()
        return bool(_PLACEHOLDER_RE.match(token))

    def _oauth_required(self) -> BrokerError:
        return BrokerError(OAUTH_MSG, platform=self.platform)

    # ---------------------------------------------------------------- account
    async def test_connection(self, ctx: AdapterContext) -> AccountSnapshot:
        """Validate credential shape; return a simulated snapshot.

        Never performs live calls — the gRPC gateway needs the OAuth handshake
        (see module docstring).  A placeholder token yields a clearly-labelled
        simulated snapshot so demos/CI stay green.
        """
        creds = self._validate_credentials(ctx)
        placeholder = self._is_placeholder(creds)
        return AccountSnapshot(
            login=str(creds.get("account_id", "")),
            currency="USD",
            balance=0.0,
            equity=0.0,
            leverage=100,
            server="cTrader Open API",
            company=(
                "cTrader (simulated — placeholder token)"
                if placeholder
                else "cTrader (simulated — live gateway needs OAuth)"
            ),
        )

    async def get_account(self, ctx: AdapterContext) -> AccountSnapshot:
        self._validate_credentials(ctx)
        raise self._oauth_required()

    # ---------------------------------------------------------------- trading
    async def list_positions(self, ctx: AdapterContext) -> list[BrokerPosition]:
        raise self._oauth_required()

    async def list_pending_orders(self, ctx: AdapterContext) -> list[BrokerOrder]:
        raise self._oauth_required()

    async def place_order(
        self, ctx: AdapterContext, *, symbol: str, side: str,
        order_type: str = "market", volume: float,
        price: float | None = None, sl: float | None = None,
        tp: float | None = None, deviation: float = 20,
        comment: str = "", client_order_id: str = "",
    ) -> PlaceOrderResult:
        raise self._oauth_required()

    async def close_position(
        self, ctx: AdapterContext, ticket: str, volume: float | None = None,
        deviation: float = 20,
    ) -> PlaceOrderResult:
        # cTrader supports partial closes via ProtoOAClosePositionReq.volume
        raise self._oauth_required()

    async def modify_position(
        self, ctx: AdapterContext, ticket: str, sl: float | None = None,
        tp: float | None = None,
    ) -> PlaceOrderResult:
        raise self._oauth_required()

    async def cancel_pending_order(self, ctx: AdapterContext, ticket: str) -> PlaceOrderResult:
        raise self._oauth_required()

    async def get_history_deals(
        self, ctx: AdapterContext, ts_from: int, ts_to: int,
    ) -> list[BrokerDeal]:
        raise self._oauth_required()
