from functools import partial
from hashlib import sha256
import json
from math import ceil

import numpy as np
from sklearn.feature_selection import SelectKBest, mutual_info_regression
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from domain.features import FEATURES, matrix


class HistoryGap(ValueError):
    """The oven lacks adequately varied calibration observations."""


def pipeline():
    return make_pipeline(
        SelectKBest(partial(mutual_info_regression, random_state=30), k=3),
        StandardScaler(),
        Ridge(alpha=2.0),
    )


def calculate(samples, scenario):
    if len(samples) < 36 or len({row["observed_day"] for row in samples}) < 4:
        raise HistoryGap("Calibration requires 36 cycles across four or more earlier days")
    features = matrix(samples)
    targets = np.asarray([row["preheat_min"] for row in samples])
    cutoff = len(samples) * 4 // 5
    if np.ptp(targets[:cutoff]) < 5:
        raise HistoryGap("Earlier calibration cycles have insufficient preheat duration variation")
    validation = pipeline().fit(features[:cutoff], targets[:cutoff])
    mae = mean_absolute_error(targets[cutoff:], validation.predict(features[cutoff:]))

    final = pipeline().fit(features, targets)
    selected = [
        name for name, included in zip(
            FEATURES, final.named_steps["selectkbest"].get_support(), strict=True,
        ) if included
    ]
    digest = sha256(json.dumps(samples, sort_keys=True, default=str).encode()).hexdigest()
    duration = ceil(float(np.clip(final.predict(matrix([scenario]))[0], 1, 90)))
    return {"predicted_min": duration, "features": selected, "mae": round(float(mae), 4), "digest": digest}
