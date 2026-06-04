"""ADPP Calculator — Streamlit web app.

Click-friendly version of the ADPP calculator. Open in a browser, plug
numbers into fields on the left, see results + download the recruiting
PDF on the right.

To run:
    cd "/Users/connorfrank/Downloads/Claude Assistant"
    .venv/bin/streamlit run scripts/adpp_app.py

Browser will open automatically at http://localhost:8501
"""
import io
import pathlib
import sys
import tempfile

import streamlit as st

from adpp.inputs import (  # noqa: E402
    PracticeInputs, BuildingInputs, AssociateInputs, PlatformInputs,
    ADPPInputs, TIER_DEFAULTS,
)
from adpp.calculator import ADPPCalculator  # noqa: E402
from adpp.render import render_recruiting_pdf  # noqa: E402


# ---------- Page config ----------
st.set_page_config(
    page_title="DDSO Alliance — ADPP Calculator",
    page_icon="🦷",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------- Header ----------
st.markdown(
    """
    <div style="background: linear-gradient(90deg, #0F2C4A 0%, #1B3A5C 100%);
                padding: 18px 24px; border-radius: 8px; margin-bottom: 16px;
                border-bottom: 3px solid #C8A24A;">
      <div style="color: #C8A24A; font-size: 12px; font-weight: 600;
                  letter-spacing: 1px;">
        DDSO ALLIANCE
      </div>
      <div style="color: white; font-size: 26px; font-weight: 700;
                  font-family: Georgia, serif;">
        Associate Debt Payment Program — Calculator
      </div>
      <div style="color: #C2CCD8; font-size: 13px; font-style: italic;">
        Plug in deal-specific numbers, see your associate's debt-free
        timeline, generate a recruiting PDF.
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ---------- Sidebar — inputs ----------
with st.sidebar:
    st.markdown("### 📋 Deal Inputs")
    st.markdown("*Fill in the numbers, click **Calculate** at bottom.*")

    # ----- Practice -----
    with st.expander("🦷 Practice", expanded=True):
        practice_name = st.text_input(
            "Practice name",
            value="Sample Family Dental",
            help="Practice name as it'll appear on the recruiting PDF.")
        practice_address = st.text_input(
            "Practice address",
            value="123 Main Street, Springfield, IL 62701")
        ttm_collections = st.number_input(
            "TTM Gross Collections ($)",
            min_value=0, value=1_500_000, step=50_000,
            help="Trailing 12-month gross collections.")
        ttm_ebitda = st.number_input(
            "TTM EBITDA ($)",
            min_value=0, value=500_000, step=10_000,
            help="Trailing 12-month EBITDA after add-backs.")
        sba_debt = st.number_input(
            "Buyer doctor's SBA debt ($)",
            min_value=0, value=450_000, step=10_000,
            help="Outstanding SBA loan from buyer's original "
                 "60% acquisition. Refinanced at ESOP Bite 1.")

        st.markdown("**Cap Table at Close** (4-way split — locked 6/2/2026)")
        st.caption(
            "Standard 60/40 deal: 40% seller retained / 60% buyer-side. "
            "The 60% buyer-side splits into 30% M&A team + 15% senior "
            "mentor + 15% junior buyer."
        )
        col_a, col_b = st.columns(2)
        with col_a:
            seller_retained_pct = st.number_input(
                "Seller retained %",
                min_value=0.0, max_value=1.0, value=0.40, step=0.05,
                format="%.2f",
                help="Year-3 Put per LOI. Bought back into platform.")
            senior_mentor_pct = st.number_input(
                "Senior mentor %",
                min_value=0.0, max_value=1.0, value=0.15, step=0.05,
                format="%.2f",
                help="Mentor doctor on the deal (Eggleston / Mund / Tambor profile).")
        with col_b:
            mna_team_pct = st.number_input(
                "M&A team (DDSO) %",
                min_value=0.0, max_value=1.0, value=0.30, step=0.05,
                format="%.2f",
                help="DDSO acquisitions/M&A team for facilitating the deal.")
            junior_buyer_pct = st.number_input(
                "Junior buyer %",
                min_value=0.0, max_value=1.0, value=0.15, step=0.05,
                format="%.2f",
                help="The associate this calculator targets. Fully vested at close.")
        cap_warning_placeholder = st.empty()
        cap_total = (seller_retained_pct + mna_team_pct
                      + senior_mentor_pct + junior_buyer_pct)
        if abs(cap_total - 1.0) > 0.01:
            cap_warning_placeholder.warning(
                f"⚠️ Cap table = {cap_total * 100:.0f}%. Should sum to 100%."
            )

    # ----- Building -----
    with st.expander("🏢 Building (Real Estate)", expanded=True):
        include_re = st.checkbox(
            "Building included in deal?", value=True,
            help="Uncheck if seller is leasing only — RE arbitrage bucket "
                 "becomes $0.")
        building_sf = st.number_input(
            "Building SF", min_value=0, value=3500, step=100,
            disabled=not include_re)
        seller_ask_price = st.number_input(
            "Seller's asking price for building ($)",
            min_value=0, value=500_000, step=25_000,
            disabled=not include_re,
            help="What the seller doctor wants — Day 1 transaction.")
        entry_cap = st.number_input(
            "Exit cap rate (9-cap)",
            min_value=0.05, max_value=0.15, value=0.09, step=0.005,
            format="%.3f", disabled=not include_re,
            help="Stabilized value at the 9-cap. This is THE exit. "
                 "Junior Doctor shares in 25% of the arbitrage "
                 "(Day-1 ask → 9-cap value).")
        rent_per_sf = st.number_input(
            "Market rent ($/SF NNN)",
            min_value=10.0, max_value=80.0, value=25.0, step=1.0,
            format="%.1f", disabled=not include_re,
            help="Standard $25/SF NNN benchmark.")

    # ----- Associate -----
    with st.expander("👨‍⚕️ Associate Doctor", expanded=True):
        associate_name = st.text_input(
            "Associate name",
            value="Dr. Sample Associate, DDS")
        student_debt = st.number_input(
            "Student loan balance ($)",
            min_value=0, value=400_000, step=10_000)
        debt_rate = st.number_input(
            "Loan interest rate",
            min_value=0.02, max_value=0.12, value=0.065, step=0.005,
            format="%.3f")
        amort_years = st.slider(
            "Original loan amortization (years)",
            min_value=10, max_value=30, value=25,
            help="Used for DSO comparison baseline.")

        tier = st.selectbox(
            "Tier",
            options=["buyer", "gold", "silver", "bronze"],
            index=0,
            help="Buyer (NEW DEFAULT 6/2/2026) = 15% equity fully vested "
                 "at close, derived from 60/30/15/15 waterfall. "
                 "Legacy tiers (Gold/Silver/Bronze) = 10%/8%/5% with "
                 "5/4/3-yr vesting — retained for edge-case associate "
                 "grants where the doctor isn't a buyer.")
        _tier_d = TIER_DEFAULTS.get(tier, TIER_DEFAULTS["buyer"])
        if _tier_d["vesting_years"] == 0:
            st.caption(
                f"**Selected:** {_tier_d['equity_pct']*100:.0f}% equity, "
                f"**fully vested at close** (no vesting schedule)")
        else:
            st.caption(
                f"**Selected:** {_tier_d['equity_pct']*100:.0f}% equity "
                f"over {_tier_d['vesting_years']} years")

        state = st.text_input(
            "State (for individual-mode tax calc)",
            value="CA", max_chars=2)

        section_127 = st.checkbox(
            "Enroll in IRC §127 ($5,250/yr tax-free)",
            value=True,
            help="Always-on tax-efficient layer. Made permanent under "
                 "SECURE 2.0.")

    # ----- Platform / ESOP timing -----
    with st.expander("📅 ESOP Timing (Platform)", expanded=False):
        bite_1_year = st.slider(
            "ESOP Bite 1 year (from close)",
            min_value=1, max_value=8, value=3,
            help="When 49% sells to ESOP. Default Year 3 per CSG.")
        bite_2_year = st.slider(
            "ESOP Bite 2 year (from close)",
            min_value=4, max_value=12, value=5,
            help="When remaining 51% sells. Default Year 5.")
        warrants_year = st.slider(
            "Warrants exercise year",
            min_value=10, max_value=18, value=14,
            help="Year warrants pay out — typically ~2040 if Bite 1 = 2027.")

    # ----- Tax mode -----
    with st.expander("💰 Tax Settings", expanded=False):
        tax_mode = st.radio(
            "Tax model",
            options=["Platform-blended (42%)", "Individual (state-aware)"],
            index=0,
            help="Platform mode uses CSG's 42% blended rate across all "
                 "doctors. Individual mode applies real federal + NIIT + "
                 "actual state.")

    st.markdown("---")
    calculate_clicked = st.button(
        "📊 Calculate ADPP", type="primary", use_container_width=True)


# ---------- Build inputs ----------
def build_adpp_inputs():
    return ADPPInputs(
        practice=PracticeInputs(
            name=practice_name,
            address=practice_address,
            ttm_collections=float(ttm_collections),
            ttm_ebitda=float(ttm_ebitda),
            sba_debt_outstanding=float(sba_debt),
            cap_table_pre_associate={
                "seller_retained": seller_retained_pct,
                "mna_team":        mna_team_pct,
                "senior_mentor":   senior_mentor_pct,
                "junior_buyer":    junior_buyer_pct,
            },
        ),
        building=BuildingInputs(
            sf=int(building_sf) if include_re else 0,
            seller_ask_price=float(seller_ask_price) if include_re else 0.0,
            market_rent_per_sf=float(rent_per_sf),
            entry_cap=float(entry_cap),
            # 6/2/2026: there is no separate institutional exit. The
            # exit IS the 9-cap. We collapse exit_cap to entry_cap and
            # push institutional_sale_year past the horizon so the
            # platform-only spread is never modeled or shown.
            exit_cap=float(entry_cap),
            institutional_sale_year=99,
            include_in_deal=include_re,
        ),
        associate=AssociateInputs(
            name=associate_name,
            student_debt=float(student_debt),
            debt_rate=float(debt_rate),
            original_amort_years=int(amort_years),
            tier=tier,
            state=state.upper() if state else "CA",
            section_127_enrolled=section_127,
        ),
        platform=PlatformInputs(
            esop_bite_1_year=int(bite_1_year),
            esop_bite_2_year=int(bite_2_year),
            warrants_year=int(warrants_year),
            individual_mode=(tax_mode == "Individual (state-aware)"),
        ),
    )


# ---------- Main panel ----------
if calculate_clicked or st.session_state.get("results"):
    if calculate_clicked:
        try:
            inputs = build_adpp_inputs()
            results = ADPPCalculator(inputs).calculate()
            st.session_state["results"] = results
        except Exception as e:
            st.error(f"❌ Error: {e}")
            st.stop()

    results = st.session_state["results"]
    inputs = results.inputs

    # ----- Headline KPIs -----
    st.markdown("### 📈 Results")
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.metric(
            "Debt-Free Year",
            f"Year {results.debt_free_year}" if results.debt_free_year is not None else "Not retired",
            delta="🎉 Milestone" if results.debt_free_year else "Adjust inputs",
            delta_color="normal" if results.debt_free_year else "inverse",
        )
    with k2:
        st.metric(
            "Paid Toward Debt",
            f"${results.total_to_debt/1000:,.0f}K",
            delta=f"vs ${(inputs.associate.student_debt + results.dso_comparison.dso_total_interest_paid_over_25y)/1000:,.0f}K at DSO over 25 yrs",
            delta_color="inverse",
        )
    with k3:
        wealth = results.total_surplus_to_associate + results.total_warrants_after_tax
        st.metric(
            "Post-Debt Wealth",
            f"${wealth/1000:,.0f}K",
            delta="After-tax cash + warrants",
        )
    with k4:
        st.metric(
            "Total Program Value",
            f"${results.total_program_value_full/1000:,.0f}K",
            delta="Debt retired + lifetime value",
        )

    # ----- Bucket breakdown -----
    st.markdown("---")
    st.markdown("### 🪣 Where the value comes from")
    b1, b2, b3, b4, b5 = st.columns(5)
    with b1:
        practice_total = sum(y.bucket_contribution.practice_profits
                              for y in results.years)
        st.metric("Practice Profits", f"${practice_total/1000:,.0f}K",
                    f"{inputs.associate.equity_pct*100:.0f}% × distributable")
    with b2:
        # 6/2/2026: 25% of the 9-cap arb only.
        re_share_gross = results.re_arbitrage_breakdown["associate_share"]
        share_pct = results.re_arbitrage_breakdown["associate_share_pct"] * 100
        nine_cap_total = results.re_arbitrage_breakdown["nine_cap_total"]
        st.metric("RE Arbitrage",
                    f"${re_share_gross*0.712/1000:,.0f}K",
                    f"{share_pct:.0f}% × ${nine_cap_total/1000:,.0f}K "
                    f"9-cap arb (post-tax)")
    with b3:
        esop_total = (results.esop_total_proceeds["bite_1_gross"]
                      + results.esop_total_proceeds["bite_2_gross"]
                      + results.esop_total_proceeds["warrants_after_tax"])
        st.metric("ESOP (B1 + B2 + Warrants)",
                    f"${esop_total/1000:,.0f}K",
                    "1042-deferred to debt + cash")
    with b4:
        sars_total = sum(y.bucket_contribution.sars
                          for y in results.years)
        st.metric("SARs", f"${sars_total/1000:,.0f}K",
                    "Annual cash-settled appreciation (post-tax)")
    with b5:
        s127_total = sum(y.bucket_contribution.section_127
                          for y in results.years)
        st.metric("§127 Layer", f"${s127_total/1000:,.0f}K",
                    "Tax-free debt assistance")

    # ----- Year-by-year table -----
    st.markdown("---")
    st.markdown("### 📅 Year-by-Year Breakdown")
    import pandas as pd
    df_rows = []
    for y in results.years:
        b = y.bucket_contribution
        df_rows.append({
            "Year": f"Y{y.year}",
            "Event": (y.label.replace(f"Year {y.year} ", "")
                       .strip(" ()") or ""),
            "Vested": f"{y.associate_vested_pct*100:.1f}%",
            "Practice Profits": f"${b.practice_profits:,.0f}",
            "RE Arbitrage": f"${b.re_arbitrage:,.0f}",
            "ESOP Cash": f"${b.esop_cash:,.0f}",
            "ESOP Notes": f"${b.esop_note_pi:,.0f}",
            "§127": f"${b.section_127:,.0f}",
            "Applied to Debt": f"${y.applied_to_debt:,.0f}",
            "Surplus": f"${y.surplus_to_associate:,.0f}",
            "Debt EOY": f"${y.debt_at_year_end:,.0f}",
        })
    df = pd.DataFrame(df_rows)
    st.dataframe(df, use_container_width=True, hide_index=True)

    # ----- Debt curve -----
    st.markdown("---")
    st.markdown("### 📉 Debt Balance Trajectory")
    chart_df = pd.DataFrame({
        "Year": [y.year for y in results.years],
        "Debt Balance ($)": [y.debt_at_year_end for y in results.years],
    })
    st.line_chart(chart_df, x="Year", y="Debt Balance ($)", height=300)

    # ----- DSO comparison -----
    st.markdown("---")
    st.markdown("### 🆚 vs. Corporate DSO")
    comp_df = pd.DataFrame({
        "Outcome": [
            "Years to debt-free",
            "Total student-loan payments",
            "Interest paid over loan life",
            "Equity ownership",
            "ESOP Bite 1 + Bite 2 + Warrants",
            "RE arbitrage allocation",
            "§127 tax-free assistance",
            "Liquid wealth at end of program",
            "Clinical autonomy",
            "Path to ownership",
        ],
        "Corporate DSO Path": [
            f"{inputs.associate.original_amort_years} years",
            f"${(inputs.associate.student_debt + results.dso_comparison.dso_total_interest_paid_over_25y):,.0f}",
            f"${results.dso_comparison.dso_total_interest_paid_over_25y:,.0f}",
            "None",
            "$0",
            "$0",
            "$0 (no DSO offers)",
            "$0",
            "Lost (corporate mandates)",
            "None",
        ],
        "DDSO Alliance ADPP": [
            f"Year {results.debt_free_year}" if results.debt_free_year else "—",
            f"${results.total_to_debt:,.0f}",
            f"${results.total_to_debt - inputs.associate.student_debt:,.0f}" if results.debt_free_year else "—",
            f"{inputs.associate.equity_pct*100:.0f}% (vested by Y{inputs.associate.vesting_years})",
            f"${(results.esop_total_proceeds['bite_1_gross'] + results.esop_total_proceeds['bite_2_gross'] + results.esop_total_proceeds['warrants_after_tax']):,.0f}",
            f"${results.re_arbitrage_breakdown['associate_share']:,.0f}",
            f"$5,250/yr × ~{inputs.associate.vesting_years + 2} yrs",
            f"${results.total_surplus_to_associate + results.total_warrants_after_tax:,.0f}",
            "Preserved",
            "Embedded — partner from Day 1",
        ],
    })
    st.dataframe(comp_df, use_container_width=True, hide_index=True)

    # ----- PDF download -----
    st.markdown("---")
    st.markdown("### 📥 Download Recruiting PDF")
    col_dl1, col_dl2 = st.columns([1, 3])
    with col_dl1:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            render_recruiting_pdf(results, tmp.name)
            with open(tmp.name, "rb") as f:
                pdf_bytes = f.read()
        safe_name = (inputs.associate.name.replace(" ", "_")
                       .replace(",", "").replace(".", ""))
        st.download_button(
            label="⬇️ Download PDF",
            data=pdf_bytes,
            file_name=f"ADPP_Recruiting_{safe_name}.pdf",
            mime="application/pdf",
            use_container_width=True,
            type="primary",
        )
    with col_dl2:
        st.info(
            "💡 **Tip:** This 3-page PDF is designed for emailing or "
            "screen-sharing on a recruiting call. It shows the headline "
            "numbers, year-by-year detail, and DSO comparison — formatted "
            "for the doctor."
        )

else:
    # ----- Empty state -----
    st.info(
        "👈 **Fill in the deal inputs in the left sidebar**, then click "
        "**Calculate ADPP** at the bottom. You'll see results below and be "
        "able to download a recruiting PDF."
    )
    st.markdown(
        """
        ### How it works (locked 6/2/2026)

        The Associate Debt Payment Program retires Junior Buyer Doctor student
        debt using **five funding layers** drawn from the practice acquisition:

        1. **Practice Profits** — Junior's 15% equity × distributable cash
           (15% derived from the 60/30/15/15 waterfall: 40% seller / 30% M&A
           team / 15% senior mentor / **15% junior buyer**)
        2. **RE Arbitrage** — **25% of the 9-cap arbitrage** (the gap
           between the seller's Day-1 ask and the stabilized 9-cap value)
        3. **ESOP Proceeds** — Bite 1 (49%) + Bite 2 (51%) cash & note payments,
           plus warrants
        4. **SARs** — annual cash-settled equity-appreciation payouts per the
           CSG Master DDS One framework
        5. **IRC §127** — $5,250/year tax-free debt assistance

        For a typical Junior Buyer Doctor ($400K debt) at a $1.5M-collections
        practice with a $500K building, the program retires debt by
        **Year 4–6** and produces meaningful post-debt liquidity from SARs,
        warrants, and surplus distributions.
        """
    )
