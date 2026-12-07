"""Central settings for Road Safety AI v2.

Everything tunable lives here: pilot city, feature lists, physics constants, risk bands,
fix catalogue (costs) and severity weights. Values marked ILLUSTRATIVE are placeholders.
"""
import math, os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
MODEL_DIR = os.path.join(BASE_DIR, "models")
REPORT_DIR = os.path.join(BASE_DIR, "static", "reports")       # plots served to the Model Lab tab
DB_PATH = os.path.join(DATA_DIR, "app.db")
OPENWEATHER_KEY = os.environ.get("OPENWEATHER_KEY", "")         # optional live weather

# ---- Pilot region: Greater Noida (synthetic demo network from Pari Chowk to Bennett University) ----
CITY = "Greater Noida"
CENTER = (28.4575, 77.5476)
GRID_ROWS, GRID_COLS = 5, 6          # junction grid of the synthetic road network
SPACING_DEG = 0.01468                # east-west gap between junctions (~1.45 km)
SPACING_LAT = 0.0078                 # north-south gap (~0.87 km)
# Real places the demo network is pinned to (node id -> name, lat, lon). Other junctions are generic.
PINNED_NODES = {6: ("Pari Chowk", 28.465258, 77.510928), 23: ("Bennett University", 28.4497, 77.5843)}
DEMO_FROM, DEMO_TO = 6, 23
SEED = 42
YEARS = (2021, 2024)                 # synthetic history; temporal split: 2021-22 train | 2023 val | 2024 test

ROAD_TYPES = {                       # speed limit km/h, lanes
    "highway":  dict(limit=80, lanes=4),
    "arterial": dict(limit=60, lanes=4),
    "local":    dict(limit=40, lanes=2),
}

# ---- Model features --------------------------------------------------------------------------
SEG_FEATURES = ["curvature", "poor_light", "junction_density", "is_highway", "is_arterial",
                "speed_limit", "lanes", "school_zone", "no_median", "pothole_index",
                "traffic_volume", "ped_density", "hist_density"]
TIME_FEATURES = ["hour_sin", "hour_cos", "is_night", "is_peak", "is_weekend", "monsoon",
                 "rain", "heavy_rain", "fog"]
FEATURES = SEG_FEATURES + TIME_FEATURES

# Groups of features explained together (players in the Shapley game). 12 groups -> 4096 coalitions.
EXPLAIN_GROUPS = {
    "sharp curve":            ["curvature"],
    "poor street lighting":   ["poor_light"],
    "busy junctions":         ["junction_density"],
    "high-speed road class":  ["is_highway", "is_arterial", "speed_limit", "lanes"],
    "no median divider":      ["no_median"],
    "potholes / bad surface": ["pothole_index"],
    "pedestrians / school":   ["ped_density", "school_zone"],
    "heavy traffic volume":   ["traffic_volume"],
    "history of accidents":   ["hist_density"],
    "time of day":            ["hour_sin", "hour_cos", "is_night", "is_peak"],
    "weekend / monsoon":      ["is_weekend", "monsoon"],
    "weather":                ["rain", "heavy_rain", "fog"],
}

WEATHERS = ["clear", "rain", "heavy_rain", "fog"]
WEATHER_LABEL = {"clear": "Clear", "rain": "Rain", "heavy_rain": "Heavy rain", "fog": "Fog"}

# ---- Severity ---------------------------------------------------------------------------------
SEVERITIES = ["minor", "serious", "fatal"]
SEVERITY_WEIGHT = {"minor": 1.0, "serious": 4.0, "fatal": 15.0}   # harm weights (ILLUSTRATIVE)

# ---- Driver behaviour -------------------------------------------------------------------------
BEHAVIOR_FEATURES = ["speed_std", "over_limit_pct", "lane_dev_std", "harsh_brakes", "harsh_accel",
                     "steer_corr_per_min", "steer_entropy", "perclos", "yawns_per_min"]
BEH_CLASSES = ["normal", "drowsy", "aggressive"]
BEH_ALERT = 0.55                     # P(drowsy) or P(aggressive) above this => impaired

# ---- Physics for dynamic look-ahead and advisory speed ----------------------------------------
G = 9.81
FRICTION = {"clear": 0.70, "rain": 0.45, "heavy_rain": 0.35, "fog": 0.65}    # tyre-road mu
REACTION_S = {"alert": 1.5, "impaired": 2.5}                                 # perception-reaction time
SIGHT_BASE_M = 220                   # sight distance on a straight, lit, clear road
LOOKAHEAD_MIN_S = 8                  # never warn later than 8 s before the stretch

# ---- Fix catalogue (INR, ILLUSTRATIVE assumptions - not real quotes) ---------------------------
# set: force feature to value | mult: multiply feature | cap: upper bound | needs: only if feature > 0
FIXES = {
    "lighting":  {"label": "LED street lighting",              "cost": 400000,  "set": {"poor_light": 0}, "needs": "poor_light"},
    "signage":   {"label": "Chevron signs + rumble strips",    "cost": 80000,   "mult": {"curvature": 0.8}},
    "junction":  {"label": "Signalised junction / roundabout", "cost": 600000,  "mult": {"junction_density": 0.45}},
    "median":    {"label": "Median crash barrier",             "cost": 1200000, "set": {"no_median": 0}, "needs": "no_median"},
    "resurface": {"label": "Pothole repair / resurfacing",     "cost": 500000,  "cap": {"pothole_index": 0.1}},
    "ped":       {"label": "Zebra crossing + pedestrian refuge", "cost": 300000, "mult": {"ped_density": 0.5}},
    "school":    {"label": "School-zone calming (humps, 30 km/h)", "cost": 150000, "cap": {"speed_limit": 30}, "needs": "school_zone"},
    "speedcam":  {"label": "Speed enforcement camera",         "cost": 300000,  "mult": {"speed_limit": 0.85}},
    "realign":   {"label": "Road re-alignment",                "cost": 2500000, "mult": {"curvature": 0.3}},
}

REPORT_RADIUS_M = 150                # community reports within this distance nudge a segment's risk
REPORT_HALF_LIFE_H = 72              # report influence halves every 3 days


def haversine_m(a, b):
    R = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(min(1.0, h)))
