"""Interface Streamlit : chat avec l'agent AIRR, affichage des requêtes et des tableaux."""

import json

import streamlit as st

from imgt_airr_agent import db
from imgt_airr_agent.agent import ask
from imgt_airr_agent.config import settings

st.set_page_config(page_title="Agent IMGT / AIRR", page_icon="🧬", layout="wide")
st.title("🧬 Agent IA IMGT / AIRR")
st.caption(f"Modèle : {settings.llm_model} | Base : {settings.db_path.name}")

with st.sidebar:
    st.header("Données")
    try:
        schema = db.get_schema()
        n = db.run_query("SELECT COUNT(*) AS n FROM airr")["n"][0]
        st.metric("Réarrangements", f"{n:,}".replace(",", " "))
        st.dataframe(schema, hide_index=True, height=300)
    except Exception as e:
        st.error(f"Base introuvable : lance d'abord `uv run airr-ingest`.\n\n{e}")
    st.header("Exemples")
    st.markdown(
        "- Quelle est la fréquence de IGHV1-69 parmi les séquences productives ?\n"
        "- Top 10 des gènes V productifs\n"
        "- Longueur moyenne du CDR3 en acides aminés, productives vs non productives\n"
        "- Combien de séquences contiennent un codon stop ?"
    )

if "messages" not in st.session_state:
    st.session_state.messages = []

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

if question := st.chat_input("Pose ta question sur le répertoire..."):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("L'agent réfléchit..."):
            history = st.session_state.messages[:-1][-6:]
            result = ask(question, history=history)
        st.markdown(result.answer)
        for s in result.steps:
            with st.expander(f"🔧 {s.tool}"):
                if s.tool == "query_airr_db":
                    st.code(s.args.get("sql", ""), language="sql")
                    if s.dataframe is not None:
                        st.dataframe(s.dataframe, hide_index=True)
                    else:
                        st.write(s.output)
                else:
                    st.code(json.dumps(s.args, ensure_ascii=False))
                    st.text(s.output[:3000])
    st.session_state.messages.append({"role": "assistant", "content": result.answer})
