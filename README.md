# Dental Debt Calculator — DDSO Alliance

Web-based calculator for the **Associate Debt Payment Program (ADPP)** —
a recruiting tool that shows how the program retires an associate
doctor's student debt using four funding buckets:

1. **Practice Profits** — vested equity × distributable cash
2. **RE Arbitrage** — 10% of building arbitrage at institutional sale
3. **ESOP Proceeds** — Bite 1 + Bite 2 cash & note payments + warrants
4. **IRC §127** — $5,250/year tax-free debt assistance

## Live URL

`https://dental-debt-calculator.streamlit.app/`

## What it does

- Plug in deal-specific numbers (practice EBITDA, building specs,
  associate's debt, ESOP timing)
- See a year-by-year debt-paydown trajectory across all four buckets
- Compare DDSO Alliance vs. corporate DSO outcome side-by-side
- Download a polished 3-page recruiting PDF

## Local development

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Methodology

Built on the DDSO Alliance ESOP Reference (CSG Partners feasibility) and
the Associate Debt Payment Program Framework. All math is documented in
the calculator source.

## Project structure

```
.
├── app.py                  # Streamlit web app entry point
├── adpp/
│   ├── __init__.py
│   ├── inputs.py           # All input dataclasses + tier defaults
│   ├── calculator.py       # Year-by-year simulation engine
│   └── render.py           # Recruiting PDF generation
├── requirements.txt
└── README.md
```

## License

Internal use — DDSO Alliance.
