"""STEP 2 - THE ML MODEL: learn how much each feature matters.

This is a learning-to-rank model (listwise softmax, also called conditional
logit). For every training paper it sees all researchers and learns weights
that push the real author to the top of the list.

Weights cannot be negative, so better evidence can never lower a score.

Because score = sum(weight x feature), the explanation is exact:
    contribution = weight x (lecturer's feature - average lecturer's feature)
This is the SHAP value of a linear model, calculated without approximation.
"""
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from .matching import FEATURES

MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "suitability_model.json"


class SuitabilityModel:
    def __init__(self, weights, scale, info=None):
        self.weights = np.asarray(weights, float)
        self.scale = np.asarray(scale, float)
        self.info = info or {}

    @classmethod
    def train(cls, tables, labels, l2=1.0):
        """tables: one feature table per paper. labels: True for real authors."""
        scale = np.vstack(tables).std(axis=0)
        scale[scale == 0] = 1
        data = [(t / scale, np.asarray(y, bool)) for t, y in zip(tables, labels)]

        def loss(w):
            value, gradient = l2 * w @ w / 2, l2 * w
            for x, y in data:
                s = x @ w
                p = np.exp(s - s.max())
                p /= p.sum()
                q = p * y
                chance = max(q.sum(), 1e-12)
                value -= np.log(chance)
                gradient = gradient + x.T @ (p - q / chance)
            return value, gradient

        fit = minimize(loss, np.ones(len(scale)), jac=True, method="L-BFGS-B",
                       bounds=[(0, None)] * len(scale))
        return cls(fit.x, scale)

    def contributions(self, table):
        """Score points each feature adds, compared with the average lecturer."""
        return (table - table.mean(axis=0)) / self.scale * self.weights * self.points

    def raw(self, table):
        return table / self.scale @ self.weights

    @property
    def points(self):
        """Changes raw model values into score points."""
        return 100 / self.info.get("reference", 1)

    def scores(self, table):
        """0-100 for comparing lecturers. It is NOT a probability.

        100 = as strong as the top 10% of real author-paper matches in the
        training data.
        """
        return np.minimum(self.raw(table) * self.points, 100)

    def save(self, path=MODEL_PATH):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({
            "features": FEATURES, "weights": self.weights.tolist(),
            "scale": self.scale.tolist(), "info": self.info}, indent=2))

    @classmethod
    def load(cls, path=MODEL_PATH):
        data = json.loads(Path(path).read_text())
        if data["features"] != FEATURES:
            raise ValueError("The saved model is old. Run scripts/train_model.py.")
        return cls(data["weights"], data["scale"], data["info"])
