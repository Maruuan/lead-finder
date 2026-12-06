"""DECISIONS D-03: worker SQLAlchemy mappings must match the Prisma-migrated schema."""

from sqlalchemy import inspect

from tests.conftest import needs_services


@needs_services
def test_every_mapped_column_exists_with_compatible_nullability() -> None:
    from app.db import Base, engine
    from app import models, models_menes  # noqa: F401  (registers mappings)

    insp = inspect(engine())
    problems: list[str] = []
    for table in Base.metadata.sorted_tables:
        db_cols = {c["name"]: c for c in insp.get_columns(table.name)}
        if not db_cols:
            problems.append(f"table {table.name} missing in DB")
            continue
        for col in table.columns:
            if col.name not in db_cols:
                problems.append(f"{table.name}.{col.name} missing in DB")
        # DB NOT NULL columns without a DB default must be mapped, or inserts will fail.
        for name, c in db_cols.items():
            if not c["nullable"] and c.get("default") is None and name not in table.columns and not c.get("autoincrement"):
                problems.append(f"{table.name}.{name} is NOT NULL without default but unmapped")
    assert not problems, problems
