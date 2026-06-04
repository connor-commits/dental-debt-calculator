"""ADPP recruiting PDF renderer.

Produces a doctor-facing one-pager (or multi-page deck) showing:
  - Header: associate name + practice + DDSO branding
  - Big "Year N: DEBT-FREE" callout
  - Year-by-year debt curve (visual)
  - Bucket contribution summary
  - DDSO vs corporate DSO comparison
  - Total program value at Year 5/10/end

Uses reportlab native graphics (no matplotlib dependency).
"""
from __future__ import annotations

import pathlib
from typing import List, Tuple

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import LETTER, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as canvas_mod
from reportlab.platypus import (
    Frame, KeepInFrame, Paragraph, Spacer, Table, TableStyle,
)

from .calculator import ADPPResults
from .inputs import ADPPInputs


# ---------- Branding ----------
NAVY = colors.HexColor("#0F2C4A")
NAVY_DEEP = colors.HexColor("#0B2238")
GOLD = colors.HexColor("#C8A24A")
GOLD_LIGHT = colors.HexColor("#E0BD5F")
GREEN = colors.HexColor("#3F8170")
GREEN_BG = colors.HexColor("#E8F2EC")
RED = colors.HexColor("#C03A3A")
CREAM = colors.HexColor("#EFE8DA")
HAIR = colors.HexColor("#D4CCB8")
INK = colors.HexColor("#2A2A2A")
INK_LIGHT = colors.HexColor("#5C5C5C")
ROW_ALT = colors.HexColor("#F8F4EB")

# ---------- Page geometry: 16:9 landscape (slide format) ----------
PAGE_W = 13.333 * inch
PAGE_H = 7.5 * inch
MARGIN_X = 0.55 * inch
HEADER_H = 0.85 * inch


# ---------- Styles ----------
ss = getSampleStyleSheet()

def _ps(name, **kw):
    return ParagraphStyle(name, parent=ss["Normal"], **kw)


STY = {
    "title_xl": _ps("TitleXL", fontName="Times-Bold", fontSize=30,
                       leading=34, textColor=NAVY, spaceAfter=4),
    "subtitle": _ps("Subtitle", fontName="Helvetica-Oblique", fontSize=13,
                       leading=16, textColor=INK_LIGHT, spaceAfter=10),
    "section_h": _ps("SectionH", fontName="Helvetica-Bold", fontSize=12,
                          leading=15, textColor=NAVY, spaceBefore=8,
                          spaceAfter=4),
    "body": _ps("Body", fontName="Helvetica", fontSize=10, leading=13,
                   textColor=INK, spaceAfter=4),
    "body_bold": _ps("BodyBold", fontName="Helvetica-Bold", fontSize=10,
                          leading=13, textColor=INK, spaceAfter=4),
    "small": _ps("Small", fontName="Helvetica", fontSize=8.5, leading=11,
                    textColor=INK_LIGHT, spaceAfter=2),
    "small_bold": _ps("SmallBold", fontName="Helvetica-Bold", fontSize=8.5,
                          leading=11, textColor=INK, spaceAfter=2),
    "td": _ps("TD", fontName="Helvetica", fontSize=8.5, leading=11,
                  textColor=INK, alignment=TA_LEFT),
    "td_right": _ps("TDR", fontName="Helvetica", fontSize=8.5, leading=11,
                        textColor=INK, alignment=TA_RIGHT),
    "td_right_bold": _ps("TDRB", fontName="Helvetica-Bold", fontSize=8.5,
                              leading=11, textColor=INK, alignment=TA_RIGHT),
    "td_th": _ps("TDH", fontName="Helvetica-Bold", fontSize=8.5, leading=11,
                      textColor=colors.white, alignment=TA_LEFT),
    "td_th_r": _ps("TDHR", fontName="Helvetica-Bold", fontSize=8.5,
                        leading=11, textColor=colors.white,
                        alignment=TA_RIGHT),
    "callout_label": _ps("CalloutLab", fontName="Helvetica-Bold",
                               fontSize=10, leading=12, textColor=GOLD,
                               alignment=TA_CENTER),
    "callout_amt": _ps("CalloutAmt", fontName="Times-Bold", fontSize=36,
                            leading=40, textColor=GOLD_LIGHT,
                            alignment=TA_CENTER),
    "callout_caption": _ps("CalloutCap", fontName="Helvetica-Oblique",
                                 fontSize=9, leading=11,
                                 textColor=colors.HexColor("#A8B5C0"),
                                 alignment=TA_CENTER),
    "td_green_bg": _ps("TDGreen", fontName="Helvetica-Bold", fontSize=8.5,
                            leading=11,
                            textColor=colors.HexColor("#1F6F4A"),
                            alignment=TA_RIGHT),
    "td_red": _ps("TDRed", fontName="Helvetica", fontSize=8.5, leading=11,
                       textColor=RED, alignment=TA_RIGHT),
}


