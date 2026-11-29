"""Beyond Deposits: savings simulator for Portuguese households."""
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import strategy as s

st.set_page_config(page_title="Beyond Deposits: savings simulator", layout="wide")

# Colours as in the notebook figures
COL = {"Strategy": "#C0A7C9", "Fixed mix": "#A1B3C4", "MSCI World": "#E39764",
       "PT deposits": "#A8B585", "Inflation": "#9C4C4C", "Neutral": "#555555", "Cash": "#DDE3EA"}
NAME = {"Strategy": "Volatility targeting", "PT deposits": "Term deposits",
        "MSCI World": "Equities only", "Inflation": "Keep up with inflation"}
SERIES = list(NAME)
COLOR_SCALE = alt.Scale(domain=[NAME[k] for k in SERIES], range=[COL[k] for k in SERIES])


def style(chart, height=320):
    return (chart.properties(height=height)
            .configure_view(stroke=None)
            .configure_axisX(grid=False)
            .configure_axis(labelColor="#888888", titleColor="#666666", gridColor="#ececec",
                            domainColor="#c8c8c8", tickSize=0, labelFontSize=12, titleFontSize=12,
                            labelPadding=6, titlePadding=10)
            .configure_title(fontSize=15, anchor="start", color="#222222", offset=12)
            .configure_legend(orient="bottom", title=None, labelFontSize=12, labelLimit=300))


def spaced(values, min_gap):
    """Label positions at least `min_gap` apart (same order as `values`)."""
    order = np.argsort(values)
    pos = np.array(values, dtype=float)
    for a, b in zip(order[:-1], order[1:]):
        pos[b] = max(pos[b], pos[a] + min_gap)
    return pos


def html_table(df, colors=None, fmt=None, default="{:.1%}"):
    """Static table in the app style; `colors` maps column name -> colour of its header underline."""
    colors, fmt = colors or {}, fmt or {}
    th = "".join(f"<th style='border-bottom:3px solid {colors.get(c, '#c8c8c8')}'>{c}</th>" for c in df.columns)
    body = ""
    for i, row in df.iterrows():
        f = fmt.get(i, default)
        cells = "".join(f"<td>{'' if pd.isna(v) else f.format(v)}</td>" for v in row)
        body += f"<tr><th class='rh'>{i}</th>{cells}</tr>"
    return (f"<table class='bd'><thead><tr><th></th>{th}</tr></thead><tbody>{body}</tbody></table>")


st.markdown("""<style>
table.bd {border-collapse:collapse; width:100%; font-size:0.92rem; margin-bottom:1rem}
table.bd th, table.bd td {padding:0.45rem 0.8rem; text-align:right; border:none}
table.bd thead th {font-weight:600; color:#444}
table.bd th.rh {text-align:left; font-weight:400; color:#555}
table.bd tbody tr:nth-child(even) {background:#f7f5f8}
table.bd td {color:#222; font-variant-numeric:tabular-nums}
</style>""", unsafe_allow_html=True)


@st.cache_data(ttl=24 * 3600, show_spinner="Downloading data (Yahoo Finance and ECB)...")
def get_data():
    return s.load_data()


@st.cache_data(show_spinner=False)
def get_results(target_vol, lookback, max_eq, cost, rebal):
    return s.run_all(get_data(), target_vol=target_vol, lookback_days=lookback, max_equity=max_eq,
                     cost_bps=cost, rebalance=rebal)


st.title("Beyond Deposits")
st.markdown("#### What if your savings had not stayed in a term deposit?")

i1, i2, i3 = st.columns(3)
i1.markdown("**The problem**  \n"
            "Most Portuguese families keep their savings in term deposits because they feel safe. "
            "But between 2011 and 2025 deposits paid less than inflation: prices rose faster than the interest, "
            "so the same savings bought less every year.")
i2.markdown("**Our proposal**  \n"
            "A simple portfolio of two funds you can buy through any broker: one invested in large companies "
            "around the world, and one that works like a euro savings account. Every month it adjusts how much is in "
            "each, investing more when markets are calm and moving to cash when they are turbulent, so that the "
            "ups and downs stay at the level you choose.")
