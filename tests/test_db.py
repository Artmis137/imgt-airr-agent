import subprocess
import sys
from pathlib import Path
import duckdb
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


def test_derived_gene_columns(db_path):
    df = db.run_query("SELECT v_call, v_gene, v_family, j_gene FROM airr LIMIT 5", db_path)
    for call, gene, fam in zip(df["v_call"], df["v_gene"], df["v_family"], strict=True):
        assert gene == call.split("*")[0]
        assert fam == gene.split("-")[0]
    assert df["j_gene"].str.match(r"^IGHJ\d$").all()


def test_gene_usage_same_population(db_path):
    one = db.gene_usage("v", gene="IGHV1-69", db_path=db_path)
    sql = db.run_query(
        "SELECT COUNT(*) FILTER (WHERE v_gene = 'IGHV1-69') AS n, COUNT(*) AS total "
        "FROM airr WHERE productive",
        db_path,
    )
    assert one["n"][0] == sql["n"][0]
    assert one["total"][0] == sql["total"][0]
    assert one["pct"][0] == round(100 * sql["n"][0] / sql["total"][0], 2)


def test_gene_usage_top_sums_to_total(db_path):
    top = db.gene_usage("v", top=100, db_path=db_path)
    assert top["n"].sum() == top["total"][0]

@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM read_text('/etc/hostname')",
    ],
)
def test_file_access_is_refused(db_path, sql):
    with pytest.raises(duckdb.PermissionException):
        db.run_query(sql, db_path)


def test_limit_is_applied(db_path):
    df = db.run_query("SELECT * FROM airr", db_path, limit=21)
    assert len(df) == 21