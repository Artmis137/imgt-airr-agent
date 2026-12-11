"""Génère un petit fichier AIRR SYNTHÉTIQUE (pour tester sans données réelles).

Les valeurs sont aléatoires : elles servent uniquement à valider le pipeline.
Usage : uv run python scripts/make_sample_data.py --n 2000
"""

import argparse
import csv
import random
from pathlib import Path

V_GENES = [
    "IGHV1-69",
    "IGHV3-23",
    "IGHV4-34",
    "IGHV1-2",
    "IGHV3-30",
    "IGHV4-59",
    "IGHV5-51",
    "IGHV3-33",
    "IGHV1-18",
    "IGHV3-7",
]
D_GENES = ["IGHD3-10", "IGHD3-22", "IGHD2-2", "IGHD6-19", "IGHD1-26"]
J_GENES = ["IGHJ4", "IGHJ6", "IGHJ3", "IGHJ5", "IGHJ2"]
AA = "ACDEFGHIKLMNPQRSTVWY"
COLUMNS = [
    "sequence_id",
    "sequence",
    "rev_comp",
    "productive",
    "v_call",
    "d_call",
    "j_call",
    "sequence_alignment",
    "germline_alignment",
    "junction",
    "junction_aa",
    "junction_length",
    "cdr3_aa",
    "v_identity",
    "stop_codon",
    "vj_in_frame",
    "locus",
    "duplicate_count",
]


def row(i: int, rng: random.Random) -> dict:
    v = f"{rng.choices(V_GENES, weights=[9, 14, 6, 7, 10, 5, 4, 8, 6, 7])[0]}*0{rng.randint(1, 3)}"
    productive = rng.random() < 0.85
    cdr3_len = max(5, int(rng.gauss(15, 3)))
    cdr3 = "".join(rng.choice(AA) for _ in range(cdr3_len))
    junction_aa = "C" + cdr3 + "W"
    stop = (not productive) and rng.random() < 0.5
    nt = "".join(rng.choice("ACGT") for _ in range(len(junction_aa) * 3))
    return {
        "sequence_id": f"seq_{i:05d}",
        "sequence": "".join(rng.choice("ACGT") for _ in range(360)),
        "rev_comp": "F",
        "productive": "T" if productive else "F",
        "v_call": v,
        "d_call": f"{rng.choice(D_GENES)}*01",
        "j_call": f"{rng.choice(J_GENES)}*0{rng.randint(1, 2)}",
        "sequence_alignment": "",
        "germline_alignment": "",
        "junction": nt,
        "junction_aa": junction_aa,
        "junction_length": len(nt),
        "cdr3_aa": cdr3,
        "v_identity": round(rng.uniform(85, 100), 2),
        "stop_codon": "T" if stop else "F",
        "vj_in_frame": "T" if productive or rng.random() < 0.5 else "F",
        "locus": "IGH",
        "duplicate_count": rng.randint(1, 50),
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=2000)
    p.add_argument("--out", type=Path, default=Path("data/raw/sample_airr_synthetic.tsv"))
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    rng = random.Random(a.seed)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, delimiter="\t")
        w.writeheader()
        for i in range(a.n):
            w.writerow(row(i, rng))
    print(f"{a.n} lignes synthétiques écrites dans {a.out}")


if __name__ == "__main__":
    main()
