"""Imprime el DDL de PostgreSQL de las tablas de `app/db.py`.

    docker compose run --rm app python -m app.ddl > db/schema.sql
"""
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.db import metadata


def main() -> None:
    dialect = postgresql.dialect()
    for table in metadata.sorted_tables:
        print(str(CreateTable(table).compile(dialect=dialect)).strip() + ";\n")


if __name__ == "__main__":
    main()
