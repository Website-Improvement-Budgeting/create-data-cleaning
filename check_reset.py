import re

# ============================================================
# LOAD FILES
# ============================================================

with open("schema_silog.sql", encoding="utf-8") as f:
    schema_sql = f.read()

with open("reset_database.sql", encoding="utf-8") as f:
    reset_sql = f.read()


# ============================================================
# 1. SCHEMA TABLE vs RESET TABLE
# ============================================================

schema_tables = set(
    re.findall(
        r'CREATE TABLE IF NOT EXISTS "public"\."([^"]+)"',
        schema_sql,
        re.IGNORECASE
    )
)

reset_tables = set(
    re.findall(
        r'public\.([A-Za-z0-9_]+)',
        reset_sql,
        re.IGNORECASE
    )
)

print("=" * 70)
print("RESET DATABASE vs SCHEMA AUDIT")
print("=" * 70)

print(f"Schema tables : {len(schema_tables)}")
print(f"Reset tables  : {len(reset_tables)}")

print("\nMissing:")
print(sorted(schema_tables - reset_tables))

print("\nExtra:")
print(sorted(reset_tables - schema_tables))

if schema_tables == reset_tables:
    print("\nPASS: RESET TABLES MATCH SCHEMA")
else:
    print("\nFAIL: RESET TABLES DO NOT MATCH SCHEMA")


# ============================================================
# 2. SQL SAFETY AUDIT
# ============================================================

# Remove single-line comments before checking executable SQL
sql_clean = re.sub(r"--.*", "", reset_sql)

print("\n" + "=" * 70)
print("RESET DATABASE SQL SAFETY AUDIT")
print("=" * 70)

checks = {
    "BEGIN": len(re.findall(r"\bBEGIN\s*;", sql_clean, re.IGNORECASE)),
    "TRUNCATE TABLE": len(
        re.findall(r"\bTRUNCATE\s+TABLE\b", sql_clean, re.IGNORECASE)
    ),
    "RESTART IDENTITY": len(
        re.findall(r"\bRESTART\s+IDENTITY\s*;", sql_clean, re.IGNORECASE)
    ),
    "COMMIT": len(re.findall(r"\bCOMMIT\s*;", sql_clean, re.IGNORECASE)),
    "DROP TABLE": len(
        re.findall(r"\bDROP\s+TABLE\b", sql_clean, re.IGNORECASE)
    ),
    "DROP SCHEMA": len(
        re.findall(r"\bDROP\s+SCHEMA\b", sql_clean, re.IGNORECASE)
    ),
    "CASCADE": len(
        re.findall(r"\bCASCADE\b", sql_clean, re.IGNORECASE)
    ),
}

for name, count in checks.items():
    print(f"{name:20}: {count}")

if (
    checks["BEGIN"] == 1
    and checks["TRUNCATE TABLE"] == 1
    and checks["RESTART IDENTITY"] == 1
    and checks["COMMIT"] == 1
    and checks["DROP TABLE"] == 0
    and checks["DROP SCHEMA"] == 0
    and checks["CASCADE"] == 0
):
    print("\nPASS: SQL RESET STRUCTURE IS SAFE")
else:
    print("\nREVIEW REQUIRED")


# ============================================================
# 3. FOREIGN KEY RESET SCOPE AUDIT
# ============================================================

print("\n" + "=" * 70)
print("FOREIGN KEY RESET SCOPE AUDIT")
print("=" * 70)

# Ambil seluruh statement ALTER TABLE ONLY secara utuh
alter_matches = re.finditer(
    r'ALTER TABLE ONLY\s+"public"\."([^"]+)".*?;',
    schema_sql,
    re.IGNORECASE | re.DOTALL
)

fks = []
alter_blocks_count = 0

for match in alter_matches:

    alter_blocks_count += 1

    child_table = match.group(1)
    statement = match.group(0)

    fk_matches = re.findall(
        r'FOREIGN KEY\s*\(([^)]+)\)\s*'
        r'REFERENCES\s+"public"\."([^"]+)"',
        statement,
        re.IGNORECASE
    )

    for columns, parent_table in fk_matches:
        fks.append(
            (child_table, columns.strip(), parent_table)
        )

fk_parent_outside = [
    (child, parent)
    for child, columns, parent in fks
    if parent not in reset_tables
]

fk_child_outside = [
    (child, parent)
    for child, columns, parent in fks
    if child not in reset_tables
]

print(f"ALTER TABLE blocks found: {alter_blocks_count}")
print(f"Total FK: {len(fks)}")

print("\nFK relationships:")
for child, columns, parent in fks:
    print(f"  {child} ({columns}) -> {parent}")

print("\nFK parent outside reset:")
print(fk_parent_outside)

print("\nFK child outside reset:")
print(fk_child_outside)

if (
    len(fks) > 1
    and not fk_parent_outside
    and not fk_child_outside
):
    print("\nPASS: ALL FK TABLES ARE INCLUDED IN RESET SCOPE")
else:
    print("\nREVIEW REQUIRED")

print("=" * 70)