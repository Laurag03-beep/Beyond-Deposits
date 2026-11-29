"""Beyond Deposits: savings simulator for Portuguese savers (Streamlit).

Same calculations as the Colab notebook (strategy.py). Run locally:  streamlit run app.py
"""
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import strategy as s

st.set_page_config(page_title="Beyond Deposits: savings simulator", layout="wide")
st.title("Beyond Deposits: what if your savings had not stayed in a term deposit?")
st.caption("Historical simulation of a volatility-targeting mix of a global equity ETF (MSCI World) and a euro cash "
           "ETF (€STR), compared with Portuguese term deposits and inflation. Returns in EUR, before taxes and "
           "broker fees. Past performance does not guarantee future results, and unlike deposits, capital is not guaranteed.")


@st.cache_data(ttl=24 * 3600, show_spinner="Downloading data (Yahoo Finance and ECB)...")
def get_data():
    return s.load_data()


@st.cache_data(show_spinner=False)
def get_results(target_vol, lookback, max_eq, cost, rebal):
    return s.run_all(get_data(), target_vol=target_vol, lookback_days=lookback, max_equity=max_eq,
                     cost_bps=cost, rebalance=rebal)


# ----------------------------------------------------------------------------- inputs
with st.sidebar:
    st.header("Your savings")
    initial = st.number_input("Initial savings (€)", 0, 10_000_000, 10_000, step=1_000)
    monthly = st.number_input("Monthly contribution (€)", 0, 100_000, 0, step=50)
    risk = st.select_slider("Risk level (target annual volatility)",
                            options=[0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08, 0.10, 0.12, 0.15],
                            value=s.TARGET_VOL, format_func=lambda v: f"{v:.0%}",
                            help="5% means the portfolio aims to move about ±5% in a typical year. "
                                 "Global equities alone move about ±15%.")
    first_year, last_year = 2011, 2025
    start_year = st.slider("Start investing in January of", first_year, last_year, first_year)
    horizon = st.slider("Investment horizon (years)", 1, last_year - first_year + 1,
                        min(10, last_year - start_year + 1))
    with st.expander("Advanced assumptions"):
        lookback = st.slider("Volatility look-back (trading days)", 21, 252, s.LOOKBACK_DAYS, step=21)
        max_eq = st.slider("Maximum equity weight (%)", 20, 100, int(s.MAX_EQUITY * 100), step=10) / 100
        cost = st.slider("Transaction cost (bp of traded value)", 0, 50, s.COST_BPS)
        rebal = st.radio("Rebalancing", ["Monthly", "Quarterly"], horizontal=True)[0]
    st.markdown("**Defaults reproduce the prospectus:** 5% target, 63 days, cap 100%, 10 bp, monthly, 2011–2025.")

res = get_results(risk, lookback, max_eq, cost, rebal)
R = res["R"]
end_year = min(start_year + horizon - 1, last_year)
if end_year < start_year + horizon - 1:
    st.info(f"Data ends in {last_year}: horizon shortened to {end_year - start_year + 1} years.")
W = R.loc[f"{start_year}-01":f"{end_year}-12"]

# ----------------------------------------------------------------------------- your outcome
paths = pd.DataFrame({
    "Volatility-targeting portfolio": s.savings_path(W["Strategy"], initial, monthly),
    "Portuguese term deposits": s.savings_path(W["PT deposits"], initial, monthly),
    "Global equities only (MSCI World)": s.savings_path(W["MSCI World"], initial, monthly),
    "Keep up with inflation": s.savings_path(W["Inflation"], initial, monthly),
})
invested = initial + monthly * len(W)
price_level = (1 + W["Inflation"]).prod()
fin = paths.iloc[-1]

st.subheader(f"Your result: {start_year}–{end_year}, €{invested:,.0f} invested in total")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Volatility-targeting portfolio", f"€{fin.iloc[0]:,.0f}",
          f"€{fin.iloc[0] - fin.iloc[1]:+,.0f} vs deposits")
c2.metric("Term deposits", f"€{fin.iloc[1]:,.0f}")
c3.metric("Equities only", f"€{fin.iloc[2]:,.0f}")
c4.metric("Needed to keep purchasing power", f"€{fin.iloc[3]:,.0f}",
          f"prices rose {price_level - 1:.0%}", delta_color="off")

first = pd.DataFrame({c: [initial] for c in paths.columns}, index=[W.index[0] - pd.offsets.MonthEnd(1)])
COLORS = ["#1f4e79", "#2e8b57", "#9a9a9a", "#a50021"]
long = pd.concat([first, paths]).rename_axis("Date").reset_index().melt("Date", var_name="Series", value_name="Value (€)")
chart = (alt.Chart(long).mark_line().encode(
    x="Date:T", y=alt.Y("Value (€):Q", scale=alt.Scale(zero=False)),
    color=alt.Color("Series:N", scale=alt.Scale(domain=list(paths.columns), range=COLORS), legend=alt.Legend(orient="bottom", labelLimit=300)),
    strokeDash=alt.condition(alt.datum.Series == "Keep up with inflation", alt.value([5, 4]), alt.value([1, 0])),
    size=alt.condition(alt.datum.Series == paths.columns[0], alt.value(3), alt.value(1.6)),
    tooltip=["Date:T", "Series:N", alt.Tooltip("Value (€):Q", format=",.0f")]).properties(height=380))
