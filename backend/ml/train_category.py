"""Train the ticket category model and measure it honestly.

    python -m ml.generate_dataset      # (once) build the expanded synthetic set
    python -m ml.train_category

Categories: Network, VPN, Email, Software, Hardware, Access, Security, General IT (not IT-related, or too vague).
Label rules are in ml/data/LABELING.md.

How it is measured (all numbers go to ml/models/category_report.json):
  1. Group cross-validation on the training scenarios (hyper-parameters are chosen ONLY from this).
  2. Scenario hold-out: synthetic tickets about problems the model never saw in training.
  3. Challenge set: 160 tickets written by hand before training (ml/challenge_set.py). Never used for training or tuning.
Then the shipped model is re-fitted on ALL synthetic data (train + hold-out scenarios), so numbers 2 and 3 describe the
recipe, and the shipped model has simply seen more problems.

Real data: drop labelled CSVs into ml/data/external/ (columns: subject, description, category  OR  text, category) and re-run.
They are split 80/20 and reported separately as "external".
"""
from __future__ import annotations

import json
import re
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import FeatureUnion, Pipeline

from ml import lexicon

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
MODEL_PATH = HERE / "models" / "category_classifier.joblib"
REPORT_PATH = HERE / "models" / "category_report.json"
EXPANDED = HERE / "data" / "tickets_expanded.csv"
CHALLENGE = HERE / "data" / "challenge_set.csv"
EXTERNAL = HERE / "data" / "external"
REAL = HERE / "data" / "cleaned_dataset.csv"

WEAK_KEYWORDS = {
    "VPN": r"\bvpn\b", "Email": r"\b(outlook|mailbox|e-?mail sync|exchange server)\b",
    "Network": r"\b(wi-?fi|router|ethernet|dns|network switch|wireless network|lan)\b",
    "Security": r"\b(phishing|ransomware|malware|breach|virus)\b",
    "Access": r"\b(password reset|forgot (my )?password|account locked|locked out|mfa|two-factor)\b",
    "Hardware": r"\b(printer|monitor|keyboard|laptop screen|docking station|webcam|battery)\b",
    "Software": r"\b(software crash|application crash|install(ation)? (of|the) software|update failed|crashes when)\b",
}


def text_of(df: pd.DataFrame) -> pd.Series:
    return (df["subject"].fillna("").astype(str) + ". " + df["description"].fillna("").astype(str)).str.strip()


def build(C: float, char: bool) -> Pipeline:
    word = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), sublinear_tf=True, min_df=2, strip_accents="unicode")
    feats = [("word", word)]
    if char:  # character n-grams cope with typos and word forms the vocabulary never saw
        feats.append(("char", TfidfVectorizer(lowercase=True, analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=3, max_features=60000)))
    return Pipeline([("features", FeatureUnion(feats)), ("clf", LogisticRegression(max_iter=3000, C=C, class_weight="balanced"))])


def weak_real(limit_per_class: int = 30) -> pd.DataFrame:
    if not REAL.exists():
        return pd.DataFrame(columns=["text", "category"])
    df = pd.read_csv(REAL)
    df = df[df["language"] == "en"]
    rows = []
    for t in df["ticket_text"].astype(str).str.slice(0, 600):
        hits = [c for c, rx in WEAK_KEYWORDS.items() if re.search(rx, t.lower())]
        if len(hits) == 1:
            rows.append((t, hits[0]))
    out = pd.DataFrame(rows, columns=["text", "category"])
    return out.groupby("category", group_keys=False).head(limit_per_class)


def load_external() -> pd.DataFrame:
    frames = []
    for f in sorted(EXTERNAL.glob("*.csv")) if EXTERNAL.exists() else []:
        d = pd.read_csv(f)
        if {"subject", "description", "category"} <= set(d.columns):
            d = pd.DataFrame({"text": text_of(d), "category": d["category"]})
        elif {"text", "category"} <= set(d.columns):
            d = d[["text", "category"]]
        else:
            print(f"[skip] {f.name}: needs columns subject,description,category or text,category")
            continue
        frames.append(d.dropna())
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["text", "category"])


