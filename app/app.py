import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Banking Fraud Dashboard", page_icon="🏦", layout="wide")


# ---------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------
# cache_data keeps the table in memory, so the file is read only once
# instead of every time a filter is clicked.
@st.cache_data
def load_data():
    df = pd.read_csv("data/transactions_master_table.csv", low_memory=False)

    df["date"] = pd.to_datetime(df["transaction_date"])
    df = df.sort_values("date")
    df["month"] = df["date"].dt.strftime("%b")
    df["weekday"] = df["date"].dt.day_name()
    df["hour"] = df["transaction_time"].str[:2].astype(int)
    df["amount_abs"] = df["amount"].abs()
    return df


df = load_data()

# ---------------------------------------------------------------------
# Title and filter
# ---------------------------------------------------------------------
st.title("🏦 Banking Fraud Detection Dashboard")
st.write("Card, e-Transfer and account transactions, May to October 2026.")

months = df["month"].unique()
selected_months = st.pills("Months", months, selection_mode="multi", default=months)

if not selected_months:
    st.warning("Select at least one month.")
    st.stop()

df = df[df["month"].isin(selected_months)]
fraud = df[df["is_fraud"] == 1]

# ---------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------
total_count = len(df)
fraud_count = len(fraud)
fraud_rate = 100 * fraud_count / total_count
fraud_amount = fraud["amount_abs"].sum()
avg_fraud_amount = fraud["amount_abs"].mean()

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total transactions", f"{total_count:,}", border=True)
col2.metric("Fraud transactions", f"{fraud_count:,}", border=True)
col3.metric("Fraud rate", f"{fraud_rate:.2f}%", border=True)
col4.metric("Fraud amount", f"${fraud_amount:,.0f}", border=True)
col5.metric("Avg fraud amount", f"${avg_fraud_amount:,.0f}", border=True)

# ---------------------------------------------------------------------
# Row 1: map of fraud in Canada | fraud rate by transaction category
# ---------------------------------------------------------------------
left, right = st.columns([2, 1])

with left.container(border=True, height="stretch"):
    st.markdown("### Fraud in Canada by city")

    canada = fraud[fraud["transaction_country"] == "Canada"]
    city_fraud = canada.groupby("transaction_city").agg(
        fraud_count=("transaction_id", "count"),
        fraud_amount=("amount_abs", "sum"),
        lat=("transaction_latitude", "mean"),
        lon=("transaction_longitude", "mean"),
    ).reset_index()

    fig = px.scatter_geo(
        city_fraud,
        lat="lat",
        lon="lon",
        size="fraud_count",
        color="fraud_amount",
        hover_name="transaction_city",
        color_continuous_scale="Reds",
        size_max=40,
        labels={"fraud_count": "Fraud transactions", "fraud_amount": "Fraud amount ($)"},
    )
    # Zoom the world map to Canada
    fig.update_geos(lataxis_range=[41, 62], lonaxis_range=[-130, -55], showsubunits=True)
    st.plotly_chart(fig)
    st.caption("Fraud outside Canada is not shown on the map.")

with right.container(border=True, height="stretch"):
    st.markdown("### Fraud rate by category")

    category = df.groupby("transaction_category_name").agg(
        total_transactions=("transaction_id", "count"),
        fraud_transactions=("is_fraud", "sum"),
    ).reset_index()
    category["fraud_rate_pct"] = 100 * category["fraud_transactions"] / category["total_transactions"]
    category = category.sort_values("fraud_rate_pct")

    fig = px.bar(
        category,
        x="fraud_rate_pct",
        y="transaction_category_name",
        orientation="h",
        color_discrete_sequence=["#c0392b"],
        labels={"fraud_rate_pct": "Fraud rate (%)", "transaction_category_name": ""},
    )
    st.plotly_chart(fig)

# ---------------------------------------------------------------------
# Row 2: heatmap of fraud rate by weekday and hour | monthly fraud trend
# ---------------------------------------------------------------------
left, right = st.columns(2)

with left.container(border=True, height="stretch"):
    st.markdown("### Fraud rate by day and hour")

    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    heatmap = df.pivot_table(index="weekday", columns="hour", values="is_fraud", aggfunc="mean") * 100
    heatmap = heatmap.reindex(weekdays)

    fig = px.imshow(
        heatmap,
        color_continuous_scale="Reds",
        aspect="auto",
        labels={"x": "Hour of day", "y": "", "color": "Fraud rate (%)"},
    )
    st.plotly_chart(fig)

with right.container(border=True, height="stretch"):
    st.markdown("### Monthly fraud rate")

    monthly = df.groupby("month", sort=False)["is_fraud"].mean().reset_index()
    monthly["fraud_rate_pct"] = 100 * monthly["is_fraud"]

    fig = px.line(
        monthly,
        x="month",
        y="fraud_rate_pct",
        markers=True,
        color_discrete_sequence=["#c0392b"],
        labels={"month": "", "fraud_rate_pct": "Fraud rate (%)"},
    )
    st.plotly_chart(fig)

# ---------------------------------------------------------------------
# Row 3: fraud transactions table (largest amount first)
# ---------------------------------------------------------------------
with st.container(border=True):
    st.markdown("### Fraud transactions (largest amount first)")

    columns = [
        "transaction_id", "transaction_date", "transaction_time", "transaction_category_name",
        "amount", "card_type", "vendor_name", "transaction_city", "transaction_country",
    ]
    st.dataframe(fraud.sort_values("amount_abs", ascending=False)[columns], hide_index=True)
