"""ADPP Calculator — year-by-year debt-paydown simulation.

Models the four funding buckets (RE arbitrage, practice profits,
ESOP proceeds, §127 layer) and produces a year-by-year trajectory
of associate debt balance, bucket contributions, distributions,
and surplus cash flows.

All math derived from:
  - DDSO_ESOP_Reference_v2 (Drive: Templates/ESOP Reference/)
  - ADPP_Framework_v1.2 (Drive: Templates/Associate Debt Payment Program/)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .inputs import (
    ADPPInputs,
    DEFAULT_POST_BITE1_DISTRIBUTABLE_FRAC,
)


# ---------- Result types ----------
@dataclass
class CapTableSnapshot:
    senior_pct: float
    buyer_pct: float
    associate_pct: float
    esop_pct: float = 0.0


@dataclass
class BucketContribution:
    """All amounts are POST-TAX dollars actually applied to debt.

    6/2/2026: `sars` added as a simple additive layer per the CSG
    Master DDS One deck. SARs are cash-settled equity appreciation
    taxed as ordinary income.
    """
    practice_profits: float = 0.0
    re_arbitrage: float = 0.0
    esop_cash: float = 0.0
    esop_note_pi: float = 0.0
    section_127: float = 0.0
    sars: float = 0.0   # 6/2/2026 — cash-settled SARs payouts (post-tax)

    @property
    def total(self) -> float:
        return (self.practice_profits + self.re_arbitrage
                + self.esop_cash + self.esop_note_pi
                + self.section_127 + self.sars)


@dataclass
class YearlyResult:
    year: int                        # 0 = closing year, 1 = year 1 of program, etc.
    label: str                       # e.g., "Year 0 (Close)" or "Year 3 (Bite 1)"
    practice_ebitda: float
    practice_distributable: float
    associate_vested_pct: float
    associate_acceleration_event: bool
    cap_table: CapTableSnapshot
    debt_at_year_start: float
    interest_accrued: float
    bucket_contribution: BucketContribution
    applied_to_debt: float
    surplus_to_associate: float      # post-tax cash to associate when debt = 0
    debt_at_year_end: float
    cumulative_paid: float
    notes: List[str] = field(default_factory=list)


@dataclass
class DSOComparison:
    """Side-by-side: what would associate make at a corporate DSO?"""
    dso_base_salary: float = 250_000
    dso_signing_bonus: float = 50_000
    dso_loan_assistance_per_year: float = 0   # most DSOs offer none
    dso_years_to_debt_free: int = 25          # standard amortization
    dso_total_principal_paid_over_25y: float = 0
    dso_total_interest_paid_over_25y: float = 0


@dataclass
class ADPPResults:
    inputs: ADPPInputs
    years: List[YearlyResult]
    debt_free_year: Optional[int]    # None if not retired in horizon
    total_to_debt: float             # cumulative principal+interest paid
    total_surplus_to_associate: float
    total_warrants_after_tax: float  # paid out at warrants_year, separate from debt cycle
    re_arbitrage_breakdown: Dict[str, float]   # day_2, institutional, total, associate_share
    esop_total_proceeds: Dict[str, float]      # bite_1_gross, bite_2_gross, warrants
    dso_comparison: DSOComparison

    @property
    def total_program_value_year_5(self) -> float:
        """Cumulative debt-paid + cash surplus through Year 5."""
        return sum(y.applied_to_debt + y.surplus_to_associate
                   for y in self.years if y.year <= 5)

    @property
    def total_program_value_year_10(self) -> float:
        return sum(y.applied_to_debt + y.surplus_to_associate
                   for y in self.years if y.year <= 10)

    @property
    def total_program_value_full(self) -> float:
        return (sum(y.applied_to_debt + y.surplus_to_associate for y in self.years)
                + self.total_warrants_after_tax)


# ---------- Helpers ----------
def pmt_annual(principal: float, annual_rate: float, n_years: int) -> float:
    """Standard mortgage-style annual P&I payment."""
    if principal <= 0 or n_years <= 0:
        return 0.0
    if annual_rate == 0:
        return principal / n_years
    r = annual_rate
    n = n_years
    return principal * r * (1 + r) ** n / ((1 + r) ** n - 1)


# ---------- Calculator ----------
class ADPPCalculator:
    """Year-by-year ADPP simulation engine."""

    def __init__(self, inputs: ADPPInputs):
        self.inputs = inputs
        self.horizon = inputs.horizon_years
        self.b1 = inputs.platform.esop_bite_1_year
        self.b2 = inputs.platform.esop_bite_2_year
        self.warrants_year = inputs.platform.warrants_year

    # ----- Pre-compute schedules -----

    def _project_ebitda(self) -> List[float]:
        """EBITDA projection, applying CSG growth curve."""
        out = [self.inputs.practice.ttm_ebitda]
        curve = self.inputs.practice.ebitda_growth_curve
        for yr in range(1, self.horizon):
            growth = curve[yr - 1] if yr - 1 < len(curve) else 0.05
            out.append(out[-1] * (1 + growth))
        return out

    def _practice_distributable_schedule(self,
                                          ebitda_by_year: List[float]
                                          ) -> List[float]:
        """Distributable cash flow to non-ESOP equity, by year.

        Pre-Bite-1: EBITDA × pre_esop_distributable_pct (default 0.85)
        Post-Bite-1, Years 0-3 since Bite 1: scaled by CSG curve [0.37, 0.52, 0.70, 0.89]
        Post-Bite-2: returns to EBITDA × pre_esop_distributable_pct (S-Corp era, debt gone)
        """
        out = []
        for yr in range(self.horizon):
            ebitda = ebitda_by_year[yr]
            pre_esop_distributable = ebitda * self.inputs.practice.pre_esop_distributable_pct
            if yr < self.b1:
                # Pre-Bite-1
                out.append(pre_esop_distributable)
            elif yr < self.b2:
                # Between Bite 1 and Bite 2 — CSG suppression curve
                idx = yr - self.b1
                frac = (DEFAULT_POST_BITE1_DISTRIBUTABLE_FRAC[idx]
                        if idx < len(DEFAULT_POST_BITE1_DISTRIBUTABLE_FRAC)
                        else DEFAULT_POST_BITE1_DISTRIBUTABLE_FRAC[-1])
                out.append(pre_esop_distributable * frac)
            else:
                # Post-Bite-2: ESOP owns 100%, no distributions to old equity
                out.append(0.0)
        return out

    def _vested_pct_pre_acceleration(self, year: int) -> float:
        """Vested equity % at end of `year` (before any ESOP acceleration).

        6/2/2026: when `vesting_years == 0` (the new default for the
        "buyer" tier), associate is fully vested at close (year 0).
        """
        a = self.inputs.associate
        # Fully-vested-at-close path (new default for 15% buyer tier)
        if a.is_fully_vested_at_close:
            return a.equity_pct
        if year < 1:
            return 0.0
        if year >= a.vesting_years:
            return a.equity_pct
        return min(a.equity_pct, year * a.annual_vesting_pct)

    def _vested_pct_post_acceleration(self, year: int,
                                        bite_1_year: int) -> float:
        """Vested equity, with full acceleration at Bite 1 if before vesting completes."""
        a = self.inputs.associate
        # Fully-vested-at-close path — no acceleration logic needed
        if a.is_fully_vested_at_close:
            return a.equity_pct
        # If we are at or after Bite 1, and Bite 1 is before vesting completes,
        # associate is fully vested at full equity_pct.
        if year >= bite_1_year and bite_1_year <= a.vesting_years:
            return a.equity_pct
        return self._vested_pct_pre_acceleration(year)

    def _cap_table_evolution(self) -> List[CapTableSnapshot]:
        """Cap table by year.

        6/2/2026 REWRITE — Four-way split at close:
            seller_retained  (40%) — bought back at Year-3 Put per LOI
            mna_team         (30%) — DDSO M&A / acquisitions team
            senior_mentor    (15%) — mentor doctor on the deal
            junior_buyer     (15%) — the associate this calculator targets

        CapTableSnapshot keeps three legacy columns for downstream
        renderers (senior_pct / buyer_pct / associate_pct / esop_pct):
            senior_pct   = seller_retained + senior_mentor (selling-side allies)
            buyer_pct    = mna_team (DDSO platform / acquisitions team slot)
            associate_pct = junior_buyer's stake (the doctor we're modeling)
            esop_pct     = ESOP ownership after each bite

        If the legacy {senior, rising} dict is provided (older callers
        from before 6/2/2026), we fall back to the old behavior.
        """
        a = self.inputs.associate
        cap = self.inputs.practice.cap_table_pre_associate
        snapshots = []

        # ---- New 4-way split (6/2/2026 default) ----
        if "junior_buyer" in cap or "mna_team" in cap:
            seller_retained = cap.get("seller_retained", 0.40)
            mna_team        = cap.get("mna_team", 0.30)
            senior_mentor   = cap.get("senior_mentor", 0.15)
            junior_default  = cap.get("junior_buyer", 0.15)

            for yr in range(self.horizon):
                # Junior's actual share = the equity_pct from associate inputs
                # (defaults to 15% via buyer tier; can be overridden)
                vested = self._vested_pct_post_acceleration(yr, self.b1)
                # Pre-acceleration: junior holds `vested` of total;
                # any unvested portion sits in M&A team's slot.
                junior_slot = vested
                unvested = max(0.0, junior_default - vested)
                # `buyer_pct` legacy column carries the M&A + unvested junior
                buyer_slot  = mna_team + unvested
                senior_slot = seller_retained + senior_mentor  # selling-side allies

                if yr < self.b1:
                    snapshots.append(CapTableSnapshot(
                        senior_pct=senior_slot,
                        buyer_pct=buyer_slot,
                        associate_pct=junior_slot,
                        esop_pct=0.0,
                    ))
                elif yr < self.b2:
                    # 49% to ESOP; all owners diluted by 51%
                    snapshots.append(CapTableSnapshot(
                        senior_pct=senior_slot * 0.51,
                        buyer_pct=buyer_slot * 0.51,
                        associate_pct=junior_slot * 0.51,
                        esop_pct=0.49,
                    ))
                else:
                    # Bite 2 complete — ESOP owns 100% on a tax basis
                    snapshots.append(CapTableSnapshot(
                        senior_pct=0.0,
                        buyer_pct=0.0,
                        associate_pct=0.0,
                        esop_pct=1.0,
                    ))
            return snapshots

        # ---- LEGACY path (pre-6/2/2026 senior/rising callers) ----
        senior_base = cap.get("senior", 0.40)
        if "rollup" in cap:
            senior_base = 0.0
            buyer_base = 1.0
        else:
            buyer_base = cap.get("rising", 0.60)

        for yr in range(self.horizon):
            vested = self._vested_pct_post_acceleration(yr, self.b1)
            if yr < self.b1:
                snapshots.append(CapTableSnapshot(
                    senior_pct=senior_base,
                    buyer_pct=buyer_base - vested,
                    associate_pct=vested,
                    esop_pct=0.0,
                ))
            elif yr < self.b2:
                snapshots.append(CapTableSnapshot(
                    senior_pct=senior_base * 0.51,
                    buyer_pct=(buyer_base - vested) * 0.51,
                    associate_pct=vested * 0.51,
                    esop_pct=0.49,
                ))
            else:
                snapshots.append(CapTableSnapshot(
                    senior_pct=0.0,
                    buyer_pct=0.0,
                    associate_pct=0.0,
                    esop_pct=1.0,
                ))
        return snapshots

    def _re_arbitrage_schedule(self) -> Dict[int, float]:
        """Returns {year: associate_re_allocation} — gross dollars.

        6/2/2026 LOCKED CHANGE: Junior Doctor shares in the 9-cap
        arbitrage ONLY (Day-1 → 9-cap step-up). The further 9→7-cap
        institutional spread stays with the platform and is NOT
        allocated to the associate. Junior's share is 25% (was 10%).
        """
        b = self.inputs.building
        if not b.include_in_deal:
            return {}
        # 9-cap arbitrage allocation — paid in Year 1
        nine_cap_share = b.day_2_arbitrage * b.associate_arbitrage_share
        return {
            1: nine_cap_share,
            # No associate allocation at institutional_sale_year — that's
            # platform-only. Year intentionally omitted.
        }

    def _esop_schedule(self) -> Dict[int, Dict[str, float]]:
        """Returns ESOP gross proceeds + note amortization by year.

        At Bite 1 (year self.b1): cash + first year of note P&I begin.
        Notes amortize over seller_note_amort_years.
        Same for Bite 2 (year self.b2).
        Warrants paid in self.warrants_year (gross).
        """
        p = self.inputs.platform
        a = self.inputs.associate
        # Effective associate equity for ESOP proceeds (with acceleration)
        effective_equity = (a.equity_pct
                            if self.b1 <= a.vesting_years
                            else self._vested_pct_pre_acceleration(self.b1))

        # Bite 1
        b1_gross = effective_equity * p.bite_1_per_practice_proceeds
        b1_cash = b1_gross * p.cash_pct_at_esop
        b1_notes = b1_gross * p.notes_pct_at_esop
        b1_note_pi = pmt_annual(b1_notes, p.seller_note_rate,
                                  p.seller_note_amort_years)

        # Bite 2 (associate retains effective_equity through Bite 2,
        # selling remaining 51% × effective_equity)
        b2_gross = effective_equity * p.bite_2_per_practice_proceeds
        b2_cash = b2_gross * p.cash_pct_at_esop
        b2_notes = b2_gross * p.notes_pct_at_esop
        b2_note_pi = pmt_annual(b2_notes, p.seller_note_rate,
                                  p.seller_note_amort_years)

        # Warrants — gross at warrants_year
        warrants_gross = effective_equity * p.warrants_per_practice_gross_2040

        schedule = {}
        # Bite 1 cash + notes
        for y in range(self.b1, self.b1 + p.seller_note_amort_years):
            schedule.setdefault(y, {"cash": 0.0, "note_pi": 0.0,
                                      "note_principal": 0.0,
                                      "label": ""})
            if y == self.b1:
                schedule[y]["cash"] += b1_cash
                schedule[y]["label"] = "Bite 1"
            schedule[y]["note_pi"] += b1_note_pi
        # Bite 2 cash + notes
        for y in range(self.b2, self.b2 + p.seller_note_amort_years):
            schedule.setdefault(y, {"cash": 0.0, "note_pi": 0.0,
                                      "note_principal": 0.0,
                                      "label": ""})
            if y == self.b2:
                schedule[y]["cash"] += b2_cash
                schedule[y]["label"] = ("Bite 2" if not schedule[y]["label"]
                                         else schedule[y]["label"] + " + Bite 2")
            schedule[y]["note_pi"] += b2_note_pi
        # Warrants
        if self.warrants_year < self.horizon:
            schedule.setdefault(self.warrants_year, {"cash": 0.0, "note_pi": 0.0,
                                                      "note_principal": 0.0,
                                                      "label": "Warrants"})
            # Warrants do NOT go to debt (per framework — debt should be gone).
            # We track them in a separate field on results.
        return schedule

    def _sars_schedule(self) -> Dict[int, float]:
        """Returns {year: sars_gross_payout} for the Junior Doctor.

        6/2/2026: simple additive layer per CSG slide 31. Annual
        amounts come straight from `AssociateInputs.sars_annual_payouts`
        (default schedule aligns with CSG's "next vintage" Junior
        Doctor projection). SARs are cash-settled, taxed ordinary.
        """
        a = self.inputs.associate
        schedule: Dict[int, float] = {}
        for offset, gross in enumerate(a.sars_annual_payouts, start=1):
            yr = offset  # Year 1 → first index, Year 2 → second, etc.
            if yr < self.horizon:
                schedule[yr] = gross
        return schedule

    def _esop_totals(self) -> Dict[str, float]:
        p = self.inputs.platform
        a = self.inputs.associate
        effective_equity = (a.equity_pct
                            if self.b1 <= a.vesting_years
                            else self._vested_pct_pre_acceleration(self.b1))
        b1_gross = effective_equity * p.bite_1_per_practice_proceeds
        b2_gross = effective_equity * p.bite_2_per_practice_proceeds
        warrants_gross = effective_equity * p.warrants_per_practice_gross_2040
        return {
            "bite_1_gross": b1_gross,
            "bite_2_gross": b2_gross,
            "warrants_gross": warrants_gross,
            "warrants_after_tax": warrants_gross * (1 - p.warrant_tax_rate),
        }

    # ----- Main simulation -----

    def calculate(self) -> ADPPResults:
        i = self.inputs
        a = i.associate
        p = i.platform
        b = i.building

        ebitda_by_year = self._project_ebitda()
        distributable_by_year = self._practice_distributable_schedule(ebitda_by_year)
        cap_table = self._cap_table_evolution()
        re_arb_schedule = self._re_arbitrage_schedule()
        esop_schedule = self._esop_schedule()
        esop_totals = self._esop_totals()
        sars_schedule = self._sars_schedule()  # 6/2/2026 — additive SARs layer

        debt = a.student_debt
        cumulative_paid = 0.0
        cumulative_surplus = 0.0
        years: List[YearlyResult] = []
        debt_free_year: Optional[int] = None

        for yr in range(self.horizon):
            label = f"Year {yr}"
            if yr == 0:
                label += " (Close)"
            elif yr == self.b1:
                label += " (Bite 1)"
            elif yr == self.b2:
                label += " (Bite 2)"
            elif yr == b.institutional_sale_year:
                label += " (Inst. RE Sale)"
            elif yr == self.warrants_year:
                label += " (Warrants)"

            notes_log: List[str] = []

            # Vested % this year (pre-acceleration for early years; full at/after Bite 1)
            vested = self._vested_pct_post_acceleration(yr, self.b1)
            acceleration_event = (yr == self.b1
                                   and self.b1 <= a.vesting_years
                                   and self._vested_pct_pre_acceleration(yr) < a.equity_pct)
            if acceleration_event:
                notes_log.append(
                    f"ESOP acceleration: {self._vested_pct_pre_acceleration(yr):.1%} → "
                    f"{a.equity_pct:.1%} at Bite 1"
                )

            # ----- Interest accrual -----
            # No interest in Year 0 (close); accrual starts Year 1
            interest_accrued = debt * a.debt_rate if (yr > 0 and debt > 0) else 0.0
            debt_with_interest = debt + interest_accrued

            # ----- Bucket contributions -----
            buckets = BucketContribution()

            # Practice profits — vested % × distributable
            if yr > 0 and yr < self.b2:
                # Distributions only flow Years 1 to (Bite 2 - 1)
                # After Bite 2, ESOP owns 100% and no distributions to old equity
                practice_share = vested * distributable_by_year[yr]
                # Apply ordinary-income tax (W-2 bonus treatment)
                practice_post_tax = practice_share * (1 - p.ordinary_income_rate)
                buckets.practice_profits = practice_post_tax

            # RE arbitrage allocation — 9-cap arb only, Year 1
            # (6/2/2026: no institutional-year allocation to associate)
            if yr in re_arb_schedule:
                re_gross = re_arb_schedule[yr]
                re_post_tax = re_gross * (1 - p.ltcg_rate)
                buckets.re_arbitrage = re_post_tax
                if yr == 1:
                    share_pct = b.associate_arbitrage_share
                    notes_log.append(
                        f"RE 9-cap arbitrage allocation: "
                        f"{share_pct:.0%} × ${b.day_2_arbitrage:,.0f} = "
                        f"${re_gross:,.0f} (post-tax ${re_post_tax:,.0f})"
                    )

            # ESOP cash + note P&I (1042-deferred treats as pre-tax against debt)
            if yr in esop_schedule:
                buckets.esop_cash = esop_schedule[yr]["cash"]
                buckets.esop_note_pi = esop_schedule[yr]["note_pi"]
                if esop_schedule[yr]["label"]:
                    notes_log.append(
                        f"ESOP {esop_schedule[yr]['label']}: cash "
                        f"${buckets.esop_cash:,.0f} + note P&I "
                        f"${buckets.esop_note_pi:,.0f}"
                    )

            # §127 layer (annual, while debt > 0)
            if debt > 0 and a.section_127_enrolled:
                buckets.section_127 = a.section_127_amount

            # SARs layer (6/2/2026) — cash-settled ordinary-income payouts.
            # Goes to debt first if any remains; otherwise pure liquidity.
            if yr in sars_schedule:
                sars_gross = sars_schedule[yr]
                sars_post_tax = sars_gross * (1 - p.sars_tax_rate)
                buckets.sars = sars_post_tax
                notes_log.append(
                    f"SARs annual payout: ${sars_gross:,.0f} gross → "
                    f"${sars_post_tax:,.0f} post-tax"
                )

            total_payment = buckets.total

            # ----- Apply payment to debt -----
            applied = min(total_payment, debt_with_interest)
            surplus = max(0.0, total_payment - debt_with_interest)
            new_debt = max(0.0, debt_with_interest - applied)

            # ----- Warrants event (separate from debt cycle) -----
            if yr == self.warrants_year:
                warrants_post_tax = esop_totals["warrants_after_tax"]
                surplus += warrants_post_tax
                notes_log.append(
                    f"ESOP Warrants exercised — ${warrants_post_tax:,.0f} "
                    f"after-tax to associate (debt already retired)"
                )

            # Smart cap surplus: if Bite 2 hit and debt cleared, surplus goes to associate
            if surplus > 0 and debt_free_year is None:
                debt_free_year = yr
                notes_log.append(
                    f"Debt-free at Year {yr} 🎉 — surplus ${surplus:,.0f} "
                    f"to associate (post-tax)"
                )

            cumulative_paid += applied
            cumulative_surplus += surplus

            years.append(YearlyResult(
                year=yr,
                label=label,
                practice_ebitda=ebitda_by_year[yr],
                practice_distributable=distributable_by_year[yr],
                associate_vested_pct=vested,
                associate_acceleration_event=acceleration_event,
                cap_table=cap_table[yr],
                debt_at_year_start=debt,
                interest_accrued=interest_accrued,
                bucket_contribution=buckets,
                applied_to_debt=applied,
                surplus_to_associate=surplus,
                debt_at_year_end=new_debt,
                cumulative_paid=cumulative_paid,
                notes=notes_log,
            ))

            debt = new_debt

        # Build RE arbitrage breakdown (6/2/2026: associate shares 9-cap arb ONLY)
        re_breakdown = {
            "day_2_total": b.day_2_arbitrage,
            "nine_cap_total": b.day_2_arbitrage,                  # alias for clarity
            "institutional_total": b.institutional_arbitrage,     # platform-only
            "total_arbitrage": b.total_arbitrage,
            "associate_share": b.day_2_arbitrage * b.associate_arbitrage_share,
            "associate_share_pct": b.associate_arbitrage_share,   # 0.25 default
            "platform_retained": (b.day_2_arbitrage *
                                   (1 - b.associate_arbitrage_share)
                                   + b.institutional_arbitrage),
        }

        # DSO comparison baseline
        # Rough math: standard $300K associate salary at corporate DSO,
        # paying ~$24K/yr toward $400K loan over 25 years.
        dso = DSOComparison()
        # Total interest over 25 years on $400K @ 6.5%: ~$410K
        # Total principal+interest paid: ~$810K
        # We'll compute properly:
        if a.student_debt > 0:
            yearly_pmt = pmt_annual(a.student_debt, a.debt_rate,
                                     a.original_amort_years)
            dso.dso_total_principal_paid_over_25y = a.student_debt
            dso.dso_total_interest_paid_over_25y = (
                yearly_pmt * a.original_amort_years - a.student_debt
            )

        return ADPPResults(
            inputs=i,
            years=years,
            debt_free_year=debt_free_year,
            total_to_debt=cumulative_paid,
            total_surplus_to_associate=cumulative_surplus,
            total_warrants_after_tax=esop_totals["warrants_after_tax"],
            re_arbitrage_breakdown=re_breakdown,
            esop_total_proceeds=esop_totals,
            dso_comparison=dso,
        )
