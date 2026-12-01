import json
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

SNAPSHOT = Path(__file__).with_name("dashboard_snapshot.json")
DASHBOARD_QUERIES = {
    "ticket_sales": """
        SELECT dm.full_name, de.event_name, fts.event_type, fts.ticket_price, fts.sale_date
        FROM analytics.fact_ticket_sales fts
        LEFT JOIN analytics.dim_member dm ON fts.member_key = dm.member_key
        LEFT JOIN analytics.dim_event de ON fts.event_key = de.event_key
        ORDER BY fts.sale_date DESC, fts.ticket_sale_key
    """,
    "dues_payments": """
        SELECT dm.full_name, dm.status AS member_status, fdp.payment_amount,
               fdp.payment_status, fdp.payment_date, fdp.due_date, fdp.is_paid
        FROM analytics.fact_dues_payments fdp
        LEFT JOIN analytics.dim_member dm ON fdp.member_key = dm.member_key
        ORDER BY fdp.payment_date DESC NULLS LAST, fdp.dues_payment_key
    """,
    "members": """
        SELECT full_name, status, status_active, registration_date, member_tenure_months
        FROM analytics.dim_member
        ORDER BY registration_date DESC, member_key
    """,
    "events": """
        SELECT event_name, event_type, sport, event_date, location
        FROM analytics.dim_event
        ORDER BY event_date DESC, event_key
    """,
}


def query_dashboard_data():
    from sqlalchemy import create_engine, text

    database_url = os.getenv(
        "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/club_analytics"
    )
    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            return {
                name: pd.read_sql_query(text(query), connection)
                for name, query in DASHBOARD_QUERIES.items()
            }
    finally:
        engine.dispose()


@st.cache_data
def load_dashboard_data():
    if SNAPSHOT.exists():
        snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        return {
            name: pd.DataFrame(frame["data"], columns=frame["columns"])
            for name, frame in snapshot.items()
        }
    return query_dashboard_data()


EVENT_TYPES = {"EVENT": "Events", "PARTIDO": "Matches", "ACTIVIDAD": "Activities"}
ACCENT = "#0f766e"
STYLE = Path(__file__).with_name("dashboard.css")


def render_chart(title, figure, *, has_data, currency_axis=None):
    with st.container(border=True):
        st.subheader(title)
        if not has_data:
            st.info("No records match these filters.")
            return

        figure.update_layout(
            template="plotly_white",
            height=248,
            margin=dict(l=4, r=14, t=14, b=8),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="system-ui, sans-serif", size=12, color="#475569"),
            showlegend=False,
            hoverlabel=dict(bgcolor="#14283f", font_color="white"),
            bargap=0.44,
        )
        figure.update_xaxes(title=None, automargin=True, gridcolor="#e7eef4")
        figure.update_yaxes(title=None, automargin=True, gridcolor="#e7eef4")
        if currency_axis == "x":
            figure.update_xaxes(tickprefix="$", separatethousands=True)
        if currency_axis == "y":
            figure.update_yaxes(tickprefix="$", separatethousands=True)

        st.plotly_chart(figure, theme=None, config={"displayModeBar": False})


def render_records(ticket_sales, dues_payments, members, events):
    st.header("Records")
    tabs = st.tabs(["Ticket sales", "Dues payments", "Members", "Events"])

    tickets = ticket_sales.assign(event_type=ticket_sales["event_type"].map(EVENT_TYPES))
    event_details = events.assign(event_type=events["event_type"].map(EVENT_TYPES))
    table_specs = [
        (tickets, {
            "full_name": "Member", "event_name": "Event", "event_type": "Type",
            "ticket_price": st.column_config.NumberColumn("Ticket price", format="dollar"),
            "sale_date": st.column_config.DateColumn("Sale date", format="MMM D, YYYY"),
        }),
        (dues_payments, {
            "full_name": "Member",
            "payment_amount": st.column_config.NumberColumn("Dues amount", format="dollar"),
            "payment_status": "Status", "payment_date": st.column_config.DateColumn(
                "Payment date", format="MMM D, YYYY"
            ),
        }),
        (members, {
            "full_name": "Member", "status": "Status",
            "registration_date": st.column_config.DateColumn("Joined", format="MMM D, YYYY"),
            "member_tenure_months": "Membership (months)",
        }),
        (event_details, {
            "event_name": "Event", "event_type": "Type", "sport": "Sport",
            "event_date": st.column_config.DateColumn("Date", format="MMM D, YYYY"),
            "location": "Venue",
        }),
    ]

    for tab, (frame, columns) in zip(tabs, table_specs):
        with tab:
            if frame.empty:
                st.info("No records match these filters.")
                continue
            records = frame[list(columns)].head(20).copy()
            for name in records.columns.intersection(
                ["sale_date", "payment_date", "registration_date", "event_date"]
            ):
                records[name] = pd.to_datetime(records[name])
            st.caption(f"Showing {len(records):,} of {len(frame):,} records")
            st.dataframe(records, hide_index=True, column_config=columns)


