import json
import argparse
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from supabase import create_client


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
IMPORT_DIR = BASE_DIR / "supabase_import"

# Import order:
# parent/reference tables -> mapping tables -> budget table
IMPORT_PLAN = [
    ("unit_entity", "unit_entity.csv", "entity_id"),
    ("biro", "biro.csv", "biro_id"),
    ("fund", "fund.csv", "fund_id"),
    ("funds_center", "funds_center.csv", "funds_center_id"),
    ("commitment_item", "commitment_item.csv", "commitment_item_id"),
    ("master_fc", "master_fc.csv", "master_fc_id"),
    ("master_ci", "master_ci.csv", "master_ci_id"),
    ("master_fund", "master_fund.csv", "master_fund_id"),
    ("budget_master", "budget_master.csv", "budget_id"),
]

BATCH_SIZE = 500


# ============================================================
# ENVIRONMENT
# ============================================================

load_dotenv(BASE_DIR / ".env")

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")


def validate_environment():
    """Validate required configuration before starting."""

    if not SUPABASE_URL:
        raise RuntimeError(
            "SUPABASE_URL belum ditemukan di file .env."
        )

    if not SUPABASE_KEY:
        raise RuntimeError(
            "SUPABASE_KEY belum ditemukan di file .env."
        )

    if not IMPORT_DIR.exists():
        raise RuntimeError(
            f"Folder import tidak ditemukan: {IMPORT_DIR}"
        )


# ============================================================
# LOAD CSV
# ============================================================
def load_csv(csv_path):
    """Load CSV and safely convert missing values to JSON-compatible None."""

    df = pd.read_csv(csv_path)

    # Convert DataFrame to object so missing values
    # can be represented as Python None.
    df = df.astype(object)

    # Convert NaN / NaT to None.
    df = df.where(pd.notna(df), None)

    # Convert positive/negative infinity to None.
    df = df.replace(
        [float("inf"), float("-inf")],
        None
    )

    return df

def normalize_integer_columns(df, integer_columns):
    """Convert integer columns to Python int or None."""

    for column in integer_columns:
        if column not in df.columns:
            continue

        df[column] = pd.Series(
            [
                None
                if pd.isna(value)
                else int(float(value))
                for value in df[column]
            ],
            dtype=object
        )

    return df
# ============================================================
# VALIDATE CSV
# ============================================================
def validate_csv(df, table_name, primary_key):
    """Validate basic CSV requirements."""

    if primary_key not in df.columns:
        raise RuntimeError(
            f"[{table_name}] Primary key '{primary_key}' "
            f"tidak ditemukan di CSV.\n"
            f"Columns: {list(df.columns)}"
        )

    if df[primary_key].isna().any():
        raise RuntimeError(
            f"[{table_name}] Primary key '{primary_key}' "
            "mengandung NULL."
        )

    duplicate_count = df[primary_key].duplicated().sum()

    if duplicate_count > 0:
        raise RuntimeError(
            f"[{table_name}] Ditemukan {duplicate_count} "
            f"duplicate primary key pada '{primary_key}'."
        )


# ============================================================
# DRY RUN
# ============================================================
def dry_run():
    """Read and validate all import CSVs without touching Supabase."""

    print("=" * 70)
    print("SUPABASE IMPORT - DRY RUN")
    print("=" * 70)

    total_rows = 0

    for table_name, filename, primary_key in IMPORT_PLAN:

        csv_path = IMPORT_DIR / filename

        if not csv_path.exists():
            raise RuntimeError(
                f"File tidak ditemukan: {csv_path}"
            )

        df = load_csv(csv_path)

        # Normalize integer columns for budget_master
        # so values such as 5.0 become 5 and missing
        # values become Python None.
        if table_name == "budget_master":
            df = normalize_integer_columns(
                df,
                [
                    "budget_id",
                    "entity_id",
                    "biro_id",
                    "funds_center_id",
                    "commitment_item_id",
                    "budget_year",
                ]
            )

        # Final missing-value normalization
        df = df.astype(object)
        df = df.where(pd.notna(df), None)

        validate_csv(
            df,
            table_name,
            primary_key
        )

        row_count = len(df)
        total_rows += row_count

        print(
            f"{table_name:30} "
            f"{row_count:7,} rows   "
            f"PK={primary_key}"
        )

    print("-" * 70)
    print(f"TOTAL ROWS TO IMPORT: {total_rows:,}")
    print()
    print("DRY RUN PASSED")
    print("Tidak ada perubahan ke Supabase.")
    print("=" * 70)

