"""Temporal scoring: score rolling windows, not one 90-day average.

A sleeper mule takes the money and sits on it. Over 90 days that looks quiet, so
the static model scores it low. Scored on a trailing 30-day window at weekly
checkpoints, the week it moves the money looks exactly like what it is.

The model here is trained on the same 30-day window features from the
calibration seeds, so the temporal score is not the 90-day model applied to a
distribution it never saw.
"""

WINDOW_DAYS = 30
CHECKPOINTS = [30, 45, 60, 75, 90]


def windows(txns, checkpoints=None, window_days=WINDOW_DAYS):
    """Yield (checkpoint_day, txns in the trailing window) for each checkpoint."""
    for c in (checkpoints or CHECKPOINTS):
        lo = (c - window_days) * 1440
        hi = c * 1440
        yield c, [t for t in txns if lo <= t["t"] < hi]
