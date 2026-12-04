# Beyond Deposits: savings simulator

**2270 Financial Modeling – Group Assignment · Group AI**

**Live app:** https://beyond-deposits.streamlit.app

Interactive app to showcase our findings: A Portuguese household enters an initial amount, an optional monthly contribution, a start year, a horizon and a risk level. The app shows how those savings would have evolved in our volatility-targeting portfolio, compared with Portuguese term deposits, global equities and inflation.

## Strategy

- Two euro UCITS ETFs: iShares Core MSCI World (`IWDA.AS`) and Xtrackers EUR Overnight Rate Swap (`XEON.DE`, €STR).
- At each month-end, equity weight = min(target volatility / volatility of the last 63 daily equity returns, 100%); the rest is held in euro cash for the following month.
- Transaction costs of 10 bp on traded value; weights drift between rebalancing dates.

## Data

- **Yahoo Finance:** daily ETF prices.
- **ECB Data Portal:** Portuguese household term-deposit rate up to 1 year (`MIR.M.PT.B.L22.F.R.A.2250.EUR.N`) and Portuguese HICP (`ICP.M.PT.N.000000.4.INX`).

All data is downloaded when the code runs, so no data files or API keys are needed, but an internet connection is.

## Files

| File | Content |
|---|---|
| `app.py` | Streamlit interface |
| `strategy.py` | Data, strategy, backtest and performance measures (same calculations as the notebook) |
| `beyond_deposits_backtest.ipynb` | Full backtest: all tables and figures in the prospectus |
| `requirements.txt` | Python packages for the app |

## Setup

**Requirements:** Python 3.10 or later and an internet connection.

```bash
git clone https://github.com/Laurag03-beep/Beyond-Deposits.git
cd Beyond-Deposits
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Run the app

```bash
streamlit run app.py
```

The app opens in your browser at http://localhost:8501. You can also use the live version linked above without installing anything.

### Run the notebook

**Option A – Google Colab (recommended).** Open `beyond_deposits_backtest.ipynb` in [Google Colab](https://colab.research.google.com) (*File → Upload notebook*) and choose *Runtime → Run all*. Colab already has every package the notebook needs.

**Option B – locally.** In the environment set up above:

```bash
pip install matplotlib openpyxl jupyter
jupyter notebook beyond_deposits_backtest.ipynb
```

Then choose *Run → Run All Cells*.

A full run takes a few minutes. Every table (CSV, HTML and one Excel workbook), figure (PNG) and the downloaded data are saved to `outputs/` and zipped as `beyond_deposits_outputs.zip`. The parameters (target volatility, look-back, rebalancing frequency, costs, sample dates) are in the notebook's parameters cell.

*Note:* Yahoo Finance occasionally revises historical prices, so a later run can differ slightly from the figures in the prospectus.

With default settings, the app reproduces the results in the prospectus and the notebook.

---

Educational project, not investment advice. Returns are before taxes; capital is not guaranteed.