def _money(x: float, decimals: int = 0) -> str:
    if x is None:
        return "—"
    if abs(x) < 1:
        return "$0"
    fmt = f",.{decimals}f"
    return f"${x:{fmt}}"


def _pct(x: float, decimals: int = 1) -> str:
    return f"{x * 100:.{decimals}f}%"


# ---------- Page chrome ----------
def _draw_chrome(canvas: canvas_mod.Canvas, page_label: str = ""):
    """Navy header bar + gold rule + cream body bg."""
    canvas.saveState()
    # cream bg
    canvas.setFillColor(CREAM)
    canvas.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    # navy header
    canvas.setFillColor(NAVY)
    canvas.rect(0, PAGE_H - HEADER_H, PAGE_W, HEADER_H, fill=1, stroke=0)
    # gold rule
    canvas.setFillColor(GOLD)
    canvas.rect(0, PAGE_H - HEADER_H - 0.04 * inch, PAGE_W,
                  0.04 * inch, fill=1, stroke=0)
    # left brand
    canvas.setFillColor(GOLD)
    canvas.setFont("Helvetica-Bold", 11)
    canvas.drawString(MARGIN_X, PAGE_H - 0.35 * inch,
                        "DDSO ALLIANCE  •  ASSOCIATE DEBT PAYMENT PROGRAM")
    canvas.setFillColor(colors.HexColor("#C2CCD8"))
    canvas.setFont("Helvetica", 9)
    canvas.drawString(MARGIN_X, PAGE_H - 0.55 * inch,
                        "Confidential  •  Recruiting Brief")
    if page_label:
        canvas.setFillColor(GOLD)
        canvas.setFont("Times-Bold", 12)
        tw = canvas.stringWidth(page_label, "Times-Bold", 12)
        canvas.drawString(PAGE_W - MARGIN_X - tw, PAGE_H - 0.42 * inch,
                            page_label)
    canvas.restoreState()


def _kpi_tile(canvas, x, y, w, h, label, amount, caption,
                amount_color=GOLD_LIGHT, bg_color=NAVY_DEEP):
    """Large KPI tile."""
    canvas.saveState()
    canvas.setFillColor(bg_color)
    canvas.roundRect(x, y, w, h, 0.08 * inch, fill=1, stroke=0)
    # label (top)
    canvas.setFillColor(colors.HexColor("#D6E0EA"))
    canvas.setFont("Helvetica-Bold", 9)
    tw = canvas.stringWidth(label, "Helvetica-Bold", 9)
    canvas.drawString(x + (w - tw) / 2, y + h - 0.30 * inch, label)
    # amount (centered)
    canvas.setFillColor(amount_color)
    canvas.setFont("Times-Bold", 28)
    tw2 = canvas.stringWidth(amount, "Times-Bold", 28)
    canvas.drawString(x + (w - tw2) / 2, y + h * 0.40, amount)
    # caption
    canvas.setFillColor(colors.HexColor("#A8B5C0"))
    canvas.setFont("Helvetica-Oblique", 9)
    tw3 = canvas.stringWidth(caption, "Helvetica-Oblique", 9)
    canvas.drawString(x + (w - tw3) / 2, y + 0.20 * inch, caption)
    canvas.restoreState()


