*Projet personnel, non affilié à IMGT®. IMGT/V-QUEST et IMGT/HighV-QUEST sont des outils d'IMGT®, the international ImMunoGeneTics information system.*

# imgt-airr-agent

Agent IA hybride qui répond **en langage naturel** à des questions sur des résultats **IMGT/V-QUEST ou IMGT/HighV-QUEST exportés au format AIRR** (fichiers `.tsv`, une ligne par réarrangement).

Il combine deux approches :

- du **Text-to-SQL sur DuckDB** et des **outils déterministes** pour les chiffres exacts (comptages, fréquences, classements) ;
- un **RAG documentaire** pour les définitions (dictionnaire officiel AIRR, conventions IMGT).

> **Pourquoi pas un RAG vectoriel pur ?** Découper un tableau en morceaux de texte casse sa structure et fausse les comptages, les fréquences et les filtres. Les chiffres doivent venir d'une base de données, pas du modèle de langage.

## Exemple

```text
$ uv run airr-ask "Quelle est la fréquence de IGHV1-69 parmi les séquences productives ?"

Outil appelé : gene_usage(segment="v", gene="IGHV1-69", productive_only=true)

IGHV1-69 représente 11,80 % des séquences productives (202 sur 1 712).
Sources : outil gene_usage (table airr, filtre productive).
```

<!-- Captures d'écran de l'interface Streamlit : à ajouter dans docs/img/ -->
<!-- ![Interface Streamlit](docs/img/streamlit_question.png) -->

## Architecture

```mermaid
flowchart LR
    U([Utilisateur]) --> UI[CLI / Streamlit]
    UI --> A[Agent<br/>boucle de tool calling]
    A <--> L[LLM<br/>API compatible OpenAI<br/>Ollama · Mistral · OpenAI]
    A --> T1[gene_usage<br/>outil déterministe]
    A --> T2[get_airr_schema]
    A --> T3[query_airr_db<br/>SQL lecture seule]
    A --> T4[search_airr_docs]
    T3 --> G[Garde-fou sqlglot]
    T1 --> D[(DuckDB<br/>table airr)]
    T2 --> D
    G --> D
    T4 --> E[fastembed<br/>bge-small-en-v1.5]
    E --> C[(ChromaDB<br/>schéma AIRR + notes IMGT)]
```

| Outil | Rôle | Technologie |
|---|---|---|
| `gene_usage` | Fréquences et classements de gènes, numérateur et dénominateur sur la **même population**. Prioritaire. | Requête DuckDB écrite dans le code |
| `get_airr_schema` | Colonnes et types de la table `airr` | DuckDB |
| `query_airr_db` | Toute autre statistique, en SQL **lecture seule** | DuckDB + `sqlglot` |
| `search_airr_docs` | Définitions officielles des champs AIRR et conventions IMGT | ChromaDB + fastembed |

La boucle d'agent fait au plus 8 tours, avec `temperature=0`. Les erreurs d'outil sont renvoyées au LLM pour qu'il corrige sa requête.

## Stack