# ============================================================
# CREATE SUPABASE CLIENT
# ============================================================

def create_supabase_client():
    return create_client(
        SUPABASE_URL,
        SUPABASE_KEY
    )


# ============================================================
# IMPORT ONE TABLE
# ============================================================

def import_table(
    supabase,
    table_name,
    filename,
    primary_key
):
    """Upsert one CSV table into Supabase in batches."""

    csv_path = IMPORT_DIR / filename

    print()
    print("-" * 70)
    print(f"IMPORTING: {table_name}")
    print("-" * 70)

    df = load_csv(csv_path)
    if table_name == "budget_master":
        df = normalize_integer_columns(
            df,
            [
                "budget_id",
                "entity_id",
                "biro_id",
                "funds_center_id",
                "commitment_item_id",
                "budget_year",
            ]
        )
    # Final conversion: all missing values must be Python None
    df = df.astype(object)
    df = df.where(pd.notna(df), None)
    
    validate_csv(
        df,
        table_name,
        primary_key
    )

    rows = df.to_dict(orient="records")

    print(f"CSV rows : {len(rows):,}")
    print(f"Primary key: {primary_key}")

    imported = 0

    for start in range(0, len(rows), BATCH_SIZE):

        batch = rows[start:start + BATCH_SIZE]
 # Validate that the batch can be serialized to JSON
# before sending it to Supabase.
        try:
            json.dumps(
                batch,
                allow_nan=False
            )
        except ValueError as e:
            print()
            print("JSON SERIALIZATION ERROR")
            print(f"Table : {table_name}")
            print(f"Rows  : {start + 1} - {start + len(batch)}")
            print(f"Error : {e}")
            raise
        print(
            f"  Upserting rows "
            f"{start + 1:,} - "
            f"{start + len(batch):,} ..."
        )

        response = (
            supabase
            .table(table_name)
            .upsert(
                batch,
                on_conflict=primary_key,
                default_to_null=False
            )
            .execute()
        )

        imported += len(batch)

        # If Supabase returns an error, the client
        # normally raises it during execute().
        if response is None:
            raise RuntimeError(
                f"Empty response from Supabase "
                f"for table '{table_name}'."
            )

    print(
        f"SUCCESS: {table_name} "
        f"-> {imported:,} rows processed"
    )

    return imported


# ============================================================
# IMPORT ALL TABLES
# ============================================================

def run_import():
    """Import all configured tables in dependency order."""

    print("=" * 70)
    print("SUPABASE IMPORT")
    print("=" * 70)

    validate_environment()

    supabase = create_supabase_client()

    total_processed = 0

    for table_name, filename, primary_key in IMPORT_PLAN:

        processed = import_table(
            supabase,
            table_name,
            filename,
            primary_key
        )

        total_processed += processed

    print()
    print("=" * 70)
    print("IMPORT COMPLETED")
    print("=" * 70)
    print(
        f"Total rows processed: {total_processed:,}"
    )
    print("=" * 70)


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Import Supabase-ready CSV files "
            "into Supabase."
        )
    )

    parser.add_argument(
        "--run",
        action="store_true",
        help=(
            "Actually import/upsert data "
            "into Supabase."
        )
    )

    args = parser.parse_args()

    validate_environment()

    if args.run:
        run_import()
    else:
        dry_run()


if __name__ == "__main__":
    main()