def _draw_debt_curve(canvas, x, y, w, h, results: ADPPResults):
    """Year-by-year debt balance line chart (custom drawing)."""
    canvas.saveState()
    # Frame
    canvas.setFillColor(colors.white)
    canvas.setStrokeColor(HAIR)
    canvas.setLineWidth(0.5)
    canvas.rect(x, y, w, h, fill=1, stroke=1)

    # Title
    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica-Bold", 11)
    canvas.drawString(x + 0.15 * inch, y + h - 0.30 * inch,
                        "Debt Balance — Year-by-Year")

    # Data
    years = [yr.year for yr in results.years]
    debts = [yr.debt_at_year_end for yr in results.years]
    if not debts:
        canvas.restoreState()
        return

    # Plot area
    plot_x = x + 0.45 * inch
    plot_y = y + 0.50 * inch
    plot_w = w - 0.65 * inch
    plot_h = h - 1.0 * inch

    # Axes
    max_debt = max(max(debts), results.inputs.associate.student_debt)
    n = len(years)

    # Y-axis labels (0 at bottom, max at top — standard orientation)
    canvas.setFillColor(INK_LIGHT)
    canvas.setFont("Helvetica", 7.5)
    for i in range(5):
        v = max_debt * (i / 4)
        py = plot_y + plot_h * (i / 4)
        label = f"${v / 1000:.0f}K"
        canvas.drawRightString(plot_x - 0.05 * inch, py - 2, label)
        canvas.setStrokeColor(colors.HexColor("#EEE8DD"))
        canvas.setLineWidth(0.3)
        canvas.line(plot_x, py, plot_x + plot_w, py)

    # X-axis labels (every 2 years)
    for i, yr in enumerate(years):
        if i % 2 == 0:
            px = plot_x + plot_w * (i / max(1, n - 1))
            canvas.setFillColor(INK_LIGHT)
            canvas.setFont("Helvetica", 7.5)
            tw = canvas.stringWidth(f"Y{yr}", "Helvetica", 7.5)
            canvas.drawString(px - tw / 2, plot_y - 0.18 * inch, f"Y{yr}")

    # Plot the line + fill
    if max_debt > 0:
        # Filled area underneath
        path = canvas.beginPath()
        path.moveTo(plot_x, plot_y)
        for i, debt in enumerate(debts):
            px = plot_x + plot_w * (i / max(1, n - 1))
            py = plot_y + plot_h * (debt / max_debt)
            path.lineTo(px, py)
        path.lineTo(plot_x + plot_w, plot_y)
        path.close()
        canvas.setFillColor(colors.HexColor("#FBE9E2"))
        canvas.setStrokeColor(colors.transparent)
        canvas.drawPath(path, fill=1, stroke=0)

        # Line on top
        canvas.setStrokeColor(RED)
        canvas.setLineWidth(2.0)
        for i in range(len(debts) - 1):
            px1 = plot_x + plot_w * (i / max(1, n - 1))
            py1 = plot_y + plot_h * (debts[i] / max_debt)
            px2 = plot_x + plot_w * ((i + 1) / max(1, n - 1))
            py2 = plot_y + plot_h * (debts[i + 1] / max_debt)
            canvas.line(px1, py1, px2, py2)

        # Markers
        for i, debt in enumerate(debts):
            px = plot_x + plot_w * (i / max(1, n - 1))
            py = plot_y + plot_h * (debt / max_debt)
            canvas.setFillColor(RED if debt > 0 else GREEN)
            canvas.circle(px, py, 2.5, fill=1, stroke=0)

    # Debt-free annotation
    if results.debt_free_year is not None:
        i = results.debt_free_year
        px = plot_x + plot_w * (i / max(1, n - 1))
        py = plot_y
        canvas.setStrokeColor(GREEN)
        canvas.setLineWidth(1.5)
        canvas.line(px, py, px, py + 0.30 * inch)
        canvas.setFillColor(GREEN)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.drawString(px + 0.05 * inch, py + 0.20 * inch,
                            f"DEBT-FREE Y{i}")

    canvas.restoreState()


