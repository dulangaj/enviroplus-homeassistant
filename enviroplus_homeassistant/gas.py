from __future__ import annotations

import collections
import math
import statistics

# How strongly each channel's log resistance follows log absolute humidity.
# Fitted on 4.5 months of hourly data from one board and checked on the next
# 4 months; monthly refits stayed close to these values.
_HUMIDITY_SLOPES = {"gas_reducing": -0.166, "gas_nh3": -0.421}

LEVELS = ["Normal", "Raised", "High"]
_RAISED_PERCENT = 10
_HIGH_PERCENT = 50

_BASELINE_SECONDS = 24 * 3600
# After a power cut the board's channels read up to 20% low for a few hours, so
# the first readings are kept out of the baseline.
_SETTLE_SECONDS = 3 * 3600
_WARM_UP_SECONDS = _SETTLE_SECONDS + 3600
_HISTORY_STEP_SECONDS = 300


def absolute_humidity(temperature: float, humidity: float) -> float:
    """Water vapour in g/m3 from degrees C and %RH (Magnus formula)."""
    saturation = 6.112 * math.exp(17.67 * temperature / (temperature + 243.5))
    return saturation * humidity * 2.1674 / (273.15 + temperature)


class FumesTracker:
    """Percentage rise of the reducing and NH3 channels above their last 24 hours.

    Both channels lose resistance to many gases (alcohol, hydrogen, ammonia; the
    reducing one also to CO) and to humidity, so the humidity share is removed
    first.
    """

    def __init__(self):
        self._history = collections.deque()  # (seconds, signal)
        self._started = None

    def update(self, readings: dict[str, float], now: float) -> dict[str, float | str]:
        """Return the fumes readings for this publish; empty during warm-up."""
        needed = [readings.get(name) for name in ("temperature", "humidity", *_HUMIDITY_SLOPES)]
        if any(value is None for value in needed) or min(needed[1:]) <= 0:
            return {}

        log_humidity = math.log(absolute_humidity(needed[0], needed[1]))
        signal = statistics.mean(
            slope * log_humidity - math.log(readings[name])
            for name, slope in _HUMIDITY_SLOPES.items()
        )

        while self._history and now - self._history[0][0] > _BASELINE_SECONDS:
            self._history.popleft()
        if self._started is None:
            self._started = now
        if now - self._started < _SETTLE_SECONDS:
            return {}

        result = {}
        if self._history and now - self._started >= _WARM_UP_SECONDS:
            baseline = statistics.median(value for _, value in self._history)
            percent = max(0.0, 100 * (math.exp(signal - baseline) - 1))
            level = LEVELS[(percent >= _RAISED_PERCENT) + (percent >= _HIGH_PERCENT)]
            result = {"fumes": percent, "fumes_level": level}

        # Fast Sampling and Publish Now must not outweigh the normal schedule.
        if not self._history or now - self._history[-1][0] >= _HISTORY_STEP_SECONDS * 0.9:
            self._history.append((now, signal))
        return result
