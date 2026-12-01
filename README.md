# Club Analytics Pipeline

[**Open the interactive demo**](https://iv0d.github.io/data_pipeline_clubdb/) · Sample data

This project simulates the operations of a sports club and turns ticket sales, dues and membership records into an analytics dashboard. I built it as the final project for Data Engineering I. It includes a SQL Server operational schema, a PostgreSQL star schema, Python ingestion, dbt models and an Airflow DAG.

## Architecture

```mermaid
graph TB
    subgraph Sources
        A[CSV files] --> B[Python ingestion]
        C[Operational database] --> D[Raw schema]
    end

    subgraph Transformation
        B --> D
        D --> F[dbt staging]
        F --> G[dbt marts]
        D --> P[SQL seed transformation]
        P --> H[PostgreSQL star schema]
    end

    subgraph Orchestration
        I[Airflow DAG] --> B
        I --> F
        I --> J[dbt tests]
        I --> K[Soda checks]
        I --> L[Daily metric exports]
    end

    H --> M[Streamlit dashboard]
    H --> N[Sample data snapshot]
    N --> Q[GitHub Pages demo]
```

## Data model

| Table | Grain |
| --- | --- |
| `fact_ticket_sales` | One row per ticket sold |
| `fact_dues_payments` | One row per membership due, with its payment status |
| `fact_attendance` | One row per simulated event check-in |
| `dim_member` | One row per club member |
| `dim_event` | One row per event, match or activity |
| `dim_date` | One row per calendar day from 2020 to 2030 |

## Results and next steps

With the sample data, PostgreSQL loads 15 ticket sales, 15 dues records, 15 active members and 45 events, matches and activities. The dashboard shows **$18,600 in ticket revenue** and **$35,000 in dues collected**. Ticket revenue is the sum of `analytics.fact_ticket_sales.ticket_price`. Dues collected is the sum of `payment_amount` across the seven rows in `analytics.fact_dues_payments` where `is_paid = true`. The member count comes from `analytics.dim_member.status_active`.

The demo runs against a snapshot of the SQL warehouse. The source lacks transaction timestamps, so the load date stands in for the ticket sale date and the due date stands in for the payment date on paid dues. Attendance is simulated in SQL. The dashboard covers ticket sales, dues, members and events.

Next steps are to capture actual sale and payment timestamps, collect attendance through check-ins, and add an integration test that exercises the Airflow, dbt and Soda workflow.

## Quick start

Use Docker Compose and Python 3.11 to run the dashboard against a fresh local PostgreSQL database.

```bash
git clone https://github.com/Iv0D/data_pipeline_clubdb.git
cd data_pipeline_clubdb

docker compose up -d --wait postgres
docker compose exec -T postgres psql -U postgres -d club_analytics -v ON_ERROR_STOP=1 < sql/star_schema.sql
docker compose exec -T postgres psql -U postgres -d club_analytics -v ON_ERROR_STOP=1 < sql/populate_star_schema.sql

python3 -m venv .venv
source .venv/bin/activate
python -m pip install pandas plotly streamlit sqlalchemy psycopg2-binary
streamlit run streamlit_app.py
```

## Project structure

| Path | Purpose |
| --- | --- |
| `club_database_script.sql` | Original SQL Server database, seed data and example queries |
| `sql/` | PostgreSQL seed data, star schema and indexes |
| `scripts/` | Synthetic CSV generation and batch loading |
| `models/` | dbt staging views, marts and schema tests |
| `airflow/dags/` | Daily ingestion, transformation, quality checks and metric export |
| `soda/` | Data quality configuration |
| `tests/` | Ingestion unit tests |
| `streamlit_app.py` | Dashboard for revenue, dues, members and events |
| `demo/` | Browser entry point and sample snapshot export |

## Pipeline and quality checks

Python generates sample CSVs for tickets, dues and attendance. The dbt staging views clean and standardize raw records, and the marts apply business logic to the fact and dimension models. The Airflow DAG defines a daily sequence for ingestion, dbt, quality checks and metric export. The local Airflow web interface uses port 8080.

The warehouse uses foreign keys for referential integrity. dbt adds uniqueness, non-null and relationship checks, and the Soda configuration describes business-rule and freshness checks. The repository also defines a GitHub Actions workflow for unit tests, service checks and security scanning.

Run the ingestion tests from the repository root.

```bash
python -m pytest tests/ -v
```

From the same directory, use the checked-in dbt profile and Soda configuration with a configured PostgreSQL instance.

```bash
dbt deps --profiles-dir .
dbt test --profiles-dir .
soda scan -d postgres_local -c soda/configuration.yml
```

Generate and serve the dbt catalog and lineage graph with `dbt docs generate --profiles-dir .` and `dbt docs serve --profiles-dir .`.

## Configuration

The dashboard uses `DATABASE_URL` when set. Its local default points to the PostgreSQL service in Docker Compose. `profiles.yml` defines the dbt connection, and `env.example` lists the environment variables for the pipeline. Docker Compose configures Airflow with LocalExecutor and PostgreSQL, with DAGs under `/opt/airflow/dags` and logs under `/opt/airflow/logs`.

## Example queries

### Monthly dues collected

```sql
SELECT
    dd.year,
    dd.month,
    SUM(fdp.payment_amount) AS dues_collected
FROM analytics.fact_dues_payments fdp
JOIN analytics.dim_date dd ON fdp.date_key = dd.date_key
WHERE fdp.is_paid = true
GROUP BY dd.year, dd.month
ORDER BY dd.year, dd.month;
```

### Events by simulated attendance

```sql
SELECT
    de.event_name,
    de.event_type,
    COUNT(*) AS attendance_count
FROM analytics.fact_attendance fa
JOIN analytics.dim_event de ON fa.event_key = de.event_key
GROUP BY de.event_key, de.event_name, de.event_type
ORDER BY attendance_count DESC;
```

### Active member share by registration cohort

```sql
SELECT
    registration_year,
    registration_month,
    COUNT(*) AS total_members,
    COUNT(*) FILTER (WHERE status_active) AS active_members,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status_active) / COUNT(*), 2) AS active_share_pct
FROM analytics.dim_member
GROUP BY registration_year, registration_month
ORDER BY registration_year, registration_month;
```

## Demo deployment

GitHub Actions loads the SQL seed data into temporary PostgreSQL and exports the columns the dashboard uses. GitHub Pages serves the resulting snapshot and Stlite runs the Streamlit app in the browser. The Pages workflow runs when the dashboard or its sample data changes on `main`.

## Contributing

Fork the repository, create a feature branch, run the relevant checks and open a pull request. Use GitHub Issues for bug reports and GitHub Discussions for questions.

## License

This project is licensed under the MIT License.

Built by Ivo Danko.