def _draw_bucket_bars(canvas, x, y, w, h, results: ADPPResults):
    """Stacked bar chart: bucket contributions per year."""
    canvas.saveState()
    canvas.setFillColor(colors.white)
    canvas.setStrokeColor(HAIR)
    canvas.setLineWidth(0.5)
    canvas.rect(x, y, w, h, fill=1, stroke=1)

    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica-Bold", 11)
    canvas.drawString(x + 0.15 * inch, y + h - 0.30 * inch,
                        "Bucket Contributions — Per Year")

    # Sum each bucket per year
    years_list = results.years
    if not years_list:
        canvas.restoreState()
        return

    plot_x = x + 0.45 * inch
    plot_y = y + 0.50 * inch
    plot_w = w - 0.65 * inch
    plot_h = h - 1.0 * inch

    # Stacked bars
    n = len(years_list)
    bar_w = plot_w / (n + 1)
    bar_gap = bar_w * 0.15

    # Find max year contribution for scaling
    max_total = max((y.bucket_contribution.total for y in years_list),
                      default=1) or 1

    # Y-axis labels (0 at bottom, max at top)
    canvas.setFillColor(INK_LIGHT)
    canvas.setFont("Helvetica", 7.5)
    for i in range(5):
        v = max_total * (i / 4)
        py = plot_y + plot_h * (i / 4)
        label = f"${v / 1000:.0f}K"
        canvas.drawRightString(plot_x - 0.05 * inch, py - 2, label)
        canvas.setStrokeColor(colors.HexColor("#EEE8DD"))
        canvas.setLineWidth(0.3)
        canvas.line(plot_x, py, plot_x + plot_w, py)

    # Bucket colors
    BUCKET_COLORS = [
        ("practice_profits",   colors.HexColor("#1B6FAA")),  # blue
        ("re_arbitrage",       colors.HexColor("#3F8170")),  # green
        ("esop_cash",          colors.HexColor("#C8A24A")),  # gold
        ("esop_note_pi",       colors.HexColor("#E0BD5F")),  # light gold
        ("section_127",        colors.HexColor("#88A9C3")),  # pale blue
    ]

    for i, yr_result in enumerate(years_list):
        bar_x = plot_x + i * bar_w + bar_gap / 2
        bw = bar_w - bar_gap
        cum_h = 0.0
        b = yr_result.bucket_contribution
        amounts = {
            "practice_profits": b.practice_profits,
            "re_arbitrage": b.re_arbitrage,
            "esop_cash": b.esop_cash,
            "esop_note_pi": b.esop_note_pi,
            "section_127": b.section_127,
        }
        for key, color in BUCKET_COLORS:
            amt = amounts[key]
            if amt <= 0:
                continue
            seg_h = plot_h * (amt / max_total)
            canvas.setFillColor(color)
            canvas.setStrokeColor(colors.transparent)
            canvas.rect(bar_x, plot_y + cum_h, bw, seg_h, fill=1, stroke=0)
            cum_h += seg_h
        # X-axis label (every 2 years)
        if i % 2 == 0:
            canvas.setFillColor(INK_LIGHT)
            canvas.setFont("Helvetica", 7.5)
            label = f"Y{yr_result.year}"
            tw = canvas.stringWidth(label, "Helvetica", 7.5)
            canvas.drawString(bar_x + bw / 2 - tw / 2,
                                plot_y - 0.18 * inch, label)

    # Legend
    legend_y = y + 0.18 * inch
    legend_x = x + 0.15 * inch
    canvas.setFont("Helvetica", 7.5)
    legend_items = [
        ("Practice Profits", colors.HexColor("#1B6FAA")),
        ("RE Arbitrage", colors.HexColor("#3F8170")),
        ("ESOP Cash", colors.HexColor("#C8A24A")),
        ("ESOP Notes", colors.HexColor("#E0BD5F")),
        ("§127", colors.HexColor("#88A9C3")),
    ]
    cur_x = legend_x
    for label, color in legend_items:
        canvas.setFillColor(color)
        canvas.rect(cur_x, legend_y, 0.10 * inch, 0.08 * inch, fill=1,
                      stroke=0)
        canvas.setFillColor(INK)
        canvas.drawString(cur_x + 0.13 * inch, legend_y + 0.01, label)
        cur_x += canvas.stringWidth(label, "Helvetica", 7.5) + 0.30 * inch

    canvas.restoreState()


