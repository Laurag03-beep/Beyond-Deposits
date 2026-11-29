"""Beyond Deposits: volatility-targeting portfolio for Portuguese savers.

Shared by the Colab notebook and the Streamlit app, so both produce identical results.
"""
import numpy as np
import pandas as pd
import yfinance as yf

# =============================================================================
# PARAMETERS
# =============================================================================

# Assets: two UCITS ETFs in euros that a Portuguese retail investor can buy.
EQUITY = "IWDA.AS"   # iShares Core MSCI World UCITS ETF (Acc), Euronext Amsterdam: ~1,300 large companies in 23 developed countries
CASH = "XEON.DE"     # Xtrackers II EUR Overnight Rate Swap UCITS ETF (Acc), Xetra: earns the ECB overnight rate (€STR) + 8.5 bp
NAMES = {EQUITY: "Global equities (MSCI World ETF)", CASH: "Euro cash (€STR ETF)"}

# Portuguese benchmarks from the ECB Data Portal (SDMX REST API, no key required).
ECB_API = "https://data-api.ecb.europa.eu/service/data"
DEPOSIT_SERIES = ("MIR", "M.PT.B.L22.F.R.A.2250.EUR.N")  # rate on new household term deposits up to 1 year in Portugal, % per year
HICP_SERIES = ("ICP", "M.PT.N.000000.4.INX")             # Portuguese harmonised consumer price index (inflation)

# Sample period.
DATA_START = "2009-10-01"      # first price date downloaded (IWDA started trading in September 2009)
BACKTEST_START = "2011-01-01"  # first month of reported returns; the earlier data feeds the volatility estimate
BACKTEST_END = "2025-12-31"    # last month of reported returns

# Allocation rule: equity weight = min(TARGET_VOL / estimated equity volatility, MAX_EQUITY).
TARGET_VOL = 0.05     # risk level promised to the client: about ±5% portfolio movement in a typical year
LOOKBACK_DAYS = 63    # daily returns used to estimate current equity volatility (about 3 months)
MAX_EQUITY = 1.00     # maximum equity weight; 1.00 means the portfolio never borrows (no leverage)
REBALANCE = "M"       # how often weights are reset: "M" monthly or "Q" quarterly
COST_BPS = 10         # transaction cost per trade, in basis points of the amount traded


# =============================================================================
# DATA
# =============================================================================

