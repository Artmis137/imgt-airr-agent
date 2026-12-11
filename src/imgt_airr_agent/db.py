"""Couche données : ingestion des fichiers AIRR (.tsv) dans DuckDB et requêtes en lecture seule."""

import argparse
from pathlib import Path

import duckdb
import pandas as pd
import sqlglot
from sqlglot import exp

from .config import settings

TABLE = "airr"


def ingest(tsv_files: list[Path], db_path: Path = settings.db_path) -> int:
    """Charge un ou plusieurs fichiers AIRR dans la table `airr` (remplace la table existante)."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    files = [str(f) for f in tsv_files]
    with duckdb.connect(str(db_path)) as con:
        con.execute(
            f"CREATE OR REPLACE TABLE {TABLE} AS "
            "SELECT * FROM read_csv(?, delim='\t', header=true, auto_detect=true, "
            "union_by_name=true, filename=true)",
            [files],
        )
        # IMGT écrit les booléens en T/F : on les convertit en vrais booléens.
        for col in ("productive", "rev_comp", "vj_in_frame", "stop_codon", "v_frameshift"):
            cols = [r[0] for r in con.execute(f"DESCRIBE {TABLE}").fetchall()]
            if col in cols:
                con.execute(
                    f"ALTER TABLE {TABLE} ALTER {col} TYPE BOOLEAN USING "
                    f"CASE WHEN CAST({col} AS VARCHAR) IN ('T','TRUE','true','True','1') THEN TRUE "
                    f"WHEN CAST({col} AS VARCHAR) IN ('F','FALSE','false','False','0') THEN FALSE "
                    "ELSE NULL END"
                )
        # Colonnes dérivées : gène sans allèle (1re assignation) et famille, pour des filtres simples.
        cols = [r[0] for r in con.execute(f"DESCRIBE {TABLE}").fetchall()]
        for seg in ("v", "d", "j"):
            if f"{seg}_call" in cols:
                con.execute(
                    f"ALTER TABLE {TABLE} ADD COLUMN {seg}_gene VARCHAR; "
                    f"UPDATE {TABLE} SET {seg}_gene = NULLIF(regexp_extract("
                    f"CAST({seg}_call AS VARCHAR), '(IG[HKL]|TR[ABGD])[VDJ][^*,\\s]*'), '')"
                )
        if "v_call" in cols:
            con.execute(
                f"ALTER TABLE {TABLE} ADD COLUMN v_family VARCHAR; "
                f"UPDATE {TABLE} SET v_family = split_part(v_gene, '-', 1)"
            )
        return con.execute(f"SELECT COUNT(*) FROM {TABLE}").fetchone()[0]


def get_schema(db_path: Path = settings.db_path) -> list[dict]:
    """Retourne les colonnes de la table `airr` avec leur type."""
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(f"DESCRIBE {TABLE}").fetchall()
    return [{"column": r[0], "type": r[1]} for r in rows]


def check_read_only(sql: str) -> None:
    """Refuse toute requête qui n'est pas une lecture (SELECT / WITH ... SELECT)."""
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except sqlglot.errors.ParseError as e:
        raise ValueError(f"Requête SQL invalide : {e}") from e
    if len(statements) != 1 or statements[0] is None:
        raise ValueError("Une seule requête SELECT est autorisée.")
    if not isinstance(statements[0], (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise ValueError("Seules les requêtes SELECT sont autorisées (lecture seule).")


def run_query(sql: str, db_path: Path = settings.db_path) -> pd.DataFrame:
    """Exécute une requête SELECT sur une connexion DuckDB ouverte en lecture seule."""
    check_read_only(sql)
    with duckdb.connect(str(db_path), read_only=True) as con:
        return con.execute(sql).fetchdf()


def cli() -> None:
    parser = argparse.ArgumentParser(description="Charge des fichiers AIRR (.tsv) dans DuckDB.")
    parser.add_argument("files", nargs="+", type=Path, help="Fichiers AIRR .tsv (IMGT/HighV-QUEST)")
    args = parser.parse_args()
    n = ingest(args.files)
    print(f"{n} réarrangements chargés dans {settings.db_path} (table '{TABLE}').")