# ---------- Page builders ----------
def _page_1_overview(canvas, results: ADPPResults):
    """Page 1: Headline + KPIs + debt curve + bucket bars."""
    inputs = results.inputs
    a = inputs.associate
    p = inputs.practice

    _draw_chrome(canvas, page_label="OVERVIEW")

    # Title
    canvas.setFillColor(NAVY)
    canvas.setFont("Times-Bold", 30)
    canvas.drawString(MARGIN_X, PAGE_H - 1.30 * inch,
                        f"{a.name}'s Path to Debt-Free")
    # Subtitle
    canvas.setFillColor(INK_LIGHT)
    canvas.setFont("Helvetica-Oblique", 13)
    canvas.drawString(MARGIN_X, PAGE_H - 1.55 * inch,
                        f"At {p.name}  •  {p.address}")

    # KPI tiles row
    tile_y = PAGE_H - 3.10 * inch
    tile_h = 1.30 * inch
    tile_w = (PAGE_W - 2 * MARGIN_X - 0.45 * inch) / 4

    # Tile 1: debt-free year
    if results.debt_free_year is not None:
        df_str = f"Year {results.debt_free_year}"
        df_caption = "Debt-free milestone"
    else:
        df_str = "—"
        df_caption = "Not retired in horizon"
    _kpi_tile(canvas, MARGIN_X, tile_y, tile_w, tile_h,
                "DEBT-FREE", df_str, df_caption)

    # Tile 2: total to debt
    _kpi_tile(canvas, MARGIN_X + (tile_w + 0.15 * inch),
                tile_y, tile_w, tile_h,
                "PAID TOWARD DEBT",
                _money(results.total_to_debt / 1000) + "K",
                "Principal + interest")

    # Tile 3: surplus to associate (cash)
    surplus_total = (results.total_surplus_to_associate
                      + results.total_warrants_after_tax)
    _kpi_tile(canvas, MARGIN_X + 2 * (tile_w + 0.15 * inch),
                tile_y, tile_w, tile_h,
                "POST-DEBT WEALTH",
                _money(surplus_total / 1000) + "K",
                "After-tax cash + warrants")

    # Tile 4: program value full
    full_val = results.total_program_value_full
    _kpi_tile(canvas, MARGIN_X + 3 * (tile_w + 0.15 * inch),
                tile_y, tile_w, tile_h,
                "TOTAL PROGRAM VALUE",
                _money(full_val / 1000) + "K",
                "Debt retired + wealth")

    # Charts row
    chart_y = MARGIN_X + 0.10 * inch
    chart_h = 3.40 * inch
    chart_w = (PAGE_W - 2 * MARGIN_X - 0.30 * inch) / 2
    _draw_debt_curve(canvas, MARGIN_X, chart_y, chart_w, chart_h, results)
    _draw_bucket_bars(canvas,
                        MARGIN_X + chart_w + 0.30 * inch,
                        chart_y, chart_w, chart_h, results)


