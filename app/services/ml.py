"""Permit-type suggestions from the trained model (models/type_model.joblib).

The model only suggests. A person always chooses the permit type.
If the model file is missing, suggestions are simply switched off.
"""
import json
from pathlib import Path
from typing import Optional

import joblib
import numpy as np

MODEL_PATH = Path("models/type_model.joblib")
META_PATH = Path("models/type_model.json")
MIN_CONFIDENCE = 0.55        # below this, show nothing rather than a weak guess

_cache = {"mtime": None, "model": None}


def _model():
    """Loads the model, and reloads it automatically after retraining."""
    if not MODEL_PATH.exists():
        return None
    mtime = MODEL_PATH.stat().st_mtime
    if _cache["mtime"] != mtime:
        _cache["model"], _cache["mtime"] = joblib.load(MODEL_PATH), mtime
    return _cache["model"]


def model_info() -> Optional[dict]:
    return json.loads(META_PATH.read_text(encoding="utf-8")) if META_PATH.exists() else None


def suggest_type(text: str) -> Optional[dict]:
    """Returns {code, confidence, because[...]} or None when unsure or unavailable."""
    text = (text or "").strip()
    model = _model()
    if model is None or len(text) < 8:
        return None

    probs = model.predict_proba([text])[0]
    classes = list(model.classes_)
    best = int(np.argmax(probs))
    if probs[best] < MIN_CONFIDENCE:
        return {"code": None, "confidence": float(probs[best])}

    # Explain: which words in this text pushed hardest towards the chosen type
    words_vec = model.named_steps["features"].transformer_list[0][1]
    x = words_vec.transform([text])
    coef = model.named_steps["clf"].coef_[best][: x.shape[1]]
    contrib = x.multiply(coef).tocsr()
    vocab = words_vec.get_feature_names_out()
    pairs = sorted(((contrib[0, j], vocab[j]) for j in contrib.indices if contrib[0, j] > 0), reverse=True)
    because = [w for _, w in pairs[:3]]

    return {"code": classes[best], "confidence": float(probs[best]), "because": because}
