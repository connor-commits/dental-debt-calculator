"""ADPP Calculator — Streamlit web app (Streamlit Cloud deployment).

Click-friendly version of the DDSO Alliance Associate Debt Payment
Program calculator. Plug deal-specific numbers into the sidebar, see
results + download the recruiting PDF.
"""
import io
import tempfile

import streamlit as st

from adpp.inputs import (
    PracticeInputs, BuildingInputs, AssociateInputs, PlatformInputs,
    ADPPInputs, TIER_DEFAULTS,
)
from adpp.calculator import ADPPCalculator
from adpp.render import render_recruiting_pdf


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

        st.markdown("**Cap Table**")
        col_a, col_b = st.columns(2)
        with col_a:
            senior_pct = st.number_input(
                "Senior doctor %",
                min_value=0.0, max_value=1.0, value=0.40, step=0.05,
                format="%.2f")
        with col_b:
            buyer_pct = st.number_input(
                "Buyer doctor %",
                min_value=0.0, max_value=1.0, value=0.60, step=0.05,
                format="%.2f")
        if abs(senior_pct + buyer_pct - 1.0) > 0.01:
            st.warning(
                f"⚠️ Senior + Buyer = {(senior_pct + buyer_pct) * 100:.0f}%. "
                f"Should sum to 100%."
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
        col_c, col_d = st.columns(2)
        with col_c:
            entry_cap = st.number_input(
                "Entry cap rate (Day 2 step-up)",
                min_value=0.05, max_value=0.15, value=0.09, step=0.005,
                format="%.3f", disabled=not include_re,
                help="Used to compute Day-2 stabilized value (= NOI / cap).")
        with col_d:
            exit_cap = st.number_input(
                "Exit cap rate (institutional sale)",
                min_value=0.04, max_value=0.10, value=0.07, step=0.005,
                format="%.3f", disabled=not include_re,
                help="Cap rate institutional buyer will use at exit.")
        rent_per_sf = st.number_input(
            "Market rent ($/SF NNN)",
            min_value=10.0, max_value=80.0, value=25.0, step=1.0,
            format="%.1f", disabled=not include_re,
            help="Standard $25/SF NNN benchmark.")
        institutional_year = st.slider(
            "Institutional sale year (from close)",
            min_value=3, max_value=12, value=7,
            disabled=not include_re,
            help="When we sell to institutional buyer at the 7-cap.")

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
            options=["gold", "silver", "bronze"],
            index=0,
            help="Gold = new grad with $400K+ debt joining pre-Bite-1 (10% / 5 yrs). "
                 "Silver = mid-career associate (8% / 4 yrs). "
                 "Bronze = established or post-Bite-1 (5% / 3 yrs).")
        st.caption(
            f"**Selected:** {TIER_DEFAULTS[tier]['equity_pct']*100:.0f}% equity "
            f"over {TIER_DEFAULTS[tier]['vesting_years']} years")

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
            cap_table_pre_associate={"senior": senior_pct,
                                       "rising": buyer_pct},
        ),
        building=BuildingInputs(
            sf=int(building_sf) if include_re else 0,
            seller_ask_price=float(seller_ask_price) if include_re else 0.0,
            market_rent_per_sf=float(rent_per_sf),
            entry_cap=float(entry_cap),
            exit_cap=float(exit_cap),
            institutional_sale_year=int(institutional_year),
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
    b1, b2, b3, b4 = st.columns(4)
    with b1:
        practice_total = sum(y.bucket_contribution.practice_profits
                              for y in results.years)
        st.metric("Practice Profits", f"${practice_total/1000:,.0f}K",
                    "Pro-rata distributions × vested %")
    with b2:
        st.metric("RE Arbitrage",
                    f"${results.re_arbitrage_breakdown['associate_share']*0.712/1000:,.0f}K",
                    f"10% × ${results.re_arbitrage_breakdown['total_arbitrage']/1000:,.0f}K total arb (post-tax)")
    with b3:
        esop_total = (results.esop_total_proceeds["bite_1_gross"]
                      + results.esop_total_proceeds["bite_2_gross"]
                      + results.esop_total_proceeds["warrants_after_tax"])
        st.metric("ESOP (B1 + B2 + Warrants)",
                    f"${esop_total/1000:,.0f}K",
                    "1042-deferred to debt + cash")
    with b4:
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
        ### How it works

        The Associate Debt Payment Program retires associate doctor student
        debt using **four funding buckets** drawn from the practice acquisition:

        1. **Practice Profits** — associate's vested equity % × distributable cash
        2. **RE Arbitrage** — 10% of building arbitrage at institutional sale
        3. **ESOP Proceeds** — Bite 1 + Bite 2 cash & note payments
        4. **IRC §127** — $5,250/year tax-free debt assistance

        For a typical Gold-tier associate ($400K debt) at a $1.5M-collections
        practice with a $500K building, the program retires debt by **Year 6–8**
        and produces ~$400–500K of post-debt wealth (warrants + surplus).
        """
    )
