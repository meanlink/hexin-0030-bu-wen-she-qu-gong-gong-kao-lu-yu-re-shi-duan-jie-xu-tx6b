from datetime import date, timedelta
from random import Random


def calibration_history():
    rng = Random(202630)
    for index in range(96):
        ambient = rng.randrange(8, 30)
        residual = rng.randrange(30, 190)
        target = rng.randrange(155, 230)
        trays = rng.randrange(1, 9)
        wait = rng.randrange(10, 115)
        minutes = round(
            8 + 0.165 * max(0, target - residual) + 1.15 * trays + 0.025 * wait - 0.13 * ambient
            + rng.uniform(-2.8, 2.8)
        )
        observed = date(2026, 9, 14) + timedelta(days=index // 4)
        yield (f"DEMO-CAL-{index + 1:03}", "OV-NORTH", observed, ambient, residual, target,
               trays, wait, min(90, max(1, minutes)))