def main() -> dict:
    if not EXPANDED.exists():
        raise SystemExit("Run `python -m ml.generate_dataset` first.")
    syn = pd.read_csv(EXPANDED)
    syn["text"] = text_of(syn)
    train, test = syn[syn["split"] == "train"], syn[syn["split"] == "test"]
    challenge = pd.read_csv(CHALLENGE)
    challenge["text"] = text_of(challenge)
    weak = weak_real()
    ext = load_external()
    ext_test = pd.DataFrame(columns=["text", "category"])
    if len(ext):
        ext = ext.sample(frac=1, random_state=1)
        cut = int(len(ext) * 0.8)
        ext, ext_test = ext.iloc[:cut], ext.iloc[cut:]
    lex = pd.DataFrame(lexicon.rows(), columns=["text", "category"])  # domain vocabulary, always train-side
    extra_train = pd.concat([weak, ext, lex], ignore_index=True)
    X_train = pd.concat([train["text"], extra_train["text"]], ignore_index=True)
    y_train = pd.concat([train["category"], extra_train["category"]], ignore_index=True)
    groups = pd.concat([train["scenario_id"], pd.Series([f"extra-{i % 5}" for i in range(len(extra_train))])], ignore_index=True)

    # 1) choose hyper-parameters from group CV on training scenarios only
    grid = [(C, char) for char in (False, True) for C in (3.0, 10.0, 30.0)]
    cv = {}
    for C, char in grid:
        scores = []
        for tr, va in GroupKFold(n_splits=5).split(X_train, y_train, groups):
            m = build(C, char).fit(X_train.iloc[tr], y_train.iloc[tr])
            scores.append(accuracy_score(y_train.iloc[va], m.predict(X_train.iloc[va])))
        cv[f"C={C},char={char}"] = round(float(np.mean(scores)), 4)
        print(f"CV  C={C:<5} char={char!s:<5} accuracy={cv[f'C={C},char={char}']}")
    best = max(grid, key=lambda g: cv[f"C={g[0]},char={g[1]}"])
    print("chosen:", best)

    # 2 + 3) measure the chosen recipe on data it has not seen
    model = build(*best).fit(X_train, y_train)
    pred_test = model.predict(test["text"])
    pred_chal = model.predict(challenge["text"])
    metrics = {
        "recipe": {"C": best[0], "char_ngrams": best[1], "classes": list(model.classes_)},
        "data": {"synthetic_train": len(train), "synthetic_holdout": len(test), "challenge": len(challenge),
                 "weak_labelled_real_train": len(weak), "domain_vocabulary_rows": len(lex), "external_train": len(ext), "external_test": len(ext_test)},
        "group_cv_accuracy": cv,
        "scenario_holdout": {"accuracy": round(accuracy_score(test["category"], pred_test), 4), "macro_f1": round(f1_score(test["category"], pred_test, average="macro"), 4)},
        "challenge_raw_model": {"accuracy": round(accuracy_score(challenge["category"], pred_chal), 4), "macro_f1": round(f1_score(challenge["category"], pred_chal, average="macro"), 4)},
    }
    if len(ext_test):
        pe = model.predict(ext_test["text"])
        metrics["external_holdout"] = {"n": len(ext_test), "accuracy": round(accuracy_score(ext_test["category"], pe), 4)}
    labels = list(model.classes_)
    cm = confusion_matrix(challenge["category"], pred_chal, labels=labels)
    metrics["challenge_confusions"] = [{"true": labels[i], "predicted": labels[j], "count": int(cm[i, j])} for i in range(len(labels)) for j in range(len(labels)) if i != j and cm[i, j]]
    metrics["challenge_report"] = classification_report(challenge["category"], pred_chal, output_dict=True, zero_division=0)

    # ship: refit on all synthetic data (including the hold-out scenarios) plus extra data
    X_all = pd.concat([syn["text"], extra_train["text"]], ignore_index=True)
    y_all = pd.concat([syn["category"], extra_train["category"]], ignore_index=True)
    final = build(*best).fit(X_all, y_all)
    MODEL_PATH.parent.mkdir(exist_ok=True)
    joblib.dump(final, MODEL_PATH)

    # what the API actually does: model + security rule + low-confidence fallback
    from app.services.classifier import CategoryClassifier
    clf = CategoryClassifier(str(MODEL_PATH))
    full = [clf.predict(t)["category"] for t in challenge["text"]]
    metrics["challenge_full_classifier"] = {"accuracy": round(accuracy_score(challenge["category"], full), 4), "macro_f1": round(f1_score(challenge["category"], full, average="macro"), 4)}
    REPORT_PATH.write_text(json.dumps(metrics, indent=2))
    print(classification_report(challenge["category"], pred_chal, zero_division=0))
    print(json.dumps({k: v for k, v in metrics.items() if k not in {"challenge_report", "group_cv_accuracy"}}, indent=2))
    return metrics


if __name__ == "__main__":
    main()