def _page_2_year_table(canvas, results: ADPPResults):
    """Page 2: Year-by-year breakdown table."""
    _draw_chrome(canvas, page_label="YEAR-BY-YEAR DETAIL")

    canvas.setFillColor(NAVY)
    canvas.setFont("Times-Bold", 22)
    canvas.drawString(MARGIN_X, PAGE_H - 1.30 * inch,
                        "Year-by-Year Debt Paydown Trajectory")
    canvas.setFillColor(INK_LIGHT)
    canvas.setFont("Helvetica-Oblique", 10)
    canvas.drawString(MARGIN_X, PAGE_H - 1.55 * inch,
                        "Each year's contributions across all four ADPP buckets, "
                        "applied to associate's student debt balance.")

    # Build table data
    headers = ["Year", "Event", "Vested",
                "Practice Profits", "RE Arbitrage",
                "ESOP Cash", "ESOP Notes", "§127",
                "Applied to Debt", "Surplus to Assoc.", "Debt EOY"]
    rows = [
        [Paragraph(h, STY["td_th"] if i < 2 or i == 2 else STY["td_th_r"])
         for i, h in enumerate(headers)]
    ]
    for y in results.years:
        b = y.bucket_contribution
        debt_color = STY["td_green_bg"] if y.debt_at_year_end == 0 else STY["td_right"]
        rows.append([
            Paragraph(f"Y{y.year}", STY["td"]),
            Paragraph(y.label.replace(f"Year {y.year} ", "").strip(" ()") or "—",
                       STY["td"]),
            Paragraph(_pct(y.associate_vested_pct, 1), STY["td_right"]),
            Paragraph(_money(b.practice_profits), STY["td_right"]),
            Paragraph(_money(b.re_arbitrage), STY["td_right"]),
            Paragraph(_money(b.esop_cash), STY["td_right"]),
            Paragraph(_money(b.esop_note_pi), STY["td_right"]),
            Paragraph(_money(b.section_127), STY["td_right"]),
            Paragraph(_money(y.applied_to_debt), STY["td_right_bold"]),
            Paragraph(_money(y.surplus_to_associate), STY["td_right"]),
            Paragraph(_money(y.debt_at_year_end), debt_color),
        ])

    col_widths = [
        0.45 * inch, 1.35 * inch, 0.55 * inch,   # Year, Event, Vested
        0.95 * inch, 0.85 * inch,                 # Practice, RE
        0.85 * inch, 0.85 * inch, 0.55 * inch,   # ESOP cash, notes, 127
        1.05 * inch, 1.05 * inch, 1.05 * inch,   # Applied, Surplus, Debt EOY
    ]
    t = Table(rows, colWidths=col_widths)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -2), 0.3, HAIR),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.5, HAIR),
    ]
    # Highlight Bite 1 / Bite 2 / institutional sale rows
    for i, y in enumerate(results.years, start=1):
        if y.year in (results.inputs.platform.esop_bite_1_year,
                      results.inputs.platform.esop_bite_2_year,
                      results.inputs.building.institutional_sale_year,
                      results.inputs.platform.warrants_year):
            style.append(("BACKGROUND", (0, i), (-1, i),
                            colors.HexColor("#F4F0E2")))
        elif i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), ROW_ALT))
    # Highlight debt-free row
    if results.debt_free_year is not None:
        style.append(("BACKGROUND",
                        (0, results.debt_free_year + 1),
                        (-1, results.debt_free_year + 1),
                        GREEN_BG))
    t.setStyle(TableStyle(style))

    f = Frame(MARGIN_X, MARGIN_X, PAGE_W - 2 * MARGIN_X,
                 PAGE_H - 2.4 * inch,
                 showBoundary=0, leftPadding=0, rightPadding=0,
                 topPadding=0, bottomPadding=0)
    f.addFromList([t], canvas)


