"""Dataclasses for ADPP calculator inputs.

All money in dollars. All rates as decimals (0.42 = 42%).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ---------- Tier defaults ----------
TIER_DEFAULTS = {
    "gold":   {"equity_pct": 0.10, "vesting_years": 5},  # New grad, $400K+ debt, pre-Bite-1
    "silver": {"equity_pct": 0.08, "vesting_years": 4},  # 1–3 yr associate, $200–400K, pre-Bite-1
    "bronze": {"equity_pct": 0.05, "vesting_years": 3},  # Established or post-Bite-1
}

# CSG growth curve (per ESOP Reference v2 §16):
#   Y1 +22.5%, Y2-4 +10%, Y5+ +5%
DEFAULT_EBITDA_GROWTH = [0.225, 0.10, 0.10, 0.10, 0.05, 0.05, 0.05, 0.05,
                         0.05, 0.05, 0.05, 0.05, 0.05]

# CSG distributable-cash trajectory post-Bite-1 (per ESOP Reference v2 §3):
# Pre-ESOP: 100% baseline; post-Bite-1 yr1 -63%, yr2 -48%, yr3 -30%, yr4 -11%
# After Bite 2 (full ESOP, S-Corp), distributions normalize to ~85% of EBITDA.
DEFAULT_POST_BITE1_DISTRIBUTABLE_FRAC = [0.37, 0.52, 0.70, 0.89]
# Index = years since Bite 1 occurred (0 = Bite 1 year, 1 = year after, ...)


# ---------- Practice ----------
@dataclass
class PracticeInputs:
    name: str
    address: str
    ttm_collections: float
    ttm_ebitda: float
    sba_debt_outstanding: float = 0.0  # buyer doctor's outstanding SBA at year 0
    cap_table_pre_associate: Dict[str, float] = field(
        default_factory=lambda: {"senior": 0.40, "rising": 0.60})
    ebitda_growth_curve: List[float] = field(
        default_factory=lambda: list(DEFAULT_EBITDA_GROWTH))
    pre_esop_distributable_pct: float = 0.85  # fraction of EBITDA distributable pre-ESOP


# ---------- Building ----------
@dataclass
class BuildingInputs:
    sf: int
    seller_ask_price: float                  # what the seller doctor wants — Day 1
    market_rent_per_sf: float = 25.0         # standard $25 NNN benchmark
    entry_cap: float = 0.09                  # Day 2 step-up cap rate
    exit_cap: float = 0.07                   # institutional exit cap rate
    institutional_sale_year: int = 7         # year of institutional sale
    include_in_deal: bool = True
    associate_arbitrage_share: float = 0.10  # 10% per Connor

    @property
    def annual_noi(self) -> float:
        return self.sf * self.market_rent_per_sf

    @property
    def day_2_value(self) -> float:
        return self.annual_noi / self.entry_cap

    @property
    def institutional_exit_value(self) -> float:
        return self.annual_noi / self.exit_cap

    @property
    def day_2_arbitrage(self) -> float:
        return max(0.0, self.day_2_value - self.seller_ask_price)

    @property
    def institutional_arbitrage(self) -> float:
        return max(0.0, self.institutional_exit_value - self.day_2_value)

    @property
    def total_arbitrage(self) -> float:
        return self.day_2_arbitrage + self.institutional_arbitrage


# ---------- Associate ----------
@dataclass
class AssociateInputs:
    name: str
    student_debt: float
    debt_rate: float = 0.065          # 6.5% — typical dental school refinanced rate
    original_amort_years: int = 25
    tier: str = "gold"                # gold/silver/bronze
    join_year: int = 0                # year offset relative to platform
    state: str = "CA"
    section_127_enrolled: bool = True
    section_127_amount: float = 5250.0  # IRC §127 max, made permanent SECURE 2.0

    # Cliff vesting structure with my proposed graduation buyout (Years 4–5)
    cliff_years: int = 5
    graduation_buyout_active: bool = True

    @property
    def equity_pct(self) -> float:
        return TIER_DEFAULTS[self.tier]["equity_pct"]

    @property
    def vesting_years(self) -> int:
        return TIER_DEFAULTS[self.tier]["vesting_years"]

    @property
    def annual_vesting_pct(self) -> float:
        return self.equity_pct / self.vesting_years


# ---------- Platform / ESOP ----------
@dataclass
class PlatformInputs:
    """ESOP + platform-level economics (CSG Master DDS One feasibility)."""
    # ESOP timing (years from associate join date)
    esop_bite_1_year: int = 3
    esop_bite_2_year: int = 5

    # Per-practice ESOP proceeds (CSG numbers, per ESOP Reference v2)
    bite_1_per_practice_proceeds: float = 1_846_000   # 49% sale, $1.846M per practice
    bite_2_per_practice_proceeds: float = 3_080_000   # 51% remaining at Bite 2 (per CSG $308M / 100)
    cash_pct_at_esop: float = 0.39                    # 39% cash, 61% notes (CSG)
    notes_pct_at_esop: float = 0.61
    seller_note_rate: float = 0.06                    # 6% per CSG
    seller_note_amort_years: int = 7                  # matches bank loan amort

    # Warrants (Bite 2 issuance, ~$1.82M per practice gross by 2040)
    warrants_per_practice_gross_2040: float = 1_820_000
    warrants_year: int = 14                           # ~2040 if Bite 1 = 2027

    # QRP assumptions
    qrp_yield: float = 0.0525
    qrp_leverage: float = 0.80   # 80% accessible after 20% down
    qrp_down_payment: float = 0.20

    # Tax rates
    blended_capgains_rate: float = 0.42         # platform mode: 20% LTCG + 3.8% NIIT + ~5% state + ordinary income blend
    individual_mode: bool = False
    individual_state_rate: float = 0.05         # if individual_mode = True, override
    ordinary_income_rate: float = 0.42          # for practice profit allocation (W-2 bonus)
    ltcg_rate: float = 0.288                    # 20% LTCG + 3.8% NIIT + 5% state
    warrant_tax_rate: float = 0.24              # CSG approximation

    # Platform fee economics (per ESOP Reference v2 §11)
    platform_fee_per_practice: float = 248_000
    platform_fee_refund: float = 156_000


# ---------- Composite ----------
@dataclass
class ADPPInputs:
    practice: PracticeInputs
    building: BuildingInputs
    associate: AssociateInputs
    platform: PlatformInputs = field(default_factory=PlatformInputs)
    horizon_years: int = 15   # Year 0 (close) through Year 14 (warrants)
