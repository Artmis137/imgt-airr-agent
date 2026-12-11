import subprocess
import sys
from pathlib import Path

import pytest

from imgt_airr_agent import db

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def db_path(tmp_path_factory) -> Path:
    tsv = tmp_path_factory.mktemp("raw") / "sample.tsv"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/make_sample_data.py"),
            "--n",
            "300",
            "--out",
            str(tsv),
        ],
        check=True,
    )
    path = tmp_path_factory.mktemp("db") / "airr.duckdb"
    assert db.ingest([tsv], path) == 300
    return path


def test_productive_is_boolean(db_path):
    types = {c["column"]: c["type"] for c in db.get_schema(db_path)}
    assert types["productive"] == "BOOLEAN"


def test_select_works(db_path):
    df = db.run_query("SELECT COUNT(*) AS n FROM airr WHERE productive", db_path)
    assert 0 < df["n"][0] <= 300


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE airr",
        "DELETE FROM airr",
        "SELECT 1; DROP TABLE airr",
        "INSERT INTO airr VALUES (1)",
    ],
)
def test_writes_are_refused(db_path, sql):
    with pytest.raises(ValueError):
        db.run_query(sql, db_path)
