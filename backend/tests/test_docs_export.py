"""The generated data model documentation must cover every table and column."""

from app.docs_export import TABLES, api_markdown, datamodel_markdown, describe_column
from app.models import Base


def test_every_table_has_a_description():
    missing = {t.name for t in Base.metadata.sorted_tables} - set(TABLES)
    assert not missing, f"Beschreibung fehlt in app/docs_export.py TABLES: {missing}"


def test_every_column_has_a_description():
    missing = [
        f"{t.name}.{c.name}"
        for t in Base.metadata.sorted_tables
        for c in t.columns
        if not describe_column(t, c)
    ]
    assert not missing, f"Beschreibung fehlt in app/docs_export.py COLUMNS: {missing}"


def test_exports_render():
    assert "### `contract`" in datamodel_markdown()
    assert "/api/contracts" in api_markdown()