i3.markdown("**How to use this simulator**  \n"
            "On the left, enter how much you would have saved, when you would have started and how much risk you "
            "accept. The app shows what would have happened with real market data, compared with keeping the "
            "money in term deposits.")
st.caption("Historical simulation in EUR, before taxes and broker fees. Past performance does not guarantee future "
           "results and, unlike deposits, the capital is not guaranteed. Educational project, not investment advice.")
st.divider()

# Inputs
FIRST_YEAR, LAST_YEAR = 2011, 2025
with st.sidebar:
    st.header("Your savings")
    initial = st.number_input("Initial savings (€)", 0, 10_000_000, 10_000, step=1_000)
    monthly = st.number_input("Monthly contribution (€)", 0, 100_000, 0, step=50)
    risk = st.select_slider("Risk level (target annual volatility)",
                            options=[0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08, 0.10, 0.12, 0.15],
                            value=s.TARGET_VOL, format_func=lambda v: f"{v:.0%}",
                            help="5% means the portfolio aims to move about ±5% in a typical year. "
                                 "Global equities alone move about ±15%.")
    start_year = st.slider("Start investing in January of", FIRST_YEAR, LAST_YEAR, FIRST_YEAR)
    max_horizon = LAST_YEAR - start_year + 1
    horizon = st.slider("Investment horizon (years)", 1, max_horizon, max_horizon) if max_horizon > 1 else 1
    with st.expander("Advanced assumptions"):
        lookback = st.slider("Volatility look-back (trading days)", 21, 252, s.LOOKBACK_DAYS, step=21)
        max_eq = st.slider("Maximum equity weight (%)", 20, 100, int(s.MAX_EQUITY * 100), step=10) / 100
        cost = st.slider("Transaction cost (bp of traded value)", 0, 50, s.COST_BPS)
        rebal = st.radio("Rebalancing", ["Monthly", "Quarterly"], horizontal=True)[0]
    st.caption("Defaults reproduce the prospectus: 5% target, 63 days, cap 100%, 10 bp, monthly, 2011–2025.")

res = get_results(risk, lookback, max_eq, cost, rebal)
R = res["R"]
end_year = start_year + horizon - 1
W = R.loc[f"{start_year}-01":f"{end_year}-12"]

# Outcome for the chosen period
paths = pd.DataFrame({NAME[k]: s.savings_path(W[k], initial, monthly) for k in SERIES})
invested = initial + monthly * len(W)
price_level = (1 + W["Inflation"]).prod()
fin = paths.iloc[-1]

st.subheader(f"Your result: {start_year}–{end_year}, €{invested:,.0f} invested in total")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Volatility targeting", f"€{fin.iloc[0]:,.0f}", f"€{fin.iloc[0] - fin.iloc[1]:+,.0f} vs deposits")
c2.metric("Term deposits", f"€{fin.iloc[1]:,.0f}")
c3.metric("Equities only", f"€{fin.iloc[2]:,.0f}", f"€{fin.iloc[2] - fin.iloc[1]:+,.0f} vs deposits")
c4.metric("Needed to keep purchasing power", f"€{fin.iloc[3]:,.0f}",
          f"prices rose {price_level - 1:.0%}", delta_color="off")

first = pd.DataFrame({c: [initial] for c in paths.columns}, index=[W.index[0] - pd.offsets.MonthEnd(1)])
long = (pd.concat([first, paths]).rename_axis("Date").reset_index()
        .melt("Date", var_name="Series", value_name="Value (€)"))
span = long["Value (€)"].max() - long["Value (€)"].min()
ends = long.groupby("Series", sort=False).tail(1).copy()
ends["y"] = spaced(ends["Value (€)"].values, span * 0.06)
ends["label"] = [f"{n}  €{v:,.0f}" for n, v in zip(ends["Series"], ends["Value (€)"])]

