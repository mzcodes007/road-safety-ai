"""Writes a FAKE file with the exact STATS19 2024 column names and codes - only to test real_data.py offline.
Never use its output as results."""
import numpy as np, pandas as pd, sys


def make(path, n=20000, seed=0, old_names=False):
    r = np.random.default_rng(seed)
    d = pd.Timestamp("2024-01-01") + pd.to_timedelta(r.integers(0, 366, n), unit="D")
    w = np.r_[[1] * 6, [3] * 4, [4] * 6, [5] * 4, [2] * 4]; hour = r.choice(24, n, p=w / w.sum())
    speed = r.choice([20, 30, 40, 50, 60, 70], n, p=[.15, .5, .1, .05, .12, .08])
    light = np.where((hour >= 19) | (hour <= 5), r.choice([4, 5, 6, 7], n, p=[.6, .05, .3, .05]), 1)
    wx = r.choice([1, 2, 3, 4, 5, 7, 9], n, p=[.78, .12, .01, .02, .02, .01, .04])
    z = -4.2 + .035 * speed + .9 * (light == 6) + .4 * (wx == 7)
    fatal = r.random(n) < 1 / (1 + np.exp(-z))
    serious = ~fatal & (r.random(n) < .2 + .004 * speed)
    df = pd.DataFrame({
        "collision_index": [f"2024{i:09d}" for i in range(n)], "collision_year": 2024,
        "longitude": -1.9 + r.normal(0, .05, n), "latitude": 52.48 + r.normal(0, .04, n), "police_force": 20,
        "collision_severity": np.where(fatal, 1, np.where(serious, 2, 3)), "number_of_vehicles": r.integers(1, 4, n),
        "number_of_casualties": r.integers(1, 3, n), "date": d.strftime("%d/%m/%Y"),
        "day_of_week": (d.dayofweek + 1) % 7 + 1, "time": [f"{h:02d}:{m:02d}" for h, m in zip(hour, r.integers(0, 60, n))],
        "first_road_class": r.choice([1, 3, 4, 6], n), "road_type": r.choice([1, 3, 6, 7], n, p=[.1, .2, .65, .05]),
        "speed_limit": speed, "junction_detail": r.choice([0, 13, 16, 19, 99], n), "pedestrian_crossing": r.choice([0, 11, 13, 15], n),
        "light_conditions": light, "weather_conditions": wx, "road_surface_conditions": r.choice([1, 2, 4, 5], n, p=[.7, .25, .03, .02]),
        "urban_or_rural_area": r.choice([1, 2], n, p=[.65, .35])})
    if old_names: df.columns = [c.replace("collision_", "accident_") for c in df.columns]
    df.to_csv(path, index=False)
    return path


if __name__ == "__main__":
    print(make(sys.argv[1] if len(sys.argv) > 1 else "fake_stats19.csv"))
