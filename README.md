# Agent IA IMGT / AIRR

Agent IA hybride pour interroger en langage naturel des résultats **IMGT/V-QUEST ou HighV-QUEST au format AIRR** (.tsv).

Un RAG vectoriel pur casserait la structure tabulaire et fausserait les comptages. L'agent combine donc :

| Outil | Rôle | Techno |
|---|---|---|
| `query_airr_db` | Statistiques exactes (comptages, fréquences, moyennes) en SQL **lecture seule** | DuckDB + garde-fou `sqlglot` |
| `get_airr_schema` | Colonnes et types de la table `airr` | DuckDB |
| `search_airr_docs` | Définitions officielles des champs AIRR et conventions IMGT | ChromaDB + fastembed (`bge-small-en-v1.5`) |

L'orchestration est une boucle de **tool calling** (API compatible OpenAI : Mistral, OpenAI ou Ollama en local), avec auto-correction quand une requête SQL échoue.

```
Utilisateur → Streamlit → LLM (routeur)
                           ├─ search_airr_docs → ChromaDB (schéma AIRR + notes IMGT)
                           ├─ get_airr_schema  → DuckDB
                           └─ query_airr_db    → DuckDB (lecture seule) → chiffres exacts
                         ← réponse synthétique + requête SQL + tableau
```

## Installation

```bash
uv sync
cp .env.example .env   # puis renseigner LLM_API_KEY et LLM_MODEL
```

## Utilisation

```bash
# 1. Données : un vrai export IMGT AIRR, ou un jeu synthétique pour tester
uv run python scripts/make_sample_data.py --n 2000
uv run airr-ingest data/raw/*.tsv

# 2. Index documentaire (télécharge le schéma officiel airr-standards)
uv run airr-index

# 3. Question en ligne de commande, ou interface web
uv run airr-ask "Quelle est la fréquence de IGHV1-69 parmi les séquences productives ?"
uv run streamlit run app.py
```

## Tests

```bash
uv run pytest -q
uv run ruff check .
```

## Garde-fous

- Base DuckDB ouverte en `read_only=True` et requêtes filtrées par `sqlglot` : seul un `SELECT` unique passe.
- Résultats tronqués à 20 lignes avant d'être renvoyés au LLM.
- Le prompt système interdit d'inventer un chiffre et impose de préciser le dénominateur des fréquences.

## Limites et suite

- Le jeu `sample_airr_synthetic.tsv` est **aléatoire** : il ne sert qu'à valider le pipeline.
- Pistes : graphiques (distribution des longueurs de CDR3, usage des gènes V), analyse de clonotypes, évaluation de l'agent sur un jeu de questions avec réponses de référence.