st.altair_chart(chart, width="stretch")

dd = paths.iloc[:, 0] / paths.iloc[:, 0].cummax() - 1
dd_eq = paths.iloc[:, 2] / paths.iloc[:, 2].cummax() - 1
st.markdown(f"**Along the way:** the worst temporary fall of your portfolio was **{dd.min():.1%}** "
            f"(equities only: {dd_eq.min():.1%}), and it lost value in **{(W['Strategy'] < 0).mean():.0%}** of months. "
            f"On average it held **{res['w_held'][s.EQUITY].loc[W.index].mean():.0%}** in equities.")

# ----------------------------------------------------------------------------- all historical periods
st.subheader(f"Is this typical? Every {horizon}-year period since 2011")
ht = s.horizon_table(R, horizons=(horizon,), col="Strategy")
if ht.empty:
    st.write("Not enough data for this horizon.")
else:
    h = ht.iloc[0]
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Periods that beat term deposits", f"{h['Beat PT deposits']:.0%}")
    d2.metric("Periods that beat inflation", f"{h['Beat inflation']:.0%}")
    d3.metric("Periods that ended with a loss", f"{h['Lost money (nominal)']:.0%}")
    d4.metric("Worst period, cumulative", f"{h['Worst cumulative return']:+.1%}")
    st.caption(f"Based on {int(h['Holding periods'])} overlapping {horizon}-year periods with monthly start dates "
               f"(lump sum, no contributions). Median outcome: {h['Median cumulative return']:+.1%} for the portfolio vs "
               f"{h['Median cumulative, deposits']:+.1%} for term deposits.")

# ----------------------------------------------------------------------------- risk ladder
st.subheader("How much risk is needed? (full sample 2011–2025)")
rows = {}
for tv in [0.02, 0.03, 0.05, 0.07, 0.10, 0.12]:
    o = get_results(tv, lookback, max_eq, cost, rebal)
    st_ = s.stats(o["R"]["Strategy"], o["R"]["Cash (risk-free)"], o["R"]["Inflation"])
    hz = s.horizon_table(o["R"], horizons=(5,), col="Strategy").iloc[0]
    rows[f"{tv:.0%}"] = {"Avg equity": o["w_held"][s.EQUITY].mean(), "Real return p.a.": st_["Real CAGR (after PT inflation)"],
                         "Max drawdown": st_["Maximum drawdown"], "Beat deposits over 5y": hz["Beat PT deposits"]}
ladder = pd.DataFrame(rows).T
ladder.index.name = "Risk level"
st.dataframe(ladder.style.format("{:.1%}"), width="stretch")

# ----------------------------------------------------------------------------- full performance table
with st.expander("Full performance statistics (as in the prospectus)"):
    rf, infl = R["Cash (risk-free)"], R["Inflation"]
    tbl = pd.DataFrame({c: s.stats(R[c], rf, infl) for c in ["Strategy", "Fixed mix", "MSCI World", "PT deposits"]})
    rel = pd.DataFrame({"vs Fixed mix": s.relative(R["Strategy"], R["Fixed mix"], rf),
                        "vs MSCI World": s.relative(R["Strategy"], R["MSCI World"], rf)})
    fmt = lambda df, pct: df.apply(lambda col: [("" if pd.isna(v) else f"{v:.2%}" if i in pct else f"{v:.2f}")
                                                for i, v in col.items()])
    st.dataframe(fmt(tbl, [i for i in tbl.index if i != "Sharpe ratio"]), width="stretch")
    st.dataframe(fmt(rel, ["Alpha (annualised)", "Tracking error (annualised)"]), width="stretch")
    st.caption(f"Fixed mix = constant {res['fixed_equity']:.0%} equities (the strategy's average). Means ×12, volatility ×√12, "
               "Sharpe vs euro cash (€STR ETF), beta not annualised.")
    wl = (res["w_held"].rename(columns=s.NAMES).rename_axis("Date").reset_index()
          .melt("Date", var_name="Asset", value_name="Weight"))
    st.altair_chart(alt.Chart(wl).mark_area().encode(
        x="Date:T", y=alt.Y("Weight:Q", stack="zero", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, 1])),
        color=alt.Color("Asset:N", scale=alt.Scale(domain=list(s.NAMES.values()), range=["#1f4e79", "#9fd3b4"]),
                        legend=alt.Legend(orient="bottom", labelLimit=300)),
        order=alt.Order("Asset:N", sort="descending")).properties(height=250, title="Weights held each month"),
        width="stretch")

st.download_button("Download monthly returns (CSV)", R.to_csv().encode(), "beyond_deposits_monthly.csv", "text/csv")