def download_prices(start=DATA_START, end=BACKTEST_END):
    """Daily ETF closing prices from Yahoo Finance, adjusted for splits and distributions."""
    end = (pd.Timestamp(end) + pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    px = yf.download([EQUITY, CASH], start=start, end=end, auto_adjust=True, progress=False)["Close"]
    return px[[EQUITY, CASH]].sort_index().ffill(limit=5)  # fill single exchange holidays only


def ecb_series(flow, key, start="2005-01"):
    """Monthly series from the ECB Data Portal API, indexed by month-end."""
    url = f"{ECB_API}/{flow}/{key}?format=csvdata&startPeriod={start}"
    df = pd.read_csv(url, usecols=["TIME_PERIOD", "OBS_VALUE"])
    idx = pd.to_datetime(df["TIME_PERIOD"]) + pd.offsets.MonthEnd(0)
    return pd.Series(df["OBS_VALUE"].astype(float).values, index=idx).sort_index()


def load_data(start=DATA_START, end=BACKTEST_END):
    """All inputs: daily ETF prices, Portuguese deposit rate (% p.a.) and HICP index."""
    return {"prices": download_prices(start, end),
            "deposit_rate": ecb_series(*DEPOSIT_SERIES).rename("deposit_rate"),
            "hicp": ecb_series(*HICP_SERIES).rename("hicp")}


# =============================================================================
# STRATEGY AND BACKTEST
# =============================================================================

def vol_target_weights(eq_px, target_vol=TARGET_VOL, lookback_days=LOOKBACK_DAYS,
                       max_equity=MAX_EQUITY, rebalance=REBALANCE):
    """Target weights on each rebalancing date, using only prices up to that date.

    sigma = annualised standard deviation of the last `lookback_days` daily equity returns
    w_equity = min(target_vol / sigma, max_equity), w_cash = 1 - w_equity
    """
    sigma = eq_px.pct_change().rolling(lookback_days, min_periods=lookback_days).std() * np.sqrt(252)
    freq = "ME" if rebalance == "M" else "QE"
    sigma = sigma.resample(freq).last().dropna()
    w_eq = (target_vol / sigma).clip(upper=max_equity)
    return pd.DataFrame({EQUITY: w_eq, CASH: 1 - w_eq}), sigma


def fixed_weights(dates, w_equity, rebalance=REBALANCE):
    """Constant target weights on every rebalancing date (the fixed-mix benchmark)."""
    freq = "ME" if rebalance == "M" else "QE"
    reb_dates = pd.Series(1, index=dates).resample(freq).last().index
    return pd.DataFrame({EQUITY: w_equity, CASH: 1 - w_equity}, index=reb_dates)


def backtest(asset_rets_m, target_w, cost_bps=COST_BPS, start=BACKTEST_START, end=BACKTEST_END):
    """Monthly backtest without look-ahead.

    Weights set at the end of month t-1 earn the returns of month t. Between rebalancing dates the
    weights drift with prices. Cost = turnover x cost_bps, where turnover = sum |w_target - w_drifted|;
    the first month buys the portfolio from cash (turnover = 1).
    """
    r = asset_rets_m.loc[start:end, target_w.columns]
    c = cost_bps / 1e4
    w_drift = pd.Series(0.0, index=target_w.columns)
    rows, held = [], []
    for t in r.index:
        prev_end = t - pd.offsets.MonthEnd(1)
        if prev_end in target_w.index:
            w = target_w.loc[prev_end]
            turnover = (w - w_drift).abs().sum()
        else:
            if w_drift.sum() == 0:
                raise ValueError(f"No target weights before {t.date()}: start later or use a shorter look-back.")
            w, turnover = w_drift, 0.0
        cost = turnover * c
        r_gross = float((w * r.loc[t]).sum())
        rows.append((t, r_gross, (1 - cost) * (1 + r_gross) - 1, turnover))
        held.append(w.rename(t))
        w_drift = w * (1 + r.loc[t]) / (1 + r_gross)
    out = pd.DataFrame(rows, columns=["date", "gross", "net", "turnover"]).set_index("date")
    return out, pd.DataFrame(held)


def run_all(data, target_vol=TARGET_VOL, lookback_days=LOOKBACK_DAYS, max_equity=MAX_EQUITY,
            cost_bps=COST_BPS, rebalance=REBALANCE, start=BACKTEST_START, end=BACKTEST_END,
            fixed_equity=None):
    """Run the strategy and build all benchmarks.

    Returns a dict whose key `R` is the table of monthly returns:
      Strategy          volatility-targeting portfolio, net of costs
      Fixed mix         constant equity share, rebalanced on the same dates and with the same costs;
                        by default equal to the strategy's average equity weight (same average risk)
      MSCI World        equity ETF alone (buy and hold)
      PT deposits       deposit rate published for month t-1, divided by 12 (known in advance)
      Inflation         monthly change in the Portuguese HICP
      Cash (risk-free)  €STR ETF, used as the risk-free rate
    """
    px = data["prices"]
    rets_m = px.resample("ME").last().pct_change()
    w_target, sigma = vol_target_weights(px[EQUITY], target_vol, lookback_days, max_equity, rebalance)
    strat, w_held = backtest(rets_m, w_target, cost_bps, start, end)
    if fixed_equity is None:
        fixed_equity = float(w_held[EQUITY].mean())
    fixed, _ = backtest(rets_m, fixed_weights(px.index, fixed_equity, rebalance), cost_bps, start, end)
    idx = strat.index
    months = pd.date_range(data["deposit_rate"].index[0], idx[-1], freq="ME")
    dep = (data["deposit_rate"].reindex(months).ffill().shift(1) / 100 / 12).reindex(idx)
    R = pd.DataFrame({"Strategy": strat["net"], "Fixed mix": fixed["net"],
                      "MSCI World": rets_m[EQUITY].reindex(idx), "PT deposits": dep,
                      "Inflation": data["hicp"].pct_change().reindex(idx),
                      "Cash (risk-free)": rets_m[CASH].reindex(idx)})
    return dict(R=R, strat=strat, w_held=w_held, w_target=w_target, sigma=sigma,
                fixed_equity=fixed_equity, rets_m=rets_m)


# =============================================================================
# PERFORMANCE MEASURES
# =============================================================================

def max_drawdown(r):
    """Largest fall from a previous peak of the cumulative value."""
    wealth = (1 + r.dropna()).cumprod()
    wealth = pd.concat([pd.Series([1.0]), wealth.reset_index(drop=True)])
    return float((wealth / wealth.cummax() - 1).min())


def stats(r, rf, infl):
    """Stand-alone measures from monthly returns: mean x 12, volatility x sqrt(12),
    Sharpe ratio = annualised mean excess return over euro cash / annualised std of excess returns."""
    df = pd.concat([r.rename("p"), rf.rename("rf"), infl.rename("pi")], axis=1).dropna()
    ex = df.p - df.rf
    yrs = len(df) / 12
    real = (1 + df.p) / (1 + df.pi) - 1
    return {
        "Annualised average return": df.p.mean() * 12,
        "Annualised geometric return (CAGR)": (1 + df.p).prod() ** (1 / yrs) - 1,
        "Real CAGR (after PT inflation)": (1 + real).prod() ** (1 / yrs) - 1,
        "Annualised volatility": df.p.std() * np.sqrt(12),
        "Sharpe ratio": ex.mean() / ex.std() * np.sqrt(12) if ex.std() > 1e-12 else np.nan,
        "Maximum drawdown": max_drawdown(df.p),
        "Share of negative months": (df.p < 0).mean(),
        "Worst 12-month return": ((1 + df.p).rolling(12).apply(np.prod, raw=True) - 1).min(),
    }


def relative(rp, rb, rf):
    """Measures relative to a benchmark. Alpha and beta from the OLS regression
    (rp - rf) = alpha + beta (rb - rf) + e on monthly data; alpha x 12, beta not annualised.
    Information ratio = annualised mean active return (rp - rb) / annualised tracking error."""
    df = pd.concat([rp.rename("p"), rb.rename("b"), rf.rename("rf")], axis=1).dropna()
    y, x = df.p - df.rf, df.b - df.rf
    X = np.column_stack([np.ones(len(df)), x.values])
    coef, *_ = np.linalg.lstsq(X, y.values, rcond=None)
    e = y.values - X @ coef
    se = np.sqrt(np.diag(e @ e / (len(df) - 2) * np.linalg.inv(X.T @ X)))
    act = df.p - df.b
    return {"Alpha (annualised)": coef[0] * 12, "Alpha t-stat": coef[0] / se[0], "Beta": coef[1],
            "Tracking error (annualised)": act.std() * np.sqrt(12),
            "Information ratio": act.mean() / act.std() * np.sqrt(12)}


def horizon_table(R, horizons=(1, 3, 5, 10), col="Strategy"):
    """For every holding period of h years (one per start month): how often `col` beat
    PT deposits and inflation, how often it lost money, and the worst and median outcomes."""
    rows = {}
    g = np.log1p(R)
    for h in horizons:
        n = 12 * h
        if len(R) < n:
            continue
        cum = np.expm1(g.rolling(n).sum()).dropna()
        rows[f"{h} year{'s' if h > 1 else ''}"] = {
            "Holding periods": len(cum),
            "Beat PT deposits": (cum[col] > cum["PT deposits"]).mean(),
            "Beat inflation": (cum[col] > cum["Inflation"]).mean(),
            "Lost money (nominal)": (cum[col] < 0).mean(),
            "Worst cumulative return": cum[col].min(),
            "Median cumulative return": cum[col].median(),
            "Median cumulative, deposits": cum["PT deposits"].median(),
        }
    return pd.DataFrame(rows).T


def savings_path(r, initial=10_000.0, monthly=0.0):
    """Value of savings with an initial amount and a contribution at the start of each month."""
    v, out = initial, []
    for x in r:
        v = (v + monthly) * (1 + x)
        out.append(v)
    return pd.Series(out, index=r.index)
