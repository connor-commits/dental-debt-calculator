"""Dataclasses for ADPP calculator inputs.

All money in dollars. All rates as decimals (0.42 = 42%).

==========================================================================
6/2/2026 REWRITE — locked-in changes per Connor + CSG May-2026 deck
==========================================================================
1. Junior doctor's PRACTICE EQUITY is now a flat 15%, fully vested at
   close. Derivation (locked 6/2/2026):
       Standard 60/40 deal → 40% Seller Retained / 60% Buyer-side
       Buyer-side 60% splits → 30% M&A acquisitions team
                              + 15% Senior Mentor Doctor
                              + 15% Junior Buyer Doctor (this is the
                                associate the calculator is built for)
   Tier-based equity (gold/silver/bronze) is now legacy — the "buyer"
   tier is the default. Legacy tiers retained for edge cases.

2. Real-estate arbitrage allocated to the junior is now THE 9-CAP
   ARBITRAGE ONLY (Day-1 ask → 9-cap step-up). The further 9→7-cap
   institutional sale spread STAYS WITH THE PLATFORM and is NOT
   shared with the associate. Junior's share of the 9-cap arb is
   now 25% (was 10%).

3. SARs are added as a simple additive layer per the CSG slide-31
   junior-doctor projection. SARs are cash-settled (ordinary-income
   tax) and intentionally framed as "extra liquidity" — NOT the
   headline.

4. Internal note (kept OUT of recruiting brief per Connor):
   Junior Doctor signs on the practice SBA acquisition debt only;
   real-estate financing is handled by the platform.
==========================================================================
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ---------- Tier defaults ----------
# `buyer` is the NEW default (locked 6/2/2026). gold/silver/bronze are
# kept for legacy / edge-case overrides only.
TIER_DEFAULTS = {
    "buyer":  {"equity_pct": 0.15, "vesting_years": 0},  # NEW default — 15% fully vested at close
    "gold":   {"equity_pct": 0.10, "vesting_years": 5},  # LEGACY — pre-6/2/2026 tier
    "silver": {"equity_pct": 0.08, "vesting_years": 4},  # LEGACY
    "bronze": {"equity_pct": 0.05, "vesting_years": 3},  # LEGACY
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
    sba_debt_outstanding: float = 0.0  # practice-level SBA at year 0 (Junior signs)
    # Cap table at close (locked 6/2/2026).
    #   seller_retained: 40% (Year-3 Put per LOI; bought back into platform)
    #   mna_team:        30% (DDSO acquisitions/M&A team for facilitation)
    #   senior_mentor:   15% (mentor doctor — Eggleston / Mund / Tambor profile)
    #   junior_buyer:    15% (the associate this calculator targets)
    # Legacy keys senior/rising still accepted for backward compatibility.
    cap_table_pre_associate: Dict[str, float] = field(
        default_factory=lambda: {
            "seller_retained": 0.40,
            "mna_team":        0.30,
            "senior_mentor":   0.15,
            "junior_buyer":    0.15,
        })
    ebitda_growth_curve: List[float] = field(
        default_factory=lambda: list(DEFAULT_EBITDA_GROWTH))
    pre_esop_distributable_pct: float = 0.85  # fraction of EBITDA distributable pre-ESOP


# ---------- Building ----------
@dataclass
class BuildingInputs:
    """Real-estate inputs.

    LOCKED 6/2/2026: the arbitrage shared with the Junior Doctor is
    the 9-cap arbitrage ONLY (Day-1 seller ask → 9-cap entry-value
    step-up). The further 9→7-cap institutional sale spread STAYS
    WITH THE PLATFORM and is intentionally NOT included in the
    junior's allocation. Junior's share of the 9-cap arb is now
    **25%** (was 10%).
    """
    sf: int
    seller_ask_price: float                  # what the seller doctor wants — Day 1
    market_rent_per_sf: float = 25.0         # standard $25 NNN benchmark
    entry_cap: float = 0.09                  # Day 2 step-up cap rate (9-cap)
    exit_cap: float = 0.07                   # institutional exit cap rate (7-cap) — platform-only
    institutional_sale_year: int = 7         # institutional sale year (no associate share)
    include_in_deal: bool = True
    associate_arbitrage_share: float = 0.25  # 6/2/2026: 25% of the 9-cap arb (was 10%)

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
        """The 9-cap arbitrage — the ONLY arb the Junior Doctor shares in."""
        return max(0.0, self.day_2_value - self.seller_ask_price)

    # Backward-compatible alias for any caller using the new vocabulary.
    @property
    def nine_cap_arbitrage(self) -> float:
        return self.day_2_arbitrage

    @property
    def institutional_arbitrage(self) -> float:
        """The 9→7-cap institutional spread — PLATFORM-ONLY (not shared with junior)."""
        return max(0.0, self.institutional_exit_value - self.day_2_value)

    @property
    def total_arbitrage(self) -> float:
        return self.day_2_arbitrage + self.institutional_arbitrage

    @property
    def associate_re_allocation_gross(self) -> float:
        """Gross dollars of RE arb allocated to the Junior Doctor.

        LOCKED 6/2/2026: 25% × 9-cap arb only. Institutional spread
        not shared.
        """
        return self.day_2_arbitrage * self.associate_arbitrage_share


# ---------- Associate ----------
@dataclass
class AssociateInputs:
    """The Junior Buyer Doctor — recipient of the ADPP.

    LOCKED 6/2/2026: default tier is "buyer" (15% equity, fully vested
    at close). Legacy gold/silver/bronze tiers retained for edge cases
    where vesting is required (e.g., a pure associate on a
    discretionary equity grant rather than a buyer-doctor deal).
    """
    name: str
    student_debt: float
    debt_rate: float = 0.065          # 6.5% — typical dental school refinanced rate
    original_amort_years: int = 25
    tier: str = "buyer"               # buyer (default 6/2/2026) / gold / silver / bronze (legacy)
    join_year: int = 0                # year offset relative to platform vintage
    state: str = "CA"
    section_127_enrolled: bool = True
    section_127_amount: float = 5250.0  # IRC §127 max, made permanent SECURE 2.0

    # Optional per-vintage overrides — leave None to use TIER_DEFAULTS[tier]
    equity_pct_override: Optional[float] = None
    vesting_years_override: Optional[int] = None

    # Cliff vesting structure (LEGACY — buyer tier ignores this)
    cliff_years: int = 5
    graduation_buyout_active: bool = True

    # SARs annual payouts (locked 6/2/2026 — defaults from CSG slide 31
    # Junior Doctor projection, $K in nominal dollars by program year).
    # Per Connor: keep this layer SIMPLE and ADDITIVE — not the headline.
    # Assumes the junior is part of the upcoming vintage. SARs payouts
    # are cash-settled equity appreciation, taxed as ordinary income.
    # Values are PER-PRACTICE per-junior, year 1 → year 10.
    sars_annual_payouts: List[float] = field(default_factory=lambda: [
        71_000,    # Year 1
        82_000,    # Year 2 (Δ from $153K cumulative reading)
        93_000,    # Year 3 (Δ from $246K cumulative reading)
        192_000,   # Year 4 (Δ from $438K cumulative reading)
        # Years 5–10 modeled as steady-state warrant-amortizing-equity
        # appreciation; the deck's chart bars include warrants alongside
        # SARs so this is the conservative SARs-only floor:
        90_000,    # Year 5
        100_000,   # Year 6
        110_000,   # Year 7
        125_000,   # Year 8
        140_000,   # Year 9
        160_000,   # Year 10
        # 10-yr SARs cumulative floor: ~$1.16M (vs CSG chart's broader
        # $860K cumulative junior-doctor figure which omits some warrant
        # value — the developer can dial these per vintage as the CSG
        # term sheets land).
    ])

    @property
    def equity_pct(self) -> float:
        if self.equity_pct_override is not None:
            return self.equity_pct_override
        return TIER_DEFAULTS[self.tier]["equity_pct"]

    @property
    def vesting_years(self) -> int:
        if self.vesting_years_override is not None:
            return self.vesting_years_override
        return TIER_DEFAULTS[self.tier]["vesting_years"]

    @property
    def annual_vesting_pct(self) -> float:
        # Safe-divide: 0-year vesting means fully vested at close, so
        # no incremental accrual line.
        if self.vesting_years <= 0:
            return self.equity_pct
        return self.equity_pct / self.vesting_years

    @property
    def is_fully_vested_at_close(self) -> bool:
        """True when there's no vesting schedule — full equity day-1."""
        return self.vesting_years <= 0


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
    sars_tax_rate: float = 0.42                 # 6/2/2026 — SARs cash-settled = ordinary income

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
