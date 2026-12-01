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


# Main dashboard
def main():
    st.set_page_config(
        page_title="Club Analytics Dashboard",
        page_icon="🏆",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.title("🏆 Club Analytics Dashboard")
    if SNAPSHOT.exists():
        st.caption("Interactive demo using the club's sample data.")
    st.markdown("---")

    with st.spinner("Loading data..."):
        data = load_dashboard_data()
        ticket_sales = data["ticket_sales"]
        dues_payments = data["dues_payments"]
        members = data["members"]
        events = data["events"]

    st.sidebar.header("Filters")
    sale_dates = pd.to_datetime(ticket_sales["sale_date"])
    dues_dates = pd.to_datetime(dues_payments["payment_date"]).fillna(
        pd.to_datetime(dues_payments["due_date"])
    )
    dates = pd.concat([sale_dates, dues_dates]).dropna()
    date_range = ()
    if not dates.empty:
        min_date = dates.min().date()
        max_date = dates.max().date()
        date_range = st.sidebar.date_input(
            "Date Range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )

    # Event type filter
    event_types = st.sidebar.multiselect(
        "Event Types",
        options=['EVENT', 'PARTIDO', 'ACTIVIDAD'],
        default=['EVENT', 'PARTIDO', 'ACTIVIDAD']
    )

    # Member status filter
    member_statuses = st.sidebar.multiselect(
        "Member Status",
        options=['Active', 'Inactive'],
        default=['Active', 'Inactive']
    )

    # Apply filters
    if len(date_range) == 2:
        start_date, end_date = map(pd.Timestamp, date_range)
        ticket_sales = ticket_sales[sale_dates.between(start_date, end_date)]
        dues_payments = dues_payments[dues_dates.between(start_date, end_date)]
    ticket_sales = ticket_sales[ticket_sales['event_type'].isin(event_types)]
    dues_payments = dues_payments[dues_payments['member_status'].isin(member_statuses)]

    # Key Metrics
    st.header("📊 Key Metrics")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        total_revenue = ticket_sales['ticket_price'].sum()
        st.metric(
            label="Total Ticket Revenue",
            value=f"${total_revenue:,.2f}",
            delta=f"{len(ticket_sales)} tickets sold"
        )

    with col2:
        paid_dues = dues_payments[dues_payments['is_paid'].eq(True)]
        total_dues = paid_dues['payment_amount'].sum()
        st.metric(
            label="Total Dues Collected",
            value=f"${total_dues:,.2f}",
            delta=f"{len(paid_dues)} payments"
        )

    with col3:
        active_members = len(members[members['status_active'].eq(True)])
        st.metric(
            label="Active Members",
            value=active_members,
            delta=f"{len(members)} total members"
        )

    with col4:
        avg_revenue_per_member = total_dues / active_members if active_members > 0 else 0
        st.metric(
            label="Avg Dues per Active Member",
            value=f"${avg_revenue_per_member:,.2f}",
        )

    st.markdown("---")

    # Charts
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("📈 Revenue Trends")

        # Monthly revenue
        monthly_revenue = (
            ticket_sales.assign(period=sale_dates.dt.strftime("%Y-%m"))
            .groupby("period", as_index=False)["ticket_price"]
            .sum()
        )

        fig_revenue = px.line(
            monthly_revenue,
            x='period',
            y='ticket_price',
            title="Monthly Ticket Revenue",
            markers=True,
            labels={'ticket_price': 'Revenue ($)', 'period': 'Month'}
        )
        st.plotly_chart(fig_revenue, use_container_width=True)

    with col2:
        st.subheader("🎯 Event Performance")

        # Event type revenue
        event_revenue = ticket_sales.groupby('event_type')['ticket_price'].sum().reset_index()

        fig_event = px.pie(
            event_revenue,
            values='ticket_price',
            names='event_type',
            title="Revenue by Event Type"
        )
        st.plotly_chart(fig_event, use_container_width=True)

    # Member Analysis
    st.subheader("👥 Member Analysis")

    col1, col2 = st.columns(2)

    with col1:
        # Member registration trends
        registration_period = pd.to_datetime(members['registration_date']).dt.strftime("%Y-%m")
        member_registrations = registration_period.value_counts().sort_index()

        fig_members = px.bar(
            member_registrations.rename_axis('period').reset_index(name='registrations'),
            x='period',
            y='registrations',
            title="Member Registrations by Month",
            labels={'registrations': 'New Members', 'period': 'Month'}
        )
        st.plotly_chart(fig_members, use_container_width=True)

    with col2:
        # Payment status distribution
        payment_status = dues_payments['payment_status'].value_counts().reset_index(name='count')
        payment_status.columns = ['payment_status', 'count']

        fig_payments = px.bar(
            payment_status,
            x='payment_status',
            y='count',
            title="Payment Status Distribution",
            labels={'count': 'Number of Payments', 'payment_status': 'Status'}
        )
        st.plotly_chart(fig_payments, use_container_width=True)

    # Data Tables
    st.subheader("📋 Detailed Data")

    tab1, tab2, tab3, tab4 = st.tabs(["Ticket Sales", "Dues Payments", "Members", "Events"])

    with tab1:
        st.dataframe(
            ticket_sales[['full_name', 'event_name', 'event_type', 'ticket_price', 'sale_date']].head(20),
            use_container_width=True
        )

    with tab2:
        st.dataframe(
            dues_payments[['full_name', 'payment_amount', 'payment_status', 'payment_date']].head(20),
            use_container_width=True
        )

    with tab3:
        st.dataframe(
            members[['full_name', 'status', 'registration_date', 'member_tenure_months']].head(20),
            use_container_width=True
        )

    with tab4:
        st.dataframe(
            events[['event_name', 'event_type', 'sport', 'event_date', 'location']].head(20),
            use_container_width=True
        )


if __name__ == "__main__":
    main()
