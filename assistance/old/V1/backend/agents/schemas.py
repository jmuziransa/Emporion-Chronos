from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class PortfolioRating(str, Enum):
    BUY = "buy"
    OVERWEIGHT = "overweight"
    HOLD = "hold"
    UNDERWEIGHT = "underweight"
    SELL = "sell"


class TraderAction(str, Enum):
    BUY = "buy"
    HOLD = "hold"
    SELL = "sell"


class ResearchPlan(BaseModel):
    recommendation: str = Field(description="Investment recommendation")
    rationale: str = Field(description="Reasoning behind recommendation")
    strategic_actions: list = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0, le=1)


class TraderProposal(BaseModel):
    action: TraderAction = TraderAction.HOLD
    symbol: str = ""
    quantity: float = 0
    order_type: str = "market"
    confidence: float = Field(default=0.5, ge=0, le=1)
    reasoning: str = ""


class PortfolioDecision(BaseModel):
    rating: PortfolioRating = PortfolioRating.HOLD
    executive_summary: str = ""
    investment_thesis: str = ""
    price_target: Optional[float] = None
    time_horizon: str = "medium"
    risk_level: str = "moderate"


class AnalystReport(BaseModel):
    analyst_type: str = ""
    symbol: str = ""
    summary: str = ""
    sentiment: float = 0
    confidence: float = 0
    key_findings: list = []
    data_sources: list = []
