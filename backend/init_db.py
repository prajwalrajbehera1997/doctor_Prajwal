"""Create the schema on an empty database. Safe to run on every deploy:
it does nothing when the `roles` table already exists."""
from pathlib import Path

from sqlalchemy import inspect

from app.database import engine

SCHEMA = Path(__file__).parent / "schema" / "clinic_management.sql"


def split_statements(sql):
    stmts, buf, quote = [], [], None
    for line in sql.splitlines():
        if quote is None and line.strip().startswith("--"):
            continue
        for ch in line:
            if quote:
                if ch == quote:
                    quote = None
            elif ch in ("'", '"', "`"):
                quote = ch
            elif ch == ";":
                stmts.append("".join(buf).strip())
                buf = []
                continue
            buf.append(ch)
        buf.append("\n")
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    return [s for s in stmts if s]


def main():
    if inspect(engine).has_table("roles"):
        print("Schema already present; skipping.")
        return
    statements = split_statements(SCHEMA.read_text(encoding="utf-8"))
    with engine.begin() as conn:
        for stmt in statements:
            if stmt.upper().startswith(("CREATE DATABASE", "USE ")):
                continue
            conn.exec_driver_sql(stmt.replace("%", "%%"))
    print(f"Schema created ({len(statements)} statements).")


if __name__ == "__main__":
    main()
