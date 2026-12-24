"""BM25 vs local embeddings vs simple rules for GROUPING the 29 message types.
Hand labels are the team's own judgement, not ground truth. Nothing here extracts values."""
import json
import urllib.request

from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics import adjusted_rand_score
from sklearn.metrics.pairwise import cosine_similarity

from common import *
from p_a_peg_ast import PegAst


def bm25(documents, k1=1.5, b=0.75):
    vocabulary = sorted({w for d in documents for w in d})
    tf = np.array([[d.count(w) for w in vocabulary] for d in documents], float)
    df, length = (tf > 0).sum(axis=0), tf.sum(axis=1, keepdims=True)
    idf = np.log(1 + (len(documents) - df + 0.5) / (df + 0.5))
    return idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / length.mean()))


def embed(texts):
    body = json.dumps({"model": "nomic-embed-text:latest", "input": texts}).encode()
    request = urllib.request.Request("http://127.0.0.1:11434/api/embed", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return np.array(json.load(response)["embeddings"])


def type_words(message_type):
    return [w.lower() for w in message_type.replace("_", " ").split() if w.isalpha() and len(w) > 1]


if __name__ == "__main__":
    templates = pd.read_csv(r"C:\Users\PC\Downloads\log_templates.csv")["template"]
    labels = pd.read_csv(ROOT / "outputs" / "hand_labels.csv").sort_values("template_no")["label"].to_numpy()
    table = to_table(PegAst().fit(raw_lines()).parse(raw_lines()))
    level = {}
    for source, message, lev in zip(table["source"], table["message"], table["level"]):
        text = " ".join("NUM" if t.lstrip("-").replace(".", "", 1).isdigit() else t for t in f"{source} {message}".split())
        level.setdefault(text.rstrip("."), lev)
    levels = [level.get(t.rstrip(".")) for t in templates]
    print("templates without a matching level:", sum(x is None for x in levels))
    docs = [type_words(t.replace("NUM", " ").replace("-", " ").replace(".", " ").replace(",", " ").replace(":", " ")) for t in templates]
    texts = [" ".join(d) for d in docs]
    sets = {"BM25 + SVD(10)": TruncatedSVD(10, random_state=42).fit_transform(bm25(docs)), "BM25 (no SVD)": bm25(docs),
            "nomic-embed-text": embed(texts), "nomic-embed-text + 'clustering:' prefix": embed(["clustering: " + t for t in texts])}
    majority = max((labels == x).mean() for x in set(labels))
    rows = []
    for name, x in sets.items():
        ari = {k: [adjusted_rand_score(labels, KMeans(k, n_init=10, random_state=s).fit_predict(x)) for s in range(20)] for k in (4, 9)}
        near = cosine_similarity(x)
        np.fill_diagonal(near, -9)
        rows.append({"method": name, "ari_k4_mean": np.mean(ari[4]), "ari_k4_sd": np.std(ari[4]), "ari_k9_mean": np.mean(ari[9]),
                     "ari_k9_sd": np.std(ari[9]), "nearest_type_has_same_label": (labels[near.argmax(axis=1)] == labels).mean()})
    source = [t.split()[0] for t in templates]
    rows.append({"method": "simple rule: group = log level", "ari_k4_mean": adjusted_rand_score(labels, levels)})
    rows.append({"method": "simple rule: group = level + source", "ari_k9_mean": adjusted_rand_score(labels, [f"{a}{b}" for a, b in zip(levels, source)])})
    rows.append({"method": "always guess the commonest label", "nearest_type_has_same_label": majority})
    out = pd.DataFrame(rows).round(3)
    out.to_csv(WORK / "results_grouping.csv", index=False)
    print(out.to_string(index=False))
