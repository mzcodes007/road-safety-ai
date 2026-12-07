"""'Ask Road AI': a small RULE-BASED command parser for English + Roman Hinglish (no LLM, no internet).

Examples it understands:
  "raat 11 baje tez baarish mein Pari Chowk se Bennett ka safe rasta"
  "sabse khatarnak sadak kaunsi hai"      "police kahan khadi karein"      "drive shuru karo"
It returns WHAT to set (hour, weather, weekend, route) and WHICH action to run; the app then does it
with the same model and tells the user what it did.
"""
import re

NUM = {"ek": 1, "one": 1, "do": 2, "two": 2, "teen": 3, "three": 3, "char": 4, "chaar": 4, "four": 4, "paanch": 5, "panch": 5,
       "five": 5, "chhe": 6, "che": 6, "six": 6, "saat": 7, "seven": 7, "aath": 8, "eight": 8, "nau": 9, "nine": 9,
       "das": 10, "dus": 10, "ten": 10, "gyarah": 11, "gyara": 11, "eleven": 11, "barah": 12, "bara": 12, "twelve": 12}
PLACES = {"pari chowk": 6, "parichowk": 6, "bennett": 23, "bennet": 23, "college": 23, "university": 23, "campus": 23}


def _hour(t):
    """Time of day from phrases like '11 pm', 'raat 11 baje', '23:00', 'subah 8', 'dopahar', 'aadhi raat'."""
    if re.search(r"\b(aadhi raat|midnight)\b", t): return 0
    if re.search(r"\b(noon|dopahar)\b", t) and not re.search(r"\d", t): return 13
    m = re.search(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b", t)
    if m: return int(m.group(1))
    m = re.search(r"\b(\d{1,2}|" + "|".join(NUM) + r")\s*(?:baje|bje|o'?clock|pm|am|p\.m\.|a\.m\.|hrs|h)\b", t) or \
        re.search(r"\b(?:raat|subah|shaam|sham|dopahar|morning|evening|night|afternoon)\s+(?:ke\s+|ko\s+|at\s+)?(\d{1,2}|" + "|".join(NUM) + r")\b", t)
    if not m:
        for w, h in (("raat", 22), ("night", 22), ("shaam", 19), ("sham", 19), ("evening", 19), ("subah", 8), ("morning", 8),
                     ("dopahar", 13), ("afternoon", 14)):
            if re.search(rf"\b{w}\b", t): return h
        return None
    h = int(m.group(1)) if m.group(1).isdigit() else NUM[m.group(1)]
    h = h % 24
    pm = re.search(r"\b(pm|p\.m\.|raat|shaam|sham|evening|night|dopahar|afternoon)\b", t)
    am = re.search(r"\b(am|a\.m\.|subah|morning)\b", t)
    if h < 12 and pm and not am and not (re.search(r"\braat\b", t) and h <= 4): h += 12
    if h == 12 and (am or (re.search(r"\braat\b", t) and not pm)): h = 0
    return h


def _weather(t):
    if re.search(r"\b(heavy rain|tez baarish|tez barish|bhaari baarish|bhari barish|zor(?:dar)? (?:ki )?baarish|toofan|storm|downpour)\b", t): return "heavy_rain"
    if re.search(r"\b(fog|foggy|kohra|kohre|dhund|smog)\b", t): return "fog"
    if re.search(r"\b(rain|raining|rainy|baarish|barish|baris|monsoon)\b", t): return "rain"
    if re.search(r"\b(clear|sunny|saaf|dhoop|sukha)\b", t): return "clear"
    return None


def _weekend(t):
    if re.search(r"\b(weekend|saturday|sunday|shanivar|ravivar|chutti)\b", t): return 1
    if re.search(r"\b(weekday|monday|tuesday|wednesday|thursday|friday|somvar|mangalvar|budhvar|guruvar|shukravar|office)\b", t): return 0
    return None


def _place(s, nodes):
    s = s.strip()
    for k, v in PLACES.items():
        if k in s: return v
    m = re.search(r"junction\s*(\d+)", s)
    if m and int(m.group(1)) in nodes: return int(m.group(1))
    return None


def parse(text, nodes=()):
    t = " " + re.sub(r"[^\w:.' ]+", " ", (text or "").lower()) + " "
    out = dict(hour=_hour(t), weather=_weather(t), weekend=_weekend(t), src=None, dst=None, mode=None, action=None, understood=[])
    # route: "X se Y", "from X to Y", "Y jaana/jana hai", "to Y"
    m = re.search(r"from (.+?) to (.+)", t) or re.search(r"(?:^|\s)([\w ]+?) se ([\w ]+?)(?: tak| ka| ki| ke| jaana| jana| jaa| ja|$)", t)
    if m:
        out["src"], out["dst"] = _place(m.group(1), nodes), _place(m.group(2), nodes)
    if out["dst"] is None:
        m = re.search(r"(?:to|towards) ([\w ]+)|([\w ]+?) (?:jaana|jana|jaa raha|ja raha|jaungi|jaunga|pahunchna)", t)
        if m: out["dst"] = _place(m.group(1) or m.group(2), nodes)
    if re.search(r"\b(safe|safest|surakshit|safe wala)\b", t): out["mode"] = "safest"
    elif re.search(r"\b(fast|fastest|jaldi|shortest|tez rasta)\b", t): out["mode"] = "fastest"
    # action (most specific first)
    if re.search(r"\b(patrol|police|ambulance|cops?)\b", t): out["action"] = "patrol"
    elif re.search(r"\b(scan|saari sadak|all roads|har sadak|every road)\b", t): out["action"] = "scan"
    elif re.search(r"\b(forecast|agle 24|next 24|kal|tomorrow|aage ka mausam)\b", t): out["action"] = "forecast"
    elif re.search(r"\b(khatarnak|dangerous|danger|black ?spots?|riskiest|sabse risky|worst)\b", t) and out["dst"] is None: out["action"] = "blackspot"
    elif re.search(r"\b(start|shuru|chalao|chalo|drive|chala do|go)\b", t): out["action"] = "drive"
    elif out["dst"] is not None or out["mode"] or re.search(r"\b(route|rasta|raasta|road)\b", t): out["action"] = "route"
    elif any(out[k] is not None for k in ("hour", "weather", "weekend")): out["action"] = "conditions"
    for k, label in (("hour", "time"), ("weather", "weather"), ("weekend", "day"), ("dst", "destination"), ("mode", "route type"), ("action", "action")):
        if out[k] is not None: out["understood"].append(label)
    return out
