"""RAG documentaire : indexe le dictionnaire des champs AIRR et les notes IMGT dans ChromaDB."""

import argparse
import urllib.request
from pathlib import Path

import chromadb
import yaml
from chromadb import Documents, EmbeddingFunction, Embeddings
from fastembed import TextEmbedding

from .config import settings

SCHEMA_URL = (
    "https://raw.githubusercontent.com/airr-community/airr-standards/master/specs/airr-schema-openapi3.yaml"
)
COLLECTION = "airr_docs"


class FastEmbedFunction(EmbeddingFunction):
    """Embeddings locaux légers (ONNX, sans PyTorch) via fastembed."""

    def __init__(self, model_name: str = settings.embed_model):
        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name)

    def __call__(self, input: Documents) -> Embeddings:
        return [vec.tolist() for vec in self._model.embed(list(input))]

    @staticmethod
    def name() -> str:
        return "fastembed"

    def get_config(self) -> dict:
        return {"model_name": self.model_name}

    @staticmethod
    def build_from_config(config: dict) -> "FastEmbedFunction":
        return FastEmbedFunction(config["model_name"])


def download_schema(dest: Path) -> Path:
    """Télécharge la spécification officielle AIRR (airr-standards) si elle est absente."""
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(SCHEMA_URL, dest)
    return dest


def schema_chunks(schema_file: Path) -> list[tuple[str, str, dict]]:
    """Un chunk par champ du schéma Rearrangement : (id, texte, métadonnées)."""
    spec = yaml.safe_load(schema_file.read_text(encoding="utf-8"))
    props = spec["Rearrangement"]["properties"]
    required = set(spec["Rearrangement"].get("required", []))
    chunks = []
    for field, info in props.items():
        desc = " ".join(str(info.get("description", "")).split())
        parts = [
            f"AIRR Rearrangement field `{field}`",
            f"type: {info.get('type', 'unknown')}",
            "required: yes" if field in required else "required: no",
        ]
        if info.get("title"):
            parts.append(f"title: {info['title']}")
        parts.append(f"description: {desc}")
        if "example" in info:
            parts.append(f"example: {info['example']}")
        chunks.append((f"field:{field}", " | ".join(parts), {"source": "airr-schema", "field": field}))
    return chunks


def markdown_chunks(docs_dir: Path) -> list[tuple[str, str, dict]]:
    """Découpe les notes Markdown (docs/*.md) par section de niveau 2."""
    chunks = []
    for md in sorted(docs_dir.glob("*.md")):
        sections = md.read_text(encoding="utf-8").split("\n## ")
        for i, sec in enumerate(sections):
            text = sec.strip()
            if text:
                chunks.append((f"{md.stem}:{i}", text, {"source": md.name}))
    return chunks


def get_collection():
    client = chromadb.PersistentClient(path=str(settings.chroma_path))
    return client.get_or_create_collection(COLLECTION, embedding_function=FastEmbedFunction())


def build_index() -> int:
    schema_file = download_schema(settings.docs_dir / "airr-schema-openapi3.yaml")
    chunks = schema_chunks(schema_file) + markdown_chunks(settings.docs_dir)
    client = chromadb.PersistentClient(path=str(settings.chroma_path))
    try:
        client.delete_collection(COLLECTION)
    except Exception:
        pass
    col = client.create_collection(COLLECTION, embedding_function=FastEmbedFunction())
    col.add(
        ids=[c[0] for c in chunks],
        documents=[c[1] for c in chunks],
        metadatas=[c[2] for c in chunks],
    )
    return len(chunks)


def search_docs(query: str, k: int = 5) -> list[dict]:
    res = get_collection().query(query_texts=[query], n_results=k)
    return [
        {"source": m.get("source"), "text": d}
        for d, m in zip(res["documents"][0], res["metadatas"][0], strict=True)
    ]


def cli() -> None:
    parser = argparse.ArgumentParser(description="Construit l'index RAG (schéma AIRR + docs).")
    parser.parse_args()
    n = build_index()
    print(f"{n} chunks indexés dans {settings.chroma_path}.")
