"""Scenario rules. Partial official snapshots can screen, never authorize or simulate."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, PositiveInt, model_validator

CONFIG = Path(__file__).resolve().parents[1] / "config" / "prop"
Clock = Literal["intraday", "end_of_day"]
VERDICT = "The programme is not economically viable."


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class Rules(Strict):
    name: str = Field(min_length=1, max_length=128)
    version: PositiveInt
    kind: Literal["hypothetical"]
    nominal_usd: PositiveFloat
    target_usd: PositiveFloat
    daily_loss_usd: PositiveFloat
    static_drawdown_usd: PositiveFloat
    trailing_drawdown_usd: PositiveFloat | None
    drawdown_check: Clock
    daily_check: Clock
    max_best_day_fraction: float = Field(gt=0, le=1)
    minimum_trading_days: PositiveInt
    maximum_evaluation_sessions: PositiveInt | None
    allow_news: bool
    allow_overnight: bool
    allow_weekend: bool
    max_orders_per_session: PositiveInt | None
    trader_share: float = Field(gt=0, le=1)
    evaluation_fee_usd: float = Field(ge=0)
    reset_fee_usd: float = Field(ge=0)
    max_resets: int = Field(ge=0, le=10)
    subscription_usd: float = Field(ge=0)
    payout_wait_sessions: PositiveInt
    payout_min_trading_days: PositiveInt
    min_withdrawal_usd: PositiveFloat
    max_withdrawal_usd: PositiveFloat
    retained_profit_usd: float = Field(ge=0)
    minimum_post_withdrawal_headroom_usd: PositiveFloat
    withdrawal_fee_usd: float = Field(ge=0)
    require_flat: bool

    @model_validator(mode="after")
    def limits(self):
        if (
            max(self.daily_loss_usd, self.static_drawdown_usd, self.trailing_drawdown_usd or 0)
            > self.nominal_usd
        ):
            raise ValueError("Loss allowance exceeds nominal balance")
        if self.min_withdrawal_usd > self.max_withdrawal_usd:
            raise ValueError("Withdrawal minimum exceeds maximum")
        return self

    @classmethod
    def load(cls, path: Path = CONFIG / "hypothetical-v1.json"):
        return cls.model_validate_json(path.read_bytes())


class Evidence(Strict):
    """Facts for a partial consistency and payout screen, not a compliance decision."""

    stage: Literal["evaluation", "funded"]
    calendar_days: PositiveInt
    positions: int = Field(ge=0)
    valid_profit_usd: float
    best_position_usd: float = Field(ge=0)
    flat: bool
    shortest_add_to_reduction_seconds: float = Field(ge=0)
    smallest_win_per_share_usd: float = Field(ge=0)


def max_swing_screen(evidence: Evidence | None = None) -> dict:
    import json

    spec = json.loads((CONFIG / "trade-the-pool-max-swing-v1.json").read_text())
    blockers = []
    if evidence is not None:
        e = evidence
        if e.stage == "evaluation":
            if e.positions < spec["minimum_positions"]:
                blockers.append("minimum_positions")
            if e.calendar_days > spec["evaluation_calendar_days"]:
                blockers.append("evaluation_deadline_before_any_extensions")
        else:
            if e.calendar_days < spec["payout_min_calendar_days"]:
                blockers.append("payout_interval")
            if e.valid_profit_usd < spec["payout_min_profit_usd"]:
                blockers.append("payout_min_profit")
            if spec["must_be_flat"] and not e.flat:
                blockers.append("open_orders_or_positions")
        if e.valid_profit_usd <= 0 or e.best_position_usd > (
            spec["best_position_fraction"][e.stage] * e.valid_profit_usd
        ):
            blockers.append("position_consistency")
        if e.shortest_add_to_reduction_seconds < spec["minimum_duration_seconds"]:
            blockers.append("review_trade_duration")
        if e.smallest_win_per_share_usd < spec["minimum_profit_per_share_usd"]:
            blockers.append("review_trade_distance")
    return {
        "snapshot": spec,
        "potential_blockers": blockers,
        "status": "UNVERIFIED",
        "probabilities": None,
        "decision": VERDICT,
        "reason": "Insufficient evidence for a positive net payout.",
    }