def main():
    st.set_page_config(page_title="Club Analytics", layout="wide", initial_sidebar_state="auto")
    st.markdown(f"<style>{STYLE.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
    source = "Sample data snapshot" if SNAPSHOT.exists() else "PostgreSQL warehouse"
    st.markdown(
        f"""
        <section class="club-banner">
          <div class="club-source">{source}</div>
          <h1>Club Analytics</h1>
          <p>Ticket revenue, membership dues and club activity.</p>
        </section>
        """,
        unsafe_allow_html=True,
    )

    with st.spinner("Loading data..."):
        data = load_dashboard_data()
    ticket_sales = data["ticket_sales"]
    dues_payments = data["dues_payments"]
    members = data["members"]

    sale_dates = pd.to_datetime(ticket_sales["sale_date"])
    dues_dates = pd.to_datetime(dues_payments["payment_date"]).fillna(
        pd.to_datetime(dues_payments["due_date"])
    )
    dates = pd.concat([sale_dates, dues_dates]).dropna()

    with st.sidebar:
        st.header("Filters")
        date_range = ()
        if not dates.empty:
            min_date = dates.min().date()
            max_date = dates.max().date()
            date_range = st.date_input(
                "Date range",
                value=(min_date, max_date),
                min_value=min_date,
                max_value=max_date,
                format="YYYY/MM/DD",
            )
        event_types = st.multiselect(
            "Ticket event types",
            options=list(EVENT_TYPES),
            default=list(EVENT_TYPES),
            format_func=EVENT_TYPES.__getitem__,
        )
        member_statuses = st.multiselect(
            "Dues member status",
            options=["Active", "Inactive"],
            default=["Active", "Inactive"],
        )
        st.caption("The date range applies to ticket sales and dues.")

    if len(date_range) == 2:
        start_date, end_date = map(pd.Timestamp, date_range)
        ticket_sales = ticket_sales[sale_dates.between(start_date, end_date)]
        dues_payments = dues_payments[dues_dates.between(start_date, end_date)]

    ticket_sales = ticket_sales[ticket_sales["event_type"].isin(event_types)]
    dues_payments = dues_payments[dues_payments["member_status"].isin(member_statuses)]
    paid_dues = dues_payments[dues_payments["is_paid"].eq(True)]
    total_dues = paid_dues["payment_amount"].sum()
    active_members = int(members["status_active"].eq(True).sum())
    avg_dues = total_dues / active_members if active_members else 0

    st.header("Overview")
    metrics = [
        ("Ticket revenue", f"${ticket_sales['ticket_price'].sum():,.2f}",
         f"{len(ticket_sales):,} tickets sold"),
        ("Dues collected", f"${total_dues:,.2f}", f"{len(paid_dues):,} payments"),
        ("Active members", f"{active_members:,}", f"{len(members):,} total members"),
        ("Dues per member", f"${avg_dues:,.2f}", "Per active member"),
    ]
    for column, (label, value, note) in zip(st.columns(4), metrics):
        with column, st.container(border=True):
            st.metric(label, value)
            st.caption(note)

    monthly_revenue = (
        ticket_sales.assign(month=sale_dates.dt.to_period("M"))
        .groupby("month")["ticket_price"]
        .sum()
        .reset_index()
    )
    monthly_revenue["month"] = monthly_revenue["month"].dt.strftime("%b %Y")
    event_revenue = (
        ticket_sales.assign(category=ticket_sales["event_type"].map(EVENT_TYPES))
        .groupby("category")["ticket_price"]
        .sum()
        .sort_values()
        .reset_index()
    )

    st.header("Revenue")
    trend, breakdown = st.columns([3, 2])
    with trend:
        chart = px.bar(
            monthly_revenue, x="month", y="ticket_price", color_discrete_sequence=[ACCENT]
        )
        chart.update_xaxes(type="category")
        chart.update_traces(width=0.38, hovertemplate="%{x}<br>$%{y:,.2f}<extra></extra>")
        render_chart("Ticket revenue by month", chart, has_data=not monthly_revenue.empty,
                     currency_axis="y")
    with breakdown:
        chart = px.bar(
            event_revenue, x="ticket_price", y="category", orientation="h",
            color_discrete_sequence=["#355578"],
        )
        chart.update_traces(hovertemplate="%{y}<br>$%{x:,.2f}<extra></extra>")
        render_chart("Ticket revenue by event type", chart, has_data=not event_revenue.empty,
                     currency_axis="x")

    st.header("Membership")
    registrations = (
        pd.to_datetime(members["registration_date"]).dt.to_period("M")
        .value_counts().sort_index().rename_axis("month").reset_index(name="count")
    )
    registrations["month"] = registrations["month"].dt.strftime("%b %Y")
    payment_status = dues_payments["payment_status"].value_counts().rename_axis("status")
    payment_status = payment_status.reset_index(name="count")
    member_chart, dues_chart = st.columns([3, 2])
    with member_chart:
        chart = px.bar(registrations, x="month", y="count", color_discrete_sequence=[ACCENT])
        chart.update_xaxes(type="category")
        chart.update_yaxes(dtick=1 if registrations["count"].max() <= 20 else None)
        chart.update_traces(hovertemplate="%{x}<br>%{y} registrations<extra></extra>")
        render_chart("New members by month", chart, has_data=not registrations.empty)
    with dues_chart:
        chart = px.bar(
            payment_status, x="status", y="count", color="status",
            color_discrete_map={"Paid": ACCENT, "Overdue": "#a45522", "Pending": "#57728d"},
            category_orders={"status": ["Paid", "Pending", "Overdue"]},
        )
        chart.update_yaxes(dtick=1 if payment_status["count"].max() <= 20 else None)
        chart.update_traces(hovertemplate="%{x}<br>%{y} dues records<extra></extra>")
        render_chart("Dues by payment status", chart, has_data=not payment_status.empty)

    render_records(ticket_sales, dues_payments, members, data["events"])


if __name__ == "__main__":
    main()
