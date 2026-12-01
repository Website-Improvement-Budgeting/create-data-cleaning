
import os

from dotenv import load_dotenv
from supabase import create_client


# ============================================================
# LOAD ENVIRONMENT VARIABLES
# ============================================================

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")


# ============================================================
# VALIDATE CONFIGURATION
# ============================================================

if not SUPABASE_URL:
    raise RuntimeError(
        "SUPABASE_URL belum ditemukan. "
        "Pastikan sudah diisi di file .env."
    )

if not SUPABASE_KEY:
    raise RuntimeError(
        "SUPABASE_KEY belum ditemukan. "
        "Pastikan sudah diisi di file .env."
    )


# ============================================================
# CREATE SUPABASE CLIENT
# ============================================================

supabase = create_client(
    SUPABASE_URL,
    SUPABASE_KEY
)


# ============================================================
# TEST CONNECTION
# ============================================================

print("=" * 70)
print("SUPABASE CONNECTION TEST")
print("=" * 70)

print("URL loaded :", bool(SUPABASE_URL))
print("KEY loaded :", bool(SUPABASE_KEY))

try:
    response = (
        supabase
        .table("unit_entity")
        .select("entity_id")
        .limit(1)
        .execute()
    )

    print("Connection : SUCCESS")
    print("Query test :", response.data)

except Exception as e:
    print("Connection : FAILED")
    print("Error      :", str(e))

print("=" * 70)