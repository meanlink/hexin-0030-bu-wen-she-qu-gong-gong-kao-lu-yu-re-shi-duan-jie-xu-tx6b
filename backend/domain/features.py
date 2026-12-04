import numpy as np

FEATURES = ("temperature_delta_c", "residual_c", "ambient_c", "target_c", "load_trays", "waiting_min")


def matrix(samples):
    return np.asarray([
        [
            max(0, row["target_c"] - row["residual_c"]),
            row["residual_c"], row["ambient_c"], row["target_c"], row["load_trays"], row["waiting_min"],
        ]
        for row in samples
    ], dtype=float)
