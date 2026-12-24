"""Suggest a hand label for a new message type; never changes the table or catalog."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from scripts.track_b.parser import message_signature, tokenize

KNOWN_TYPES = Path(__file__).with_name("known_types.csv")
OLLAMA_URL = "http://127.0.0.1:11434/api/embed"
EMBEDDING_MODEL = "nomic-embed-text:latest"


def _terms(text: str) -> list[str]:
    terms = []
    for token in tokenize(text):
        if token.kind == "NUMBER" or token.text.upper() == "NUM":
            terms.append("<n>")
        elif token.kind == "WORD":
            terms.append(token.text.lower())
    return terms


def bm25_scores(query: str, documents: list[str]) -> np.ndarray:
    """Score one message against known types using BM25 (k1=1.5, b=0.75)."""
    tokenized = [_terms(document) for document in documents]
    query_terms = _terms(query)
    if not tokenized or not query_terms:
        raise ValueError("Query and known message types must contain words")
    vocabulary = {term for document in tokenized for term in document}
    count = len(tokenized)
    average_length = sum(map(len, tokenized)) / count
    scores = np.zeros(count, dtype=float)
    for term in set(query_terms):
        df = sum(term in document for document in tokenized)
        inverse_frequency = np.log(1 + (count - df + 0.5) / (df + 0.5))
        for i, document in enumerate(tokenized):
            frequency = document.count(term)
            if frequency:
                scores[i] += inverse_frequency * (
                    frequency * 2.5
                    / (
                        frequency
                        + 1.5
                        * (1 - 0.75 + 0.75 * len(document) / average_length)
                    )
                )
    return scores


def ollama_embeddings(texts: list[str]) -> np.ndarray:
    """Call only the local Ollama HTTP endpoint."""
    payload = json.dumps(
        {"model": EMBEDDING_MODEL, "input": texts, "keep_alive": "5m"}
    ).encode("utf-8")
    request = urllib.request.Request(
        OLLAMA_URL, payload, {"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.load(response)
    except OSError as error:
        raise RuntimeError(
            f"Cannot reach local Ollama at {OLLAMA_URL}; start Ollama and verify "
            f"{EMBEDDING_MODEL!r} is installed: {error}"
        ) from error
    vectors = np.asarray(result.get("embeddings"), dtype=float)
    if vectors.ndim != 2 or vectors.shape[0] != len(texts):
        raise RuntimeError("Ollama returned an unexpected embedding matrix")
    return vectors


def _cosine_to(query: np.ndarray, documents: np.ndarray) -> np.ndarray:
    query_norm = np.linalg.norm(query)
    document_norms = np.linalg.norm(documents, axis=1)
    if query_norm == 0 or np.any(document_norms == 0):
        raise ValueError("Ollama returned a zero-length embedding")
    return documents @ query / (document_norms * query_norm)


def load_known_types() -> list[dict[str, str]]:
    import pandas as pd

    frame = pd.read_csv(KNOWN_TYPES).fillna("")
    required = {"message_type", "hand_label", "template_no"}
    if not required.issubset(frame.columns) or frame["message_type"].duplicated().any():
        raise ValueError("known_types.csv is missing fields or has duplicate types")
    return frame.to_dict("records")


def leave_one_type_out(
    known: list[dict[str, str]], vectors: np.ndarray
) -> dict[str, int | float]:
    """Test nearest-label suggestions with each known type held out in turn."""
    types = [row["message_type"] for row in known]
    labels = [row["hand_label"] for row in known]
    bm25_right = embedding_right = 0
    for held_out, candidate in enumerate(types):
        other = [i for i in range(len(types)) if i != held_out]
        bm_scores = bm25_scores(candidate, [types[i] for i in other])
        bm_nearest = other[int(np.argmax(bm_scores))]
        em_scores = _cosine_to(vectors[held_out], vectors[other])
        em_nearest = other[int(np.argmax(em_scores))]
        bm25_right += labels[bm_nearest] == labels[held_out]
        embedding_right += labels[em_nearest] == labels[held_out]
    return {
        "types": len(known),
        "bm25_correct": int(bm25_right),
        "bm25_accuracy": bm25_right / len(known),
        "embedding_correct": int(embedding_right),
        "embedding_accuracy": embedding_right / len(known),
    }


def suggest(source: str, message: str) -> dict[str, object]:
    known = load_known_types()
    query = message_signature(source, message)
    if any(row["message_type"] == query for row in known):
        raise ValueError("This message type is already known; only new types are suggested")
    types = [row["message_type"] for row in known]
    bm_scores = bm25_scores(query, types)
    vectors = ollama_embeddings([query, *types])
    embedding_scores = _cosine_to(vectors[0], vectors[1:])
    bm_index = int(np.argmax(bm_scores))
    embedding_index = int(np.argmax(embedding_scores))
    return {
        "query": query,
        "bm25": {
            "closest_type": types[bm_index],
            "label": known[bm_index]["hand_label"],
            "score": float(bm_scores[bm_index]),
        },
        "embedding": {
            "closest_type": types[embedding_index],
            "label": known[embedding_index]["hand_label"],
            "cosine": float(embedding_scores[embedding_index]),
        },
        "note": "Suggestions only; confirm the label manually. Nothing was written.",
    }


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", help="source token, e.g. source_file")
    cli.add_argument("--message", help="message text without the trailing location")
    cli.add_argument(
        "--leave-one-out",
        action="store_true",
        help="evaluate each known type against the other types",
    )
    args = cli.parse_args()
    try:
        known = load_known_types()
        if args.leave_one_out:
            vectors = ollama_embeddings([row["message_type"] for row in known])
            print(json.dumps(leave_one_type_out(known, vectors), indent=2))
            return 0
        if not args.source or not args.message:
            cli.error("--source and --message are required unless --leave-one-out is used")
        print(json.dumps(suggest(args.source, args.message), indent=2))
        return 0
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Label suggestion failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