Python 3.12 · [uv](https://docs.astral.sh/uv/) · DuckDB · sqlglot · pandas · ChromaDB · fastembed (ONNX, sans PyTorch) · SDK `openai` (mode compatible) · Streamlit · pytest · ruff

LLM utilisé pendant le développement : **`qwen2.5:7b` en local avec Ollama**.

## Installation

```bash
uv sync
cp .env.example .env    # choisir un fournisseur (Ollama, Mistral ou OpenAI)
```

Pour Ollama en local :

```bash
ollama pull qwen2.5:7b
```

```env
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen2.5:7b
```

## Lancer avec Docker

```bash
docker compose build
docker compose up -d
docker compose exec ollama ollama pull qwen2.5:7b   # une seule fois (~4,7 Go)
```

Puis ouvrir http://localhost:8501. Les données de démonstration et l'index documentaire sont construits au moment du build : le conteneur démarre directement sur l'interface. Le modèle Ollama est conservé dans un volume Docker.

Image Docker Hub : `mnimaga02426/imgt-airr-agent`

## Utilisation

```bash
# 1. Données : un vrai export AIRR d'IMGT dans data/raw/, ou un jeu synthétique pour tester
uv run python scripts/make_sample_data.py --n 2000
uv run airr-ingest data/raw/*.tsv

# 2. Index documentaire (télécharge le schéma officiel airr-standards)
uv run airr-index

# 3. Question en ligne de commande, ou interface web
uv run airr-ask "Quel est le top 5 des gènes V parmi les séquences productives ?"
uv run streamlit run app.py
```

À l'ingestion :

- les booléens IMGT `T`/`F` deviennent de vrais `BOOLEAN` (`productive`, `vj_in_frame`, `stop_codon`…) ;
- des colonnes dérivées sont ajoutées : `v_gene`, `d_gene`, `j_gene` (gène sans allèle, première assignation) et `v_family` (par exemple `IGHV1`).

## Garde-fous

- **Lecture seule** : connexion DuckDB en `read_only=True`, et `sqlglot` n'accepte qu'**un seul** `SELECT` (ou `UNION`). `DROP`, `DELETE`, `INSERT` et les requêtes multiples sont refusés.
- **Pas d'accès aux fichiers** : `enable_external_access=False` bloque `read_csv('/etc/passwd')` ou `read_text('.env')`, qui passeraient sinon le contrôle (ce sont des `SELECT`).
- **Volume limité** : au plus 21 lignes sont ramenées en mémoire et 20 sont renvoyées au LLM.
- **Pas de calcul par le LLM** : le prompt impose de calculer pourcentages et moyennes en SQL et de ne jamais inventer un chiffre.
- **Arguments robustes** : les arguments mal formés des petits modèles (JSON invalide, paramètres imbriqués) sont corrigés ou renvoyés au LLM.

## Leçons tirées du développement

Avec un petit modèle, le Text-to-SQL produit des **erreurs silencieuses** : la réponse a l'air juste, mais le chiffre est faux.

| Problème observé | Cause | Correction |
|---|---|---|
| « 11,78 % » au lieu de 11,80 % | Le LLM faisait la division de tête | Tous les calculs en SQL |
| « 0,00 % » | `LIKE 'IGHV1-69*'` sans `%` | Colonnes dérivées `v_gene` / `v_family`, pas de `LIKE` sur `v_call` |
| « 13,79 % » | Numérateur sur toutes les séquences (236), dénominateur sur les productives (1 712) | Outil déterministe `gene_usage` |
| Repli sur le SQL libre | Arguments imbriqués : `"gene": {"productive_only": true}` | Assainissement des arguments dans `_run_tool` |
| Lecture possible de fichiers du disque | Un `SELECT` DuckDB peut lire des fichiers | `enable_external_access=False` + test |

**Conclusion** : des outils déterministes pour les calculs fréquents, le SQL libre en secours, des garde-fous et des tests.

## Tests

```bash
uv run pytest -q        # 12 tests
uv run ruff check .
```

Les tests couvrent la conversion des booléens, les colonnes dérivées, le refus des écritures, le blocage de l'accès aux fichiers, la limite de lignes et la cohérence numérateur / dénominateur de `gene_usage`.

## Données

Le jeu `sample_airr_synthetic.tsv` est **synthétique et aléatoire** (graine 42) : il sert uniquement à valider le pipeline. Aucune donnée de patient n'est utilisée dans ce dépôt. Pour de vraies analyses, placer un export AIRR d'IMGT/HighV-QUEST dans `data/raw/`.

## Suite prévue

- [ ] Graphiques Streamlit : usage des gènes V et J, familles V, distribution des longueurs de CDR3, productives / non productives.
- [ ] Jeu d'évaluation (`eval/questions.yaml` + `scripts/evaluate.py`) : questions avec réponses de référence calculées en SQL, pour comparer `qwen2.5:7b`, `qwen2.5:14b` et une API.
- [ ] Nouveaux outils déterministes : statistiques de CDR3, comptage de clonotypes, marqueurs d'intérêt clinique (par exemple IGHV4-34, motifs FR1, charge du CDR3).
- [ ] Citer l'outil réellement utilisé dans la ligne « Sources ».

## Auteur

Mamadou NIMAGA, Master 1 Machine Learning pour la Science des Données, Université Paris Cité
[mamadou-nimaga.tech](https://mamadou-nimaga.tech) · [GitHub](https://github.com/artmis137)
