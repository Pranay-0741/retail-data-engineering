
from pathlib import Path
import argparse
import numpy as np
import pandas as pd

# ------------------------------------------
# 1. Project configuration
# ------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]

START_DATE = "2025-01-01"
END_DATE = "2026-12-31"
RANDOM_SEED = 42

COUNTRIES = [
    ("IND", "India", "Asia Pacific", "Asia/Kolkata"),
    ("JPN", "Japan", "Asia Pacific", "Asia/Tokyo"),
    ("SGP", "Singapore", "Asia Pacific", "Asia/Singapore"),
    ("AUS", "Australia", "Asia Pacific", "Australia/Sydney"),
    ("GBR", "United Kingdom", "Europe", "Europe/London"),
    ("DEU", "Germany", "Europe", "Europe/Berlin"),
    ("FRA", "France", "Europe", "Europe/Paris"),
    ("USA", "United States", "North America", "America/New_York"),
    ("CAN", "Canada", "North America", "America/Toronto"),
    ("MEX", "Mexico", "North America", "America/Mexico_City"),
    ("ARE", "United Arab Emirates", "Middle East & Africa", "Asia/Dubai"),
    ("SAU", "Saudi Arabia", "Middle East & Africa", "Asia/Riyadh"),
    ("ZAF", "South Africa", "Middle East & Africa", "Africa/Johannesburg"),
    ("BRA", "Brazil", "South America", "America/Sao_Paulo"),
]


# ------------------------------------------
# 2. Generate outlet configurations
# ------------------------------------------

def generate_outlets(outlet_count, output_dir):

    outlets = []
    country_counts = {}

    for i in range(outlet_count):

        code, country, region, timezone = COUNTRIES[
            i % len(COUNTRIES)
        ]

        country_counts[code] = country_counts.get(code, 0) + 1

        outlet_id = f"{code}{country_counts[code]:03d}"

        source_path = output_dir / "sources" / outlet_id

        outlets.append({
            "outlet_id": outlet_id,
            "outlet_name": f"{country} Outlet {country_counts[code]:03d}",
            "country": country,
            "region": region,
            "timezone": timezone,
            "source_path": source_path.relative_to(BASE_DIR).as_posix(),
            "collection_interval_hours": 24,
            "collection_time_local": "02:00:00",
            "operating_days": "1,2,3,4,5,6,7",
            "activation_date": START_DATE,
            "is_active": 1
        })

    return pd.DataFrame(outlets)


# ------------------------------------------
# 3. Generate daily outlet statistics
# ------------------------------------------

def generate_outlet_data(outlet_id, rng):

    dates = pd.date_range(START_DATE, END_DATE, freq="D")

    base_transactions = int(rng.integers(800, 12000))

    # High-volume outlet for anomaly testing
    if outlet_id == "IND001":
        base_transactions = 100000

    registered_customers = base_transactions * 25

    registered_products = int(rng.integers(2000, 15000))

    annual_growth = rng.uniform(0.05, 0.15)

    records = []

    for day_number, date in enumerate(dates):

        # Gradual growth over time
        growth_factor = (
            1 + annual_growth
        ) ** (day_number / 365)

        # Weekend demand
        weekend_factor = 1.20 if date.dayofweek >= 5 else 1.0

        # Seasonal demand
        seasonal_factor = {
            1: 0.90,
            2: 0.95,
            10: 1.10,
            11: 1.20,
            12: 1.30
        }.get(date.month, 1.0)

        random_factor = rng.uniform(0.90, 1.10)

        sales_transactions = int(
            base_transactions
            * growth_factor
            * weekend_factor
            * seasonal_factor
            * random_factor
        )

        # Customer registration growth
        registered_customers += int(
            sales_transactions * rng.uniform(0.002, 0.006)
        )

        # Simulated customers active within the last 90 days
        active_customers = int(
            registered_customers * rng.uniform(0.45, 0.70)
        )

        # Product catalogue changes
        registered_products = max(
            100,
            registered_products + int(rng.integers(-5, 15))
        )

        invoices_generated = int(
            sales_transactions * rng.uniform(0.95, 1.0)
        )

        refund_transactions = int(
            sales_transactions * rng.uniform(0.01, 0.04)
        )

        online_orders = int(
            sales_transactions * rng.uniform(0.10, 0.30)
        )

        online_cancellations = int(
            online_orders * rng.uniform(0.02, 0.08)
        )

        records.append({
            "outlet_id": outlet_id,
            "business_date": date.strftime("%Y-%m-%d"),
            "registered_customers": registered_customers,
            "active_customers": active_customers,
            "registered_products": registered_products,
            "sales_transactions": sales_transactions,
            "invoices_generated": invoices_generated,
            "refund_transactions": refund_transactions,
            "online_orders": online_orders,
            "online_cancellations": online_cancellations
        })

    return pd.DataFrame(records)


# ------------------------------------------
# 4. Validate generated data
# ------------------------------------------

def validate_data(df):

    assert not df.isnull().any().any()

    assert not df.duplicated(
        subset=["outlet_id", "business_date"]
    ).any()

    numeric_columns = df.select_dtypes(include="number")

    assert (numeric_columns >= 0).all().all()

    assert (
        df["active_customers"] <= df["registered_customers"]
    ).all()

    assert (
        df["online_cancellations"] <= df["online_orders"]
    ).all()


# ------------------------------------------
# 5. Main generation process
# ------------------------------------------

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--outlets",
        type=int,
        default=56
    )

    parser.add_argument(
        "--output",
        choices=["baseline", "scale_test"],
        default="baseline"
    )

    args = parser.parse_args()

    if args.outlets < 1:
        parser.error("Outlet count must be positive.")

    if args.output == "baseline":
        output_dir = BASE_DIR / "data"
    else:
        output_dir = BASE_DIR / "data" / "scale_test"

    output_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(RANDOM_SEED)

    outlets = generate_outlets(args.outlets, output_dir)

    outlets.to_csv(
        output_dir / "outlet_config.csv",
        index=False
    )

    total_records = 0

    print("Starting synthetic data generation...")
    print("-" * 50)

    for outlet_id in outlets["outlet_id"]:

        outlet_dir = output_dir / "sources" / outlet_id

        outlet_dir.mkdir(parents=True, exist_ok=True)

        df = generate_outlet_data(outlet_id, rng)

        validate_data(df)

        df.to_csv(
            outlet_dir / "historical.csv",
            index=False
        )

        total_records += len(df)

        print(f"{outlet_id}: {len(df):,} records generated")

    print("-" * 50)
    print("DATA GENERATION COMPLETED")
    print(f"Total outlets  : {len(outlets)}")
    print(f"Total countries: {outlets['country'].nunique()}")
    print(f"Total regions  : {outlets['region'].nunique()}")
    print(f"Total records  : {total_records:,}")
    print(f"Start date     : {START_DATE}")
    print(f"End date       : {END_DATE}")
    print(f"Output location: {output_dir}")


if __name__ == "__main__":
    main()