def _page_3_dso_comparison(canvas, results: ADPPResults):
    """Page 3: DDSO ADPP vs corporate DSO baseline."""
    _draw_chrome(canvas, page_label="VS. CORPORATE DSO")

    canvas.setFillColor(NAVY)
    canvas.setFont("Times-Bold", 22)
    canvas.drawString(MARGIN_X, PAGE_H - 1.30 * inch,
                        "DDSO Alliance vs. Corporate DSO")
    canvas.setFillColor(INK_LIGHT)
    canvas.setFont("Helvetica-Oblique", 10)
    canvas.drawString(MARGIN_X, PAGE_H - 1.55 * inch,
                        "Same associate, same debt, two paths.")

    a = results.inputs.associate
    dso = results.dso_comparison
    df_year = results.debt_free_year if results.debt_free_year else "n/a"

    # Comparison table
    rows = [
        [Paragraph("Outcome", STY["td_th"]),
         Paragraph("Corporate DSO Path", STY["td_th_r"]),
         Paragraph("DDSO Alliance ADPP", STY["td_th_r"])],
        [Paragraph("<b>Years to debt-free</b>", STY["td"]),
         Paragraph(f"{a.original_amort_years}", STY["td_right"]),
         Paragraph(f"<b>{df_year}</b>", STY["td_green_bg"])],
        [Paragraph("Total student-loan payments", STY["td"]),
         Paragraph(_money(a.student_debt + dso.dso_total_interest_paid_over_25y),
                   STY["td_right"]),
         Paragraph(_money(results.total_to_debt), STY["td_right_bold"])],
        [Paragraph("Interest paid over loan life", STY["td"]),
         Paragraph(_money(dso.dso_total_interest_paid_over_25y), STY["td_right"]),
         Paragraph(_money(results.total_to_debt - a.student_debt
                           if results.debt_free_year else 0),
                   STY["td_right_bold"])],
        [Paragraph("<b>Equity ownership in practice</b>", STY["td"]),
         Paragraph("None", STY["td_right"]),
         Paragraph(
             f"<b>{_pct(a.equity_pct)}</b> "
             + ("(fully vested at close)"
                if a.is_fully_vested_at_close
                else f"(vested by Y{a.vesting_years})"),
             STY["td_green_bg"])],
        [Paragraph("ESOP Bite 1 proceeds (deferred)", STY["td"]),
         Paragraph("$0", STY["td_right"]),
         Paragraph(_money(results.esop_total_proceeds["bite_1_gross"]),
                   STY["td_right_bold"])],
        [Paragraph("ESOP Bite 2 proceeds (deferred)", STY["td"]),
         Paragraph("$0", STY["td_right"]),
         Paragraph(_money(results.esop_total_proceeds["bite_2_gross"]),
                   STY["td_right_bold"])],
        [Paragraph("ESOP Warrants (after-tax, Y14)", STY["td"]),
         Paragraph("$0", STY["td_right"]),
         Paragraph(_money(results.esop_total_proceeds["warrants_after_tax"]),
                   STY["td_right_bold"])],
        [Paragraph("RE arbitrage allocation", STY["td"]),
         Paragraph("$0", STY["td_right"]),
         Paragraph(_money(results.re_arbitrage_breakdown["associate_share"]),
                   STY["td_right_bold"])],
        [Paragraph("§127 tax-free debt assistance", STY["td"]),
         Paragraph("$0 (no DSO offers this)", STY["td_right"]),
         Paragraph(f"$5,250/yr × ~{a.vesting_years + 2} yrs",
                   STY["td_right_bold"])],
        [Paragraph("<b>Liquid wealth at end of program</b>", STY["td_right_bold"]),
         Paragraph(_money(0), STY["td_right"]),
         Paragraph(_money(results.total_surplus_to_associate
                           + results.total_warrants_after_tax),
                   STY["td_green_bg"])],
        [Paragraph("<b>Clinical autonomy preserved</b>", STY["td_right_bold"]),
         Paragraph("Lost (corporate mandates)", STY["td_red"]),
         Paragraph("Preserved", STY["td_green_bg"])],
        [Paragraph("<b>Path to ownership</b>", STY["td_right_bold"]),
         Paragraph("None", STY["td_red"]),
         Paragraph("Embedded — partner from Day 1", STY["td_green_bg"])],
    ]

    col_widths = [3.3 * inch, 3.5 * inch, 3.5 * inch]
    t = Table(rows, colWidths=col_widths)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LINEBELOW", (0, 0), (-1, -2), 0.3, HAIR),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.5, HAIR),
    ]
    for i in range(1, len(rows)):
        if i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), ROW_ALT))
    t.setStyle(TableStyle(style))

    f = Frame(MARGIN_X, MARGIN_X + 0.5 * inch,
                 PAGE_W - 2 * MARGIN_X, PAGE_H - 2.9 * inch,
                 showBoundary=0, leftPadding=0, rightPadding=0,
                 topPadding=0, bottomPadding=0)
    f.addFromList([t], canvas)

    # Footer line
    canvas.setFillColor(INK_LIGHT)
    canvas.setFont("Helvetica-Oblique", 9)
    msg = ("All ADPP figures derived from the practice's specific deal economics. "
           "ESOP proceeds are §1042-deferrable; warrant value reflects projected "
           "Master DDS One platform performance per CSG Partners feasibility analysis.")
    canvas.drawCentredString(PAGE_W / 2, MARGIN_X + 0.20 * inch, msg)


# ---------- Main entry ----------
def render_recruiting_pdf(results: ADPPResults,
                            output_path: str) -> str:
    out_path = pathlib.Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    c = canvas_mod.Canvas(str(out_path), pagesize=(PAGE_W, PAGE_H))
    c.setTitle(f"ADPP — {results.inputs.associate.name}")
    c.setAuthor("DDSO Alliance")
    c.setSubject("Associate Debt Payment Program — Recruiting Brief")

    _page_1_overview(c, results)
    c.showPage()
    _page_2_year_table(c, results)
    c.showPage()
    _page_3_dso_comparison(c, results)
    c.showPage()

    c.save()
    return str(out_path)
