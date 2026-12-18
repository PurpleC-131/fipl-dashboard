"""Trains the permit-type suggestion model and saves it with its test results.

Run after build_dataset:  python -m scripts.train_type_model

Test set: a fixed 25% of the hand-labelled gas-turbine examples (and of real FIPL permits once
there are 50 or more). Public data (general and power sector) is only ever used for training,
because its labels come from rules; testing on it would just measure how well the model copies
the rules.
"""
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import joblib
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

DATA = Path("data/train.csv")
MODEL_DIR = Path("models")
WEIGHTS = {"starter": 3.0, "fipl": 5.0, "power": 3.0, "public": 1.0}   # real FIPL permits count most


def build_pipeline() -> Pipeline:
    features = FeatureUnion([
        # Whole words and word pairs: "fuel gas", "rack out"
        ("words", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=1, stop_words="english")),
        # Letter fragments: copes with typos and plant shorthand ("weldg", "isol", "exc")
        ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2)),
    ])
    clf = LogisticRegression(max_iter=3000, C=4.0, class_weight="balanced")
    return Pipeline([("features", features), ("clf", clf)])


def main():
    with DATA.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    src = lambda r: r["source"].split(":")[0]

    labelled_by_hand = [r for r in rows if src(r) == "starter"]
    fipl = [r for r in rows if src(r) == "fipl"]
    public = [r for r in rows if src(r) in ("public", "power")]

    hand_train, hand_test = train_test_split(
        labelled_by_hand, test_size=0.25, random_state=42, stratify=[r["type"] for r in labelled_by_hand])
    fipl_train, fipl_test = fipl, []
    if len(fipl) >= 50:
        fipl_train, fipl_test = train_test_split(fipl, test_size=0.25, random_state=42)

    train = hand_train + fipl_train + public
    test = hand_test + fipl_test

    model = build_pipeline()
    model.fit([r["text"] for r in train], [r["type"] for r in train],
              clf__sample_weight=[WEIGHTS[src(r)] for r in train])

    y_true = [r["type"] for r in test]
    y_pred = list(model.predict([r["text"] for r in test]))
    labels = sorted(set(y_true) | set(y_pred))
    report = classification_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0)

    MODEL_DIR.mkdir(exist_ok=True)
    joblib.dump(model, MODEL_DIR / "type_model.joblib")
    meta = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sklearn": sklearn.__version__,
        "train_rows": len(train),
        "test_rows": len(test),
        "train_by_source": dict(Counter(src(r) for r in train)),
        "test_by_source": dict(Counter(src(r) for r in test)),
        "accuracy": round(accuracy_score(y_true, y_pred), 3),
        "macro_f1": round(f1_score(y_true, y_pred, average="macro", zero_division=0), 3),
        "per_type": {k: {"precision": round(v["precision"], 3), "recall": round(v["recall"], 3),
                         "support": int(v["support"])} for k, v in report.items() if k in labels},
        "labels": labels,
        "confusion": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "mistakes": [{"text": r["text"], "true": t, "predicted": p}
                     for r, t, p in zip(test, y_true, y_pred) if t != p][:15],
    }
    (MODEL_DIR / "type_model.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"Trained on {len(train)} rows {meta['train_by_source']}")
    print(f"Tested on {len(test)} hand-labelled rows: accuracy {meta['accuracy']:.0%}, macro F1 {meta['macro_f1']:.2f}")
    for code, m in meta["per_type"].items():
        print(f"  {code}: precision {m['precision']:.2f}  recall {m['recall']:.2f}  (n={m['support']})")
    print("Saved models/type_model.joblib and models/type_model.json")


if __name__ == "__main__":
    main()