lines = alt.Chart(long).mark_line(interpolate="monotone").encode(
    x=alt.X("Date:T", title=None),
    y=alt.Y("Value (€):Q", scale=alt.Scale(zero=False), title=None, axis=alt.Axis(format=",.0f")),
    color=alt.Color("Series:N", scale=COLOR_SCALE, legend=None),
    strokeDash=alt.condition(alt.datum.Series == NAME["Inflation"], alt.value([5, 4]), alt.value([1, 0])),
    size=alt.condition(alt.datum.Series == NAME["Strategy"], alt.value(3.5), alt.value(1.8)),
    tooltip=[alt.Tooltip("Date:T", format="%b %Y"), "Series:N", alt.Tooltip("Value (€):Q", format=",.0f")])
labels = alt.Chart(ends).mark_text(align="left", dx=8, fontWeight="bold", fontSize=12).encode(
    x="Date:T", y="y:Q", text="label:N", color=alt.Color("Series:N", scale=COLOR_SCALE, legend=None))
st.altair_chart(style((lines + labels).properties(
    title="Value of your savings (€)", padding={"right": 190})), width="stretch")

# How the portfolio behaved
dd = pd.DataFrame({k: paths[NAME[k]] / paths[NAME[k]].cummax() - 1 for k in ["Strategy", "MSCI World"]})
weights = res["w_held"][s.EQUITY].loc[W.index]
worst_12m = ((1 + W["Strategy"]).rolling(12).apply(np.prod, raw=True) - 1).min() if len(W) >= 12 else np.nan
worst_12m_txt = f" and the worst 12 months **{worst_12m:+.1%}**" if pd.notna(worst_12m) else ""
st.markdown(f"**Along the way:** unlike a deposit, the portfolio goes up and down. It lost value in about "
            f"**{(W['Strategy'] < 0).mean():.0%}** of months, which is normal for any investment that holds shares "
            f"(equities alone: {(W['MSCI World'] < 0).mean():.0%}). What matters is that the dips were small: the largest "
            f"fall from a previous high was **{dd['Strategy'].min():.1%}**{worst_12m_txt}, compared with "
            f"{dd['MSCI World'].min():.1%} for equities alone. On average it held **{weights.mean():.0%}** in equities.")

left, right = st.columns(2)
wdf = weights.rename("Equity share").rename_axis("Date").reset_index()
eq_area = alt.Chart(wdf).mark_area(interpolate="step-after", color=COL["Strategy"], opacity=0.25,
                                   line={"color": COL["Strategy"], "strokeWidth": 2}).encode(
    x=alt.X("Date:T", title=None),
    y=alt.Y("Equity share:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%"), title=None),
    tooltip=[alt.Tooltip("Date:T", format="%b %Y"), alt.Tooltip("Equity share:Q", format=".0%")])
fixed_rule = alt.Chart(pd.DataFrame({"y": [res["fixed_equity"]]})).mark_rule(
    color=COL["Fixed mix"], strokeDash=[5, 4], size=1.5).encode(y="y:Q")
left.altair_chart(style((eq_area + fixed_rule).properties(
    title="Equity share of your portfolio (rest in euro cash)"), height=260), width="stretch")
left.caption(f"Dashed line: average equity share over 2011–2025 ({res['fixed_equity']:.0%}).")

dd = dd[["MSCI World", "Strategy"]]
ddl = dd.rename(columns=NAME).rename_axis("Date").reset_index().melt("Date", var_name="Series", value_name="Drawdown")
ddl["order"] = (ddl["Series"] == NAME["Strategy"]).astype(int)
dd_chart = alt.Chart(ddl).mark_area(opacity=0.35, line={"strokeWidth": 1.8}).encode(
    x=alt.X("Date:T", title=None),
    y=alt.Y("Drawdown:Q", axis=alt.Axis(format="%"), title=None, stack=None),
    color=alt.Color("Series:N", scale=alt.Scale(domain=[NAME["Strategy"], NAME["MSCI World"]],
                                                range=[COL["Strategy"], COL["MSCI World"]])),
    order=alt.Order("order:Q"),
    tooltip=[alt.Tooltip("Date:T", format="%b %Y"), "Series:N", alt.Tooltip("Drawdown:Q", format=".1%")])
