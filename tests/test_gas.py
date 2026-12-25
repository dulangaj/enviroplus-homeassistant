import math
import unittest

from enviroplus_homeassistant.gas import FumesTracker, absolute_humidity

STEP = 300


def readings(gas=1.0, temperature=24.0, humidity=60.0):
    """Channels that follow humidity like the real board; gas > 1 lowers resistance."""
    water = absolute_humidity(temperature, humidity)
    return {
        "temperature": temperature,
        "humidity": humidity,
        "gas_reducing": 200 * water ** -0.166 / gas,
        "gas_nh3": 500 * water ** -0.421 / gas,
    }


class FumesTrackerTests(unittest.TestCase):
    def setUp(self):
        self.tracker = FumesTracker()
        self.now = 1000.0

    def feed(self, count, **kwargs):
        for _ in range(count):
            result = self.tracker.update(readings(**kwargs), self.now)
            self.now += STEP
        return result

    def test_absolute_humidity_matches_reference(self):
        self.assertAlmostEqual(absolute_humidity(20, 100), 17.3, delta=0.1)

    def test_silent_for_the_first_four_hours(self):
        self.assertEqual(self.feed(48), {})
        self.assertIn("fumes", self.feed(1))

    def test_low_readings_while_settling_do_not_raise_the_level(self):
        self.feed(36, gas=0.8)
        self.assertEqual(self.feed(20)["fumes_level"], "Normal")

    def test_humidity_and_temperature_changes_stay_normal(self):
        self.feed(60)
        for change in ({"humidity": 90.0}, {"humidity": 35.0}, {"temperature": 30.0}):
            result = self.feed(1, **change)
            self.assertAlmostEqual(result["fumes"], 0, places=6)
            self.assertEqual(result["fumes_level"], "Normal")

    def test_levels_follow_the_rise(self):
        self.feed(60)
        for gas, level in ((1.05, "Normal"), (0.9, "Normal"), (1.2, "Raised"), (2.5, "High"), (1.0, "Normal")):
            result = self.feed(1, gas=gas)
            self.assertAlmostEqual(result["fumes"], max(0, 100 * (gas - 1)), places=6)
            self.assertEqual(result["fumes_level"], level)

    def test_fast_publishes_do_not_outweigh_the_day(self):
        self.feed(60)
        for _ in range(100):
            self.tracker.update(readings(gas=2.0), self.now)
            self.now += 10
        self.assertAlmostEqual(self.tracker.update(readings(gas=2.0), self.now)["fumes"], 100, places=6)

    def test_baseline_forgets_after_a_day(self):
        self.feed(60)
        self.assertAlmostEqual(self.feed(290, gas=2.0)["fumes"], 0, places=6)

    def test_missing_or_impossible_readings_publish_nothing(self):
        self.feed(60)
        for name, value in (("gas_nh3", None), ("gas_reducing", 0.0), ("humidity", 0.0)):
            self.assertEqual(self.tracker.update({**readings(), name: value}, self.now), {})
        self.assertTrue(math.isfinite(self.feed(1)["fumes"]))


if __name__ == "__main__":
    unittest.main()
