"""Crypto utility helpers for wallet operations and chain interactions."""

from dataclasses import dataclass
from typing import Optional
from datetime import datetime
import hashlib
import json

SUPPORTED_CHAINS = {
    "ethereum": {"name": "Ethereum", "symbol": "ETH", "decimals": 18, "rpc": "https://eth.llamarpc.com"},
    "solana": {"name": "Solana", "symbol": "SOL", "decimals": 9, "rpc": "https://api.mainnet-beta.solana.com"},
    "bsc": {"name": "BNB Smart Chain", "symbol": "BNB", "decimals": 18, "rpc": "https://bsc-dataseed.binance.org"},
    "polygon": {"name": "Polygon", "symbol": "MATIC", "decimals": 18, "rpc": "https://polygon-rpc.com"},
    "arbitrum": {"name": "Arbitrum", "symbol": "ARB", "decimals": 18, "rpc": "https://arb1.arbitrum.io/rpc"},
    "base": {"name": "Base", "symbol": "ETH", "decimals": 18, "rpc": "https://mainnet.base.org"},
    "avalanche": {"name": "Avalanche", "symbol": "AVAX", "decimals": 18, "rpc": "https://api.avax.network/ext/bc/C/rpc"},
}


@dataclass
class Wallet:
    address: str
    chain: str
    balance: float = 0.0
    tokens: list = None
    created_at: datetime = None

    def __post_init__(self):
        if self.tokens is None:
            self.tokens = []
        if self.created_at is None:
            self.created_at = datetime.utcnow()

    def to_dict(self) -> dict:
        return {
            "address": self.address,
            "chain": self.chain,
            "balance": self.balance,
            "tokens": [
                {"symbol": t.get("symbol"), "name": t.get("name"),
                 "balance": t.get("balance"), "usd_value": t.get("usd_value")}
                for t in (self.tokens or [])
            ],
        }


def generate_wallet_address(chain: str) -> str:
    """Generate a deterministic mock wallet address for a chain."""
    prefix_map = {
        "ethereum": "0x", "polygon": "0x", "arbitrum": "0x", "base": "0x", "avalanche": "0x",
        "solana": "", "bsc": "0x", "bitcoin": "1",
    }
    prefix = prefix_map.get(chain, "0x")
    chars = "0123456789abcdef"
    address_length = 40 if prefix == "0x" else 32
    hash_input = f"{chain}_{datetime.utcnow().isoformat()}"
    addr = hashlib.sha256(hash_input.encode()).hexdigest()[:address_length]
    return f"{prefix}{addr}"


def calculate_portfolio_total(wallets: list) -> dict:
    """Calculate combined portfolio value across all wallets."""
    total_usd = 0.0
    chain_totals = {}
    asset_counts = 0
    for w in wallets:
        for t in w.get("tokens", []):
            total_usd += t.get("usd_value", 0)
            asset_counts += 1
        chain = w.get("chain", "unknown")
        chain_totals[chain] = chain_totals.get(chain, 0) + w.get("balance", 0)
    return {
        "total_usd": round(total_usd, 2),
        "total_wallets": len(wallets),
        "total_chains": len(chain_totals),
        "total_assets": asset_counts,
        "chain_breakdown": chain_totals,
    }
