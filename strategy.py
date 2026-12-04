"""Beyond Deposits: volatility-targeting portfolio for Portuguese households."""
import os
import time
import urllib.error

import numpy as np
import pandas as pd
import yfinance as yf

# Assets: euro UCITS ETFs that Portuguese households can buy through a standard broker
EQUITY = "IWDA.AS"   # iShares Core MSCI World UCITS ETF (Acc)
CASH = "XEON.DE"     # Xtrackers II EUR Overnight Rate Swap UCITS ETF (Acc), tracks €STR
NAMES = {EQUITY: "Global equities (MSCI World ETF)", CASH: "Euro cash (€STR ETF)"}

# Portuguese benchmarks (ECB Data Portal)
ECB_API = "https://data-api.ecb.europa.eu/service/data"
DEPOSIT_SERIES = ("MIR", "M.PT.B.L22.F.R.A.2250.EUR.N")  # new household term deposits up to 1 year, % p.a.
HICP_SERIES = ("ICP", "M.PT.N.000000.4.INX")             # harmonised consumer price index

CACHE_DIR = "data_cache"  # last successful ECB download, used if the API is down

# Sample (data before 2011 only feeds the first volatility estimate)
DATA_START = "2009-10-01"
BACKTEST_START = "2011-01-01"
BACKTEST_END = "2025-12-31"

# Allocation rule
TARGET_VOL = 0.05     # target annual volatility
LOOKBACK_DAYS = 63    # about 3 months of daily returns
MAX_EQUITY = 1.00     # no leverage
REBALANCE = "M"       # "M" monthly or "Q" quarterly
COST_BPS = 10         # transaction cost per trade, bp of amount traded


# --- Data ---

def download_prices(start=DATA_START, end=BACKTEST_END):
    """Daily closing prices, adjusted for splits and distributions."""
    end = (pd.Timestamp(end) + pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    px = yf.download([EQUITY, CASH], start=start, end=end, auto_adjust=True, progress=False)["Close"]
    return px[[EQUITY, CASH]].sort_index().ffill(limit=5)


def ecb_series(flow, key, start="2005-01", tries=5):
    """Monthly ECB series indexed by month-end. If the ECB API is busy (e.g. HTTP 503) it retries,
    and if it stays unavailable it uses the copy saved in data_cache/ by the last successful download."""
    url = f"{ECB_API}/{flow}/{key}?format=csvdata&startPeriod={start}"
    cache = f"{CACHE_DIR}/{flow}_{key}.csv"
    for attempt in range(1, tries + 1):
        try:
            df = pd.read_csv(url, usecols=["TIME_PERIOD", "OBS_VALUE"])
            os.makedirs(CACHE_DIR, exist_ok=True)
            df.to_csv(cache, index=False)
            break
        except (urllib.error.HTTPError, urllib.error.URLError):
            if attempt < tries:
                time.sleep(5 * attempt)
    else:
        if not os.path.exists(cache):
            raise RuntimeError(f"The ECB Data Portal is temporarily unavailable ({flow}). Please reload in a few minutes.")
        df = pd.read_csv(cache)
    idx = pd.to_datetime(df["TIME_PERIOD"]) + pd.offsets.MonthEnd(0)
    return pd.Series(df["OBS_VALUE"].astype(float).values, index=idx).sort_index()


def load_data(start=DATA_START, end=BACKTEST_END):
    return {"prices": download_prices(start, end),
            "deposit_rate": ecb_series(*DEPOSIT_SERIES).rename("deposit_rate"),
            "hicp": ecb_series(*HICP_SERIES).rename("hicp")}


# --- Strategy and backtest ---

def vol_target_weights(eq_px, target_vol=TARGET_VOL, lookback_days=LOOKBACK_DAYS,
                       max_equity=MAX_EQUITY, rebalance=REBALANCE):
    """Target weights on each rebalancing date: w_equity = min(target_vol / sigma, max_equity)."""
    sigma = eq_px.pct_change().rolling(lookback_days, min_periods=lookback_days).std() * np.sqrt(252)
    freq = "ME" if rebalance == "M" else "QE"
    sigma = sigma.resample(freq).last().dropna()
    w_eq = (target_vol / sigma).clip(upper=max_equity)
    return pd.DataFrame({EQUITY: w_eq, CASH: 1 - w_eq}), sigma


def fixed_weights(dates, w_equity, rebalance=REBALANCE):
    """Constant target weights (fixed-mix benchmark)."""
    freq = "ME" if rebalance == "M" else "QE"
    reb_dates = pd.Series(1, index=dates).resample(freq).last().index
    return pd.DataFrame({EQUITY: w_equity, CASH: 1 - w_equity}, index=reb_dates)


def backtest(asset_rets_m, target_w, cost_bps=COST_BPS, start=BACKTEST_START, end=BACKTEST_END):
    """Monthly backtest. Weights set at the end of month t-1 earn the returns of month t.
    Cost = turnover x cost_bps, with turnover = sum |w_target - w_drifted|."""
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
    """Strategy and benchmarks. R holds monthly returns of: Strategy (net of costs), Fixed mix
    (strategy's average equity share, same costs), MSCI World, PT deposits (previous month's rate / 12),
    Inflation (PT HICP) and Cash (risk-free, €STR ETF)."""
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


# --- Performance measures ---

def max_drawdown(r):
    wealth = (1 + r.dropna()).cumprod()
    wealth = pd.concat([pd.Series([1.0]), wealth.reset_index(drop=True)])
    return float((wealth / wealth.cummax() - 1).min())


def stats(r, rf, infl):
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
    """OLS (rp - rf) = alpha + beta (rb - rf) + e; alpha annualised x12."""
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
    """Outcomes over every rolling holding period of h years."""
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
