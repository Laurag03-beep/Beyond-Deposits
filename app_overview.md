# Beyond Deposits: savings simulator

**2270 Financial Modeling – Group Assignment** · Group AI

**Live app:** https://beyond-deposits.streamlit.app

Interactive app to showcase our findings: A Portuguese household enters an initial amount, an optional monthly contribution, a start year, a horizon and a risk level. The app shows how those savings would have evolved in our volatility-targeting portfolio, compared with Portuguese term deposits, global equities and inflation.

## Strategy
- Two euro UCITS ETFs: iShares Core MSCI World (`IWDA.AS`) and Xtrackers EUR Overnight Rate Swap (`XEON.DE`, €STR).
- At each month-end, equity weight = min(target volatility / volatility of the last 63 daily equity returns, 100%); the rest is held in euro cash for the following month.
- Transaction costs of 10 bp on traded value; weights drift between rebalancing dates.

## Data
- Yahoo Finance: daily ETF prices.
- ECB Data Portal: Portuguese household term-deposit rate up to 1 year (`MIR.M.PT.B.L22.F.R.A.2250.EUR.N`) and Portuguese HICP (`ICP.M.PT.N.000000.4.INX`).

## Files
| File | Content |
|---|---|
| `app.py` | Streamlit interface |
| `strategy.py` | Data, strategy, backtest and performance measures (same calculations as the notebook) |
| `requirements.txt` | Python packages |

With default settings, the app reproduces the results in the prospectus and the notebook.

*Educational project, not investment advice. Returns are before taxes; capital is not guaranteed.*