right.altair_chart(style(dd_chart.properties(title="Falls from the previous peak"), height=260), width="stretch")

# All historical periods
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
    d4.metric(f"Worst {horizon}-year period", f"{h['Worst cumulative return']:+.1%}",
              help=f"Total return of the portfolio in its worst {horizon}-year window since 2011, "
                   "i.e. if you had invested at the least favourable moment.")
    st.caption(f"Based on {int(h['Holding periods'])} overlapping {horizon}-year periods with monthly start dates "
               f"(lump sum, no contributions). Median outcome: {h['Median cumulative return']:+.1%} for the portfolio vs "
               f"{h['Median cumulative, deposits']:+.1%} for term deposits.")

hz = s.horizon_table(R, horizons=(1, 3, 5, 10), col="Strategy")
OUT = {"Beat PT deposits": ("beat term deposits", COL["PT deposits"]),
       "Beat inflation": ("beat inflation", COL["Inflation"]),
       "Lost money (nominal)": ("ended with a loss", COL["Neutral"])}
hzl = (hz[list(OUT)].rename(columns={k: v[0] for k, v in OUT.items()}).rename_axis("Holding period").reset_index()
       .melt("Holding period", var_name="Outcome", value_name="Share"))
out_scale = alt.Scale(domain=[v[0] for v in OUT.values()], range=[v[1] for v in OUT.values()])
base = alt.Chart(hzl).encode(
    x=alt.X("Holding period:N", sort=list(hz.index), title=None, axis=alt.Axis(labelAngle=0)),
    y=alt.Y("Share:Q", scale=alt.Scale(domain=[0, 1.08]), axis=alt.Axis(format="%", values=[0, .2, .4, .6, .8, 1]), title=None),
    color=alt.Color("Outcome:N", scale=out_scale))
hz_chart = (base.mark_line(strokeWidth=2.5) + base.mark_point(filled=True, size=70, opacity=1)
            + base.mark_text(dy=-12, fontSize=11, fontWeight="bold").encode(text=alt.Text("Share:Q", format=".0%"))
            .transform_filter(alt.datum.Outcome != OUT["Beat inflation"][0])
            + base.mark_text(dy=16, fontSize=11, fontWeight="bold").encode(text=alt.Text("Share:Q", format=".0%"))
            .transform_filter(alt.datum.Outcome == OUT["Beat inflation"][0]))
st.altair_chart(style(hz_chart.properties(title="Volatility targeting: outcomes by holding period (share of rolling windows)"), height=300),
                width="stretch")

# Risk ladder
st.subheader("How much risk is needed? Full sample 2011–2025")
rows = {}
for tv in sorted({0.02, 0.03, 0.05, 0.07, 0.10, 0.12, risk}):
    o = get_results(tv, lookback, max_eq, cost, rebal)
    st_ = s.stats(o["R"]["Strategy"], o["R"]["Cash (risk-free)"], o["R"]["Inflation"])
    hz5 = s.horizon_table(o["R"], horizons=(5,), col="Strategy").iloc[0]
    rows[f"{tv:.0%}"] = {"Avg equity": o["w_held"][s.EQUITY].mean(), "Real return per year": st_["Real CAGR (after PT inflation)"],
                         "Max drawdown": st_["Maximum drawdown"], "Beat deposits over 5y": hz5["Beat PT deposits"]}
ladder = pd.DataFrame(rows).T
ladder.index.name = "Risk level"

lad = ladder.reset_index().assign(Fall=lambda d: -d["Max drawdown"], Selected=lambda d: d["Risk level"] == f"{risk:.0%}")
ext = pd.DataFrame([{"Name": NAME[k] if k != "MSCI World" else "MSCI World", "Key": k,
                     "Fall": -s.max_drawdown(R[k]),
                     "Real return per year": s.stats(R[k], R["Cash (risk-free)"], R["Inflation"])["Real CAGR (after PT inflation)"]}
                    for k in ["MSCI World", "PT deposits"]])
