# Beyond Deposits: savings simulator

Streamlit companion to our 2270 Financial Modeling prospectus. A Portuguese saver enters an amount, an optional monthly contribution, a start year, a horizon and a **risk level**. The app shows how the savings would have evolved in a volatility-targeting portfolio compared with Portuguese term deposits, global equities and inflation.

**Live app:** https://YOUR-APP.streamlit.app

## Strategy
- Two UCITS ETFs in EUR: iShares Core MSCI World (`IWDA.AS`) and Xtrackers EUR Overnight Rate Swap (`XEON.DE`, €STR).
- At each month-end: equity weight = min(target volatility / volatility of the last 63 daily equity returns, 100%); the rest is in cash. The weights are held for the next month, so there is no look-ahead.
- Costs: turnover × 10 bp. Weights drift between rebalances.

## Data (all via APIs, no data files)
- Yahoo Finance (`yfinance`): daily ETF prices.
- ECB Data Portal API: Portuguese new household term-deposit rate ≤1y (`MIR.M.PT.B.L22.F.R.A.2250.EUR.N`) and Portuguese HICP (`ICP.M.PT.N.000000.4.INX`).

With default settings the app reproduces the prospectus and the Colab notebook, because both use the same functions (`strategy.py`).

## Run locally
```bash
git clone https://github.com/YOUR-USER/beyond-deposits.git
cd beyond-deposits
pip install -r requirements.txt
streamlit run app.py
```

## Deploy on Streamlit Community Cloud
1. Push `app.py`, `strategy.py`, `requirements.txt` and `README.md` to a public GitHub repository.
2. Go to https://share.streamlit.io, sign in with GitHub, click **Create app**, choose the repo and set the main file to `app.py`. Click **Deploy**.

*Educational project. Not investment advice. Returns before taxes; capital is not guaranteed.*
