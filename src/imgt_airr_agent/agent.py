"""Agent orchestrateur : boucle de tool calling (API compatible OpenAI) avec 4 outils."""

import argparse
import json
from dataclasses import dataclass, field

import pandas as pd
from openai import OpenAI

from . import db, rag
from .config import settings

SYSTEM_PROMPT = """Tu es un assistant d'analyse de répertoires immunitaires (IMGT, format AIRR).
Tu réponds en français, de façon concise et chiffrée.

Les données sont dans une table DuckDB nommée `airr` (une ligne = un réarrangement).
Règles :
1. Avant d'écrire une requête SQL, appelle `get_airr_schema` si tu ne connais pas encore les colonnes.
2. Si un terme biologique est ambigu (CDR3, productif, junction, allèle...), appelle `search_airr_docs`
   pour trouver la colonne et la définition officielle AIRR.
3. Pour l'usage ou la fréquence d'un gène ou d'une famille (ex. « fréquence de IGHV1-69 »,
   « top 10 des gènes V »), utilise l'outil `gene_usage` : il calcule le pourcentage sans erreur.
   Pour tout autre chiffre, appelle `query_airr_db` : n'invente jamais un nombre.
4. `productive` est un BOOLEAN (TRUE/FALSE). Pour filtrer un gène, utilise TOUJOURS les colonnes
   dérivées sans allèle : `v_gene = 'IGHV1-69'`, `j_gene = 'IGHJ4'`, ou la famille `v_family = 'IGHV1'`.
   N'utilise pas LIKE sur v_call.
5. Une fréquence se calcule par rapport au total pertinent (souvent les séquences productives) :
   précise toujours le dénominateur. Le filtre de population (ex. `WHERE productive`) doit porter
   à la fois sur le numérateur et le dénominateur. Calcule TOUS les pourcentages et moyennes directement dans
   la requête SQL (ex. ROUND(100.0 * n / total, 2)) et recopie le résultat tel quel :
   ne fais jamais de calcul toi-même.
6. Si une requête échoue, lis l'erreur, corrige la requête et réessaie.
7. Si un résultat vaut 0 ou est vide alors que ce n'est pas attendu, vérifie ton filtre avec
   `SELECT DISTINCT v_gene FROM airr LIMIT 20` (ou la colonne concernée) avant de répondre.
Donne toujours le pourcentage avec l'effectif et le total (ex. « 11,80 % (202 sur 1 712) »).
Termine par "Sources : " suivi du nom exact de l'outil utilisé (gene_usage, query_airr_db ou search_airr_docs).
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "gene_usage",
            "description": (
                "Usage des gènes : nombre, total et pourcentage, calculés sur la même population. "
                "À utiliser pour toute question de fréquence ou de classement de gènes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "segment": {
                        "type": "string",
                        "enum": ["v", "d", "j", "v_family"],
                        "description": "Type de gène (v, d, j) ou famille V (v_family)",
                    },
                    "gene": {
                        "type": "string",
                        "description": "Gène précis sans allèle, ex. IGHV1-69 (facultatif)",
                    },
                    "productive_only": {
                        "type": "boolean",
                        "description": "True = séquences productives uniquement (défaut)",
                    },
                    "top": {"type": "integer", "description": "Nombre de gènes du classement (défaut 10)"},
                },
                "required": ["segment"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_airr_schema",
            "description": "Liste les colonnes de la table `airr` et leur type DuckDB.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_airr_db",
            "description": (
                "Exécute UNE requête SQL SELECT (dialecte DuckDB, lecture seule) sur la table `airr` "
                f"et renvoie au plus {settings.max_rows} lignes."
            ),
            "parameters": {
                "type": "object",
                "properties": {"sql": {"type": "string", "description": "Requête SELECT DuckDB"}},
                "required": ["sql"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_airr_docs",
            "description": (
                "Recherche sémantique dans la documentation : dictionnaire officiel des champs AIRR "
                "et notes sur les conventions IMGT."
            ),
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Question ou terme"}},
                "required": ["query"],
            },
        },
    },
]


@dataclass
class Step:
    tool: str
    args: dict
    output: str
    dataframe: pd.DataFrame | None = None


@dataclass
class AgentResult:
    answer: str
    steps: list[Step] = field(default_factory=list)


def _run_tool(name: str, args: dict) -> Step:
    try:
        if name == "get_airr_schema":
            out = json.dumps(db.get_schema(), ensure_ascii=False)
            return Step(name, args, out)
        if name == "query_airr_db":
            # On ne ramène que max_rows + 1 lignes : la ligne en plus indique qu'il y en a d'autres.
            df = db.run_query(args["sql"], limit=settings.max_rows + 1)
            shown = df.head(settings.max_rows)
            out = shown.to_json(orient="records", force_ascii=False, default_handler=str)
            if len(df) > settings.max_rows:
                out += (
                    f"\n(Plus de {settings.max_rows} lignes : seules les {settings.max_rows} premières "
                    "sont affichées. Ajoute un GROUP BY, un filtre ou un agrégat.)"
                )
            return Step(name, args, out, shown)
        if name == "gene_usage":
            # Les petits modèles imbriquent parfois les paramètres : on les remet à plat.
            if isinstance(args.get("gene"), dict):
                args = {**args, **args["gene"]}
            gene = args.get("gene")
            df = db.gene_usage(
                segment=str(args.get("segment") or "v"),
                gene=gene if isinstance(gene, str) and gene.strip() else None,
                productive_only=str(args.get("productive_only", True)).lower() not in ("false", "0"),
                top=int(args.get("top") or 10),
            )
            out = df.to_json(orient="records", force_ascii=False)
            return Step(name, args, out, df)
        if name == "search_airr_docs":
            hits = rag.search_docs(args["query"])
            return Step(name, args, json.dumps(hits, ensure_ascii=False))
        return Step(name, args, f"Outil inconnu : {name}")
    except Exception as e:  # l'erreur est renvoyée au LLM pour qu'il se corrige
        return Step(name, args, f"ERREUR : {type(e).__name__}: {e}")


def ask(question: str, history: list[dict] | None = None, max_turns: int = 8) -> AgentResult:
    """Pose une question à l'agent. `history` = messages précédents (user/assistant)."""
    client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *(history or [])]
    messages.append({"role": "user", "content": question})
    steps: list[Step] = []

    for _ in range(max_turns):
        resp = client.chat.completions.create(
            model=settings.llm_model, messages=messages, tools=TOOLS, temperature=0
        )
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return AgentResult(msg.content or "", steps)
        messages.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [tc.model_dump() for tc in msg.tool_calls],
            }
        )
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError as e:
                # Les petits modèles produisent parfois un JSON invalide : on le signale au LLM.
                step = Step(tc.function.name, {}, f"ERREUR : arguments JSON invalides ({e}). Réessaie.")
            else:
                step = _run_tool(tc.function.name, args)
            steps.append(step)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": step.output})

    return AgentResult("Je n'ai pas pu conclure dans le nombre d'étapes autorisé.", steps)


def cli() -> None:
    import openai

    parser = argparse.ArgumentParser(description="Pose une question à l'agent AIRR.")
    parser.add_argument("question")
    args = parser.parse_args()
    try:
        res = ask(args.question)
    except openai.APIStatusError as e:
        raise SystemExit(
            f"Erreur du fournisseur LLM ({e.status_code}) : {e.message}\n"
            f"Vérifie LLM_BASE_URL, LLM_API_KEY et LLM_MODEL dans .env (actuel : {settings.llm_base_url})."
        ) from e
    except openai.APIConnectionError as e:
        raise SystemExit(f"Impossible de joindre {settings.llm_base_url} (Ollama lancé ?).") from e
    for s in res.steps:
        print(f"[outil] {s.tool} {json.dumps(s.args, ensure_ascii=False)}")
    print("\n" + res.answer)