xs = alt.X("Fall:Q", axis=alt.Axis(format="%", tickCount=8), title="Maximum drawdown")
ys = alt.Y("Real return per year:Q", axis=alt.Axis(format="%"), title="Real return per year")
ladder_line = alt.Chart(lad).mark_line(color=COL["Strategy"], strokeWidth=2.5).encode(x=xs, y=ys)
ladder_pts = alt.Chart(lad).mark_circle(opacity=1, stroke="white", strokeWidth=1.5).encode(
    x=xs, y=ys, size=alt.condition(alt.datum.Selected, alt.value(260), alt.value(90)),
    color=alt.condition(alt.datum.Selected, alt.value("#8E6A9C"), alt.value(COL["Strategy"])),
    tooltip=["Risk level:N", alt.Tooltip("Real return per year:Q", format="+.1%"), alt.Tooltip("Fall:Q", format=".1%", title="Max drawdown")])
ladder_txt = alt.Chart(lad).mark_text(dx=-10, dy=-12, fontWeight="bold", fontSize=11, color="#8E6A9C").encode(
    x=xs, y=ys, text="Risk level:N")
ext_pts = alt.Chart(ext).mark_circle(size=110, opacity=1, stroke="white", strokeWidth=1.5).encode(
    x=xs, y=ys, color=alt.Color("Key:N", scale=alt.Scale(domain=["MSCI World", "PT deposits"],
                                                          range=[COL["MSCI World"], COL["PT deposits"]]), legend=None))
ext_txt = alt.Chart(ext).mark_text(dy=-14, fontWeight="bold", fontSize=11).encode(
    x=xs, y=ys, text="Name:N", color=alt.Color("Key:N", scale=alt.Scale(domain=["MSCI World", "PT deposits"],
                                                                     range=[COL["MSCI World"], COL["PT deposits"]]), legend=None))
zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#b0b0b0").encode(y="y:Q")

l2, r2 = st.columns([3, 2])
l2.altair_chart(style((zero + ladder_line + ladder_pts + ladder_txt + ext_pts + ext_txt).properties(
    title="Real return vs maximum drawdown, by risk level"), height=340), width="stretch")
r2.markdown(html_table(ladder.rename(columns={"Real return per year": "Real return p.a."})), unsafe_allow_html=True)
r2.caption("Your selected risk level is highlighted. MSCI World and term deposits mark the two extremes.")

# Full performance statistics
with st.expander("Full performance statistics (as in the prospectus)"):
    rf, infl = R["Cash (risk-free)"], R["Inflation"]
    tbl = pd.DataFrame({c: s.stats(R[c], rf, infl) for c in ["Strategy", "Fixed mix", "MSCI World", "PT deposits"]})
    rel = pd.DataFrame({"vs Fixed mix": s.relative(R["Strategy"], R["Fixed mix"], rf),
                        "vs MSCI World": s.relative(R["Strategy"], R["MSCI World"], rf)})
    names = {"Strategy": "Volatility targeting", "Fixed mix": "Fixed mix", "MSCI World": "Equities only",
             "PT deposits": "Term deposits"}
    colors = {names[k]: COL[k] for k in names}
    st.markdown("**Stand-alone performance**")
    st.markdown(html_table(tbl.rename(columns=names), colors, {"Sharpe ratio": "{:.2f}"}, "{:.2%}"), unsafe_allow_html=True)
    st.markdown("**Volatility targeting relative to benchmarks**")
    rel_cols = {"vs Fixed mix": "vs Fixed mix", "vs MSCI World": "vs Equities only"}
    st.markdown(html_table(rel.rename(columns=rel_cols), {"vs Fixed mix": COL["Fixed mix"], "vs Equities only": COL["MSCI World"]},
                           {"Alpha t-stat": "{:.2f}", "Beta": "{:.2f}", "Information ratio": "{:.2f}"}, "{:.2%}"), unsafe_allow_html=True)
    st.caption(f"Fixed mix = constant {res['fixed_equity']:.0%} equities (the strategy's average). Means ×12, volatility ×√12, "
               "Sharpe vs euro cash (€STR ETF), beta not annualised.")

st.download_button("Download monthly returns (CSV)", R.to_csv().encode(), "beyond_deposits_monthly.csv", "text/csv")
