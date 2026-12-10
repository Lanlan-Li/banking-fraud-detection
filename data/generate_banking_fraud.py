"""
generate_banking_fraud.py

Builds banking_fraud.db (schema.sql) for the banking-fraud-detection-sql
project. SEED = 42 makes the data reproducible.

Window ............ 2026-05-01 to 2026-10-31 (6 months)
Sizes ............. 150,000 transactions, 1,500 customers, 2,000 accounts,
                    3,000 cards, 1,000 vendors, 50 branches
Fraud ............. 1% of transactions (1,500 rows) spread over 9 patterns
balance_after ..... filled on EVERY row:
                      credit card purchase -> available credit after it
                      every other row      -> account balance after it
Card payments ..... monthly Bill Payment rows from Chequing (paid_card_id set)

Run:    python3 generate_banking_fraud.py
Needs:  faker, and schema.sql in the same folder
Output: banking_fraud.db and fraud_answer_key.csv
"""

import calendar
import csv
import datetime as dt
import itertools
import math
import os
import random
import sqlite3
from collections import Counter, defaultdict

from faker import Faker

SEED = 42
random.seed(SEED)
fake = Faker()
Faker.seed(SEED)

DB_PATH = "banking_fraud.db"
SCHEMA_PATH = "schema.sql"
ANSWER_KEY_PATH = "fraud_answer_key.csv"

# ---------------------------------------------------------------------
# Sizes and window
# ---------------------------------------------------------------------
N_VENDORS = 1000
N_BRANCHES = 50
N_CUSTOMERS = 1500
N_ACCOUNTS = 2000          # 1,500 Chequing (one per customer) + 500 Savings
N_CARDS = 3000
N_DEBIT_CARDS = 1800       # 1,500 on Chequing + 300 on Savings
N_TRANSACTIONS = 150_000
FRAUD_RATE = 0.01          # 1% of transactions
N_NEW_CUSTOMERS = 150      # open their Chequing account during the window
DORMANT_SAVINGS_SHARE = 0.10

WINDOW_START = dt.date(2026, 5, 1)
WINDOW_END = dt.date(2026, 10, 31)
WINDOW_START_DT = dt.datetime(2026, 5, 1, 0, 0, 0)
WINDOW_END_DT = dt.datetime(2026, 10, 31, 23, 59, 59)

N_SAVINGS = N_ACCOUNTS - N_CUSTOMERS
N_CREDIT_CARDS = N_CARDS - N_DEBIT_CARDS
N_FRAUD = int(round(N_TRANSACTIONS * FRAUD_RATE))

# ---------------------------------------------------------------------
# Transaction mix (share of all transactions, fraud included)
# ---------------------------------------------------------------------
CATEGORY_WEIGHTS = {
    "Deposit": 0.08,
    "Withdrawal": 0.15,        # ATM withdrawal on a debit card
    "Interest Credit": 0.03,
    "e-Transfer": 0.15,
    "Bill Payment": 0.09,      # includes the credit card payments
    "Card Purchase": 0.50,     # debit or credit
}
TRANSACTION_CATEGORIES = list(CATEGORY_WEIGHTS)
CAT_ID = {name: i + 1 for i, name in enumerate(TRANSACTION_CATEGORIES)}
CATEGORY_TARGET = {c: int(round(N_TRANSACTIONS * w)) for c, w in CATEGORY_WEIGHTS.items()}

# ---------------------------------------------------------------------
# Credit card payments and limits
# ---------------------------------------------------------------------
PAYMENT_MONTHS = [6, 7, 8, 9, 10]    # each pays what was bought in earlier months
P_PAY_IN_FULL = 0.80
PARTIAL_PAY_RANGE = (0.40, 0.90)
MIN_PAYMENT_DUE = 10
LIMIT_TIERS = [1000, 2500, 5000, 7500, 10000, 15000, 25000, 50000]

# ---------------------------------------------------------------------
# Card purchase behaviour (legitimate)
# ---------------------------------------------------------------------
P_CREDIT_SHARE = 0.40                # share of card purchases on credit cards
ONLINE_PURCHASE_SHARE = 0.55         # share of card purchases at Online vendors
ONLINE_CANADA_SHARE = 0.46           # online purchases from Canadian vendors
PHYS_FOREIGN_SHARE = 0.01            # travelling abroad
PHYS_FAR_SHARE = 0.005               # Canadian city > 600 km away (travel)
PHYS_NEAR_SHARE = 0.14               # another Canadian city <= 450 km away
NEAR_KM = 450
FAR_KM = 600                         # cities between 450 and 600 km are never used
P_FOLLOWUP = 0.02                    # legit rapid second/third purchase (noise)

VENDOR_ONLINE_CANADA_SHARE = 0.50
VENDOR_PHYSICAL_CANADA_SHARE = 0.85
OTHER_COUNTRY_REL = {  # relative weights of non-Canadian vendor countries
    "United States": 0.20, "United Kingdom": 0.08, "China": 0.10, "Japan": 0.05,
    "Germany": 0.06, "France": 0.05, "Nigeria": 0.10, "Brazil": 0.04,
    "India": 0.05, "Australia": 0.04, "Unknown": 0.05,
}
HIGH_RISK_COUNTRIES = ["Nigeria", "China", "Unknown", "Brazil", "India"]
N_FRAUD_VENDORS = 25

VENDOR_CATEGORY_WEIGHTS = {
    "Online Retail": 0.22, "Digital Services": 0.14, "Streaming/Subscription": 0.10,
    "Grocery": 0.10, "Restaurant": 0.10, "Gas": 0.06, "Electronics": 0.08,
    "Travel": 0.06, "Fashion/Apparel": 0.08, "Home Goods": 0.03, "Pharmacy": 0.03,
}
ONLINE_PROB = {
    "Online Retail": 0.95, "Digital Services": 0.98, "Streaming/Subscription": 0.99,
    "Grocery": 0.08, "Restaurant": 0.05, "Gas": 0.0, "Electronics": 0.55,
    "Travel": 0.60, "Fashion/Apparel": 0.55, "Home Goods": 0.50, "Pharmacy": 0.10,
}
# (median, sigma, min, max) of a normal purchase amount
AMOUNT_PARAMS = {
    "Online Retail": (45, 0.8, 8, 600), "Digital Services": (18, 0.8, 3, 250),
    "Streaming/Subscription": (14, 0.4, 5, 40), "Grocery": (55, 0.7, 6, 400),
    "Restaurant": (28, 0.6, 6, 220), "Gas": (55, 0.35, 20, 120),
    "Electronics": (140, 1.0, 20, 2500), "Travel": (260, 0.9, 30, 3000),
    "Fashion/Apparel": (60, 0.8, 10, 600), "Home Goods": (75, 0.8, 10, 1200),
    "Pharmacy": (25, 0.7, 4, 250),
}
ACQUIRING_BANKS = [
    "Visa Global Processing", "Mastercard Network Services", "Interac", "Stripe",
    "Adyen", "PayPal", "Worldpay", "Chase Paymentech", "Global Payments",
]
LOCALIZED_BRANDS = {
    "McDonald's": {"China": "麦当劳", "Japan": "マクドナルド"},
    "Starbucks": {"China": "星巴克", "Japan": "スターバックス"},
    "Apple Store": {"China": "苹果专卖店", "Japan": "アップルストア"},
    "Uniqlo": {"China": "优衣库", "Japan": "ユニクロ"},
    "IKEA": {"China": "宜家家居", "Japan": "イケア"},
}

# ---------------------------------------------------------------------
# Fraud
# ---------------------------------------------------------------------
FRAUD_PATTERN_SHARES = {
    "velocity_burst": 0.16,
    "geolocation_anomaly": 0.15,
    "amount_deviation": 0.15,
    "account_takeover_drain": 0.11,
    "risky_online_vendor": 0.11,
    "card_testing": 0.09,
    "odd_hours": 0.09,
    "new_account_activity": 0.09,
    "senior_scam_transfer": 0.05,
}
PATTERN_LAG_DAYS = {          # days from the transaction to its flag_date
    "velocity_burst": (0, 1), "geolocation_anomaly": (0, 3), "amount_deviation": (0, 3),
    "account_takeover_drain": (0, 1), "risky_online_vendor": (1, 7), "card_testing": (0, 1),
    "odd_hours": (0, 3), "new_account_activity": (3, 20), "senior_scam_transfer": (5, 30),
}
PATTERN_EVENT_DAYS = {        # longest an event can stretch (days)
    "velocity_burst": 1, "geolocation_anomaly": 1, "amount_deviation": 1,
    "account_takeover_drain": 1, "risky_online_vendor": 1, "card_testing": 1,
    "odd_hours": 1, "new_account_activity": 12, "senior_scam_transfer": 26,
}
PATTERN_RISK_RANGE = {
    "velocity_burst": (60, 95), "geolocation_anomaly": (55, 95), "amount_deviation": (50, 90),
    "account_takeover_drain": (75, 99), "risky_online_vendor": (45, 85), "card_testing": (60, 95),
    "odd_hours": (35, 75), "new_account_activity": (45, 85), "senior_scam_transfer": (25, 70),
}

# ---------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------
CANADIAN_CITIES = [
    # city, province, lat, lon, population weight, FSAs
    ("Toronto", "ON", 43.6532, -79.3832, 0.22, ["M5V", "M4C", "M6H", "M2N", "M9C"]),
    ("Mississauga", "ON", 43.5890, -79.6441, 0.07, ["L5B", "L4W"]),
    ("Ottawa", "ON", 45.4215, -75.6972, 0.08, ["K1A", "K2P"]),
    ("Vancouver", "BC", 49.2827, -123.1207, 0.10, ["V6B", "V5K", "V6E"]),
    ("Surrey", "BC", 49.1913, -122.8490, 0.05, ["V3T"]),
    ("Burnaby", "BC", 49.2488, -122.9805, 0.03, ["V5H"]),
    ("Montreal", "QC", 45.5017, -73.5673, 0.15, ["H2X", "H3G", "H4C"]),
    ("Quebec City", "QC", 46.8139, -71.2080, 0.05, ["G1R"]),
    ("Calgary", "AB", 51.0447, -114.0719, 0.07, ["T2P", "T3A"]),
    ("Edmonton", "AB", 53.5461, -113.4938, 0.06, ["T5J"]),
    ("Winnipeg", "MB", 49.8951, -97.1384, 0.04, ["R3C"]),
    ("Halifax", "NS", 44.6488, -63.5752, 0.03, ["B3J"]),
    ("Saskatoon", "SK", 52.1332, -106.6700, 0.02, ["S7K"]),
    ("Regina", "SK", 50.4452, -104.6189, 0.02, ["S4P"]),
    ("Moncton", "NB", 46.0878, -64.7782, 0.01, ["E1C"]),
]
FOREIGN_CITIES = {
    "United States": [("New York", 40.7128, -74.0060), ("Los Angeles", 34.0522, -118.2437),
                      ("Chicago", 41.8781, -87.6298), ("Seattle", 47.6062, -122.3321),
                      ("Miami", 25.7617, -80.1918), ("Boston", 42.3601, -71.0589)],
    "United Kingdom": [("London", 51.5074, -0.1278), ("Manchester", 53.4808, -2.2426),
                       ("Edinburgh", 55.9533, -3.1883)],
    "China": [("Beijing", 39.9042, 116.4074), ("Shanghai", 31.2304, 121.4737),
              ("Shenzhen", 22.5431, 114.0579), ("Guangzhou", 23.1291, 113.2644)],
    "Japan": [("Tokyo", 35.6762, 139.6503), ("Osaka", 34.6937, 135.5023),
              ("Kyoto", 35.0116, 135.7681)],
    "Germany": [("Berlin", 52.5200, 13.4050), ("Munich", 48.1351, 11.5820),
                ("Frankfurt", 50.1109, 8.6821)],
    "France": [("Paris", 48.8566, 2.3522), ("Lyon", 45.7640, 4.8357),
               ("Marseille", 43.2965, 5.3698)],
    "Nigeria": [("Lagos", 6.5244, 3.3792), ("Abuja", 9.0765, 7.3986),
                ("Port Harcourt", 4.8156, 7.0498)],
    "Brazil": [("Sao Paulo", -23.5505, -46.6333), ("Rio de Janeiro", -22.9068, -43.1729),
               ("Brasilia", -15.7939, -47.8828)],
    "India": [("Mumbai", 19.0760, 72.8777), ("Delhi", 28.7041, 77.1025),
              ("Bangalore", 12.9716, 77.5946)],
    "Australia": [("Sydney", -33.8688, 151.2093), ("Melbourne", -37.8136, 144.9631),
                  ("Brisbane", -27.4698, 153.0251)],
}

# ---------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------
AGE_BANDS = [(18, 24, 0.10), (25, 34, 0.22), (35, 44, 0.20), (45, 54, 0.17),
             (55, 64, 0.14), (65, 74, 0.11), (75, 85, 0.06)]
CANADA_CITIZEN_SHARE = 0.70
CITIZENSHIP_OTHER = ["United States", "China", "India", "Philippines", "United Kingdom",
                     "Nigeria", "Pakistan", "Brazil", "France", "Vietnam", "South Korea"]
IMMIGRATION_NON_CITIZEN = ["Permanent Resident", "Work Permit", "Study Permit", "Refugee Claimant"]
IMMIGRATION_NON_CITIZEN_W = [0.40, 0.30, 0.20, 0.10]
ID_DOC_BY_STATUS = {
    "Citizen": ["Driver's License", "Provincial ID"],
    "Permanent Resident": ["PR Card"], "Work Permit": ["Work Permit"],
    "Study Permit": ["Study Permit"], "Refugee Claimant": ["Passport"],
}
PASSPORT_FALLBACK_RATE = 0.15
GENDERS = ["Male", "Female", "Non-Binary", None]
GENDER_W = [0.485, 0.485, 0.01, 0.02]

HOUR_WEIGHTS = [0.3, 0.2, 0.15, 0.15, 0.2, 0.5, 1.2, 2.5, 4, 5, 6, 7, 8, 7, 6, 6,
                7, 8.5, 9, 8, 6.5, 4.5, 2.5, 1]
HOURS = list(range(24))
HOUR_CUM = list(itertools.accumulate(HOUR_WEIGHTS))
ATM_AMOUNTS = [20, 40, 60, 80, 100, 120, 160, 200, 300, 400, 500]
ATM_AMOUNT_W = [8, 12, 10, 8, 14, 4, 5, 12, 6, 3, 2]


# =====================================================================
# Helpers
# =====================================================================
class Pool:
    """Weighted picker over a list of ids."""

    def __init__(self, ids, weights):
        self.ids = list(ids)
        self.cum = list(itertools.accumulate(weights))

    def pick(self):
        return random.choices(self.ids, cum_weights=self.cum, k=1)[0]


def weighted_choice(wdict):
    return random.choices(list(wdict), weights=list(wdict.values()), k=1)[0]


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))


def rand_dt(start, end, hour_cum=HOUR_CUM):
    """Random datetime in [start, end]; hour of day follows hour_cum."""
    if end <= start:
        return start
    days = (end.date() - start.date()).days
    for _ in range(40):
        d = start.date() + dt.timedelta(days=random.randint(0, days))
        h = random.choices(HOURS, cum_weights=hour_cum, k=1)[0]
        c = dt.datetime(d.year, d.month, d.day, h, random.randint(0, 59), random.randint(0, 59))
        if start <= c <= end:
            return c
    return start + dt.timedelta(seconds=random.randint(0, int((end - start).total_seconds())))


def rand_dt_hours(start, end, hours):
    """Random datetime in [start, end] with the hour drawn from `hours`."""
    days = max(0, (end.date() - start.date()).days)
    for _ in range(60):
        d = start.date() + dt.timedelta(days=random.randint(0, days))
        c = dt.datetime(d.year, d.month, d.day, random.choice(hours),
                        random.randint(0, 59), random.randint(0, 59))
        if start <= c <= end:
            return c
    return start


def clamp_latest(end, extra_days, lag_days):
    """Latest start time so the event plus its flag lag stays inside the window."""
    return min(end, WINDOW_END_DT - dt.timedelta(days=extra_days + lag_days))


def lognorm_amount(median, sigma, lo, hi):
    return round(min(max(random.lognormvariate(math.log(median), sigma), lo), hi), 2)


def purchase_amount(vcat):
    med, sig, lo, hi = AMOUNT_PARAMS[vcat]
    return lognorm_amount(med, sig, lo, hi)


def split_sizes(total, sizes, weights):
    out, rem = [], total
    while rem > 0:
        s = random.choices(sizes, weights=weights, k=1)[0]
        if s >= rem or (rem - s) < min(sizes):
            s = rem
        out.append(s)
        rem -= s
    return out


# =====================================================================
# 1. Locations
# =====================================================================
LOC_ROWS = []
CITY_LOC = {}          # (country, city) -> city-level location_id
FSA_LOC = {}           # postal code -> location_id


def add_location(postal, city, province, country, lat, lon):
    lid = len(LOC_ROWS) + 1
    LOC_ROWS.append((lid, postal, city, province, country, lat, lon))
    return lid


CITY_NAMES = [c[0] for c in CANADIAN_CITIES]
CITY_POP = {c[0]: c[4] for c in CANADIAN_CITIES}
CITY_XY = {c[0]: (c[2], c[3]) for c in CANADIAN_CITIES}
CITY_FSAS = {c[0]: c[5] for c in CANADIAN_CITIES}
CITY_POOL = Pool(CITY_NAMES, [CITY_POP[c] for c in CITY_NAMES])

for city, prov, lat, lon, _, _ in CANADIAN_CITIES:
    CITY_LOC[("Canada", city)] = add_location(None, city, prov, "Canada", lat, lon)
for country, cities in FOREIGN_CITIES.items():
    for city, lat, lon in cities:
        CITY_LOC[(country, city)] = add_location(None, city, None, country, lat, lon)
UNKNOWN_LOC = add_location(None, None, None, "Unknown", None, None)
for city, prov, lat, lon, _, fsas in CANADIAN_CITIES:
    for fsa in fsas:
        FSA_LOC[fsa] = add_location(fsa, city, prov, "Canada",
                                    round(lat + random.uniform(-0.04, 0.04), 4),
                                    round(lon + random.uniform(-0.05, 0.05), 4))

NEAR_CITIES, FAR_CITIES = {}, {}
for a in CITY_NAMES:
    NEAR_CITIES[a], FAR_CITIES[a] = [], []
    for b in CITY_NAMES:
        if a == b:
            continue
        d = haversine_km(*CITY_XY[a], *CITY_XY[b])
        if d <= NEAR_KM:
            NEAR_CITIES[a].append(b)
        elif d >= FAR_KM:
            FAR_CITIES[a].append(b)

# =====================================================================
# 2. Vendors
# =====================================================================
VENDOR = {}
VENDOR_ROWS = []
brand_names = list(LOCALIZED_BRANDS)
coverage_queue = [c for c in CITY_NAMES for _ in range(3)]   # >= 3 physical vendors per city
for vid in range(1, N_VENDORS + 1):
    vcat = weighted_choice(VENDOR_CATEGORY_WEIGHTS)
    vtype = "Online" if random.random() < ONLINE_PROB[vcat] else "Physical"
    ca_share = VENDOR_ONLINE_CANADA_SHARE if vtype == "Online" else VENDOR_PHYSICAL_CANADA_SHARE
    if random.random() < ca_share:
        country = "Canada"
        if vtype == "Physical" and coverage_queue:
            city = coverage_queue.pop(0)
        else:
            city = CITY_POOL.pick()
        loc = CITY_LOC[("Canada", city)]
    else:
        rel = dict(OTHER_COUNTRY_REL)
        if vtype == "Physical":
            rel.pop("Unknown")
        country = weighted_choice(rel)
        if country == "Unknown":
            city, loc = None, UNKNOWN_LOC
        else:
            city = random.choice(FOREIGN_CITIES[country])[0]
            loc = CITY_LOC[(country, city)]
    if random.random() < 0.08:
        base = random.choice(brand_names)
        name = LOCALIZED_BRANDS[base].get(country, base)
    else:
        name = fake.company()
    VENDOR[vid] = dict(id=vid, name=name, category=vcat, type=vtype, country=country,
                       city=city, loc=loc, pop=random.lognormvariate(0, 0.9))
    VENDOR_ROWS.append((vid, name, vcat, vtype, loc, random.choice(ACQUIRING_BANKS)))

# a small set of online vendors that fraud rings favour (not marked in the DB)
risky_candidates = [v for v in VENDOR.values() if v["type"] == "Online"
                    and v["category"] in ("Digital Services", "Online Retail", "Electronics")
                    and v["country"] in HIGH_RISK_COUNTRIES]
other_candidates = [v for v in VENDOR.values() if v["type"] == "Online"
                    and v["category"] in ("Digital Services", "Online Retail", "Electronics")
                    and v["country"] not in HIGH_RISK_COUNTRIES and v["country"] != "Canada"]
random.shuffle(risky_candidates)
random.shuffle(other_candidates)
FRAUD_VENDORS = [v["id"] for v in (risky_candidates + other_candidates)[:N_FRAUD_VENDORS]]
for vid in FRAUD_VENDORS:
    VENDOR[vid]["pop"] *= 0.15      # they still get a few legitimate purchases


def make_pool(pred):
    vs = [v for v in VENDOR.values() if pred(v)]
    return Pool([v["id"] for v in vs], [v["pop"] for v in vs])


POOL_ONLINE_ALL = make_pool(lambda v: v["type"] == "Online")
POOL_ONLINE_CA = make_pool(lambda v: v["type"] == "Online" and v["country"] == "Canada")
POOL_ONLINE_FOREIGN = make_pool(lambda v: v["type"] == "Online" and v["country"] != "Canada")
POOL_PHYS_FOREIGN = make_pool(lambda v: v["type"] == "Physical" and v["country"] != "Canada")
POOL_PHYS_CITY = {c: make_pool(lambda v, c=c: v["type"] == "Physical" and v["country"] == "Canada"
                               and v["city"] == c) for c in CITY_NAMES}


def pick_legit_vendor(home_city, force_type=None):
    online = (random.random() < ONLINE_PURCHASE_SHARE) if force_type is None else (force_type == "Online")
    if online:
        pool = POOL_ONLINE_CA if random.random() < ONLINE_CANADA_SHARE else POOL_ONLINE_FOREIGN
        return pool.pick()
    r = random.random()
    if r < PHYS_FOREIGN_SHARE:
        return POOL_PHYS_FOREIGN.pick()
    if r < PHYS_FOREIGN_SHARE + PHYS_FAR_SHARE:
        city = random.choice(FAR_CITIES[home_city])
    elif r < PHYS_FOREIGN_SHARE + PHYS_FAR_SHARE + PHYS_NEAR_SHARE and NEAR_CITIES[home_city]:
        city = random.choice(NEAR_CITIES[home_city])
    else:
        city = home_city
    return POOL_PHYS_CITY[city].pick()


# =====================================================================
# 3. Branches
# =====================================================================
BRANCH_ROWS, BRANCHES_BY_CITY = [], defaultdict(list)
used_names = set()
for bnum in range(1, N_BRANCHES + 1):
    city = CITY_NAMES[bnum - 1] if bnum <= len(CITY_NAMES) else CITY_POOL.pick()
    fsa = random.choice(CITY_FSAS[city])
    size = random.choice(["Small", "Medium", "Large"])
    btype = random.choices(["Full Service", "ATM Only", "Commercial"], weights=[0.6, 0.25, 0.15])[0]
    street = fake.street_name()
    name = f"{city} {street} {btype} Branch"
    n = 2
    while name in used_names:
        name = f"{city} {street} {btype} Branch ({n})"
        n += 1
    used_names.add(name)
    BRANCH_ROWS.append((bnum, name, size, f"{size} {btype.lower()} branch serving the {city} area",
                        btype, FSA_LOC[fsa]))
    BRANCHES_BY_CITY[city].append(bnum)

# =====================================================================
# 4. Customers
# =====================================================================


def pick_age():
    lo, hi, _ = random.choices(AGE_BANDS, weights=[b[2] for b in AGE_BANDS], k=1)[0]
    return random.randint(lo, hi)


def pick_occupation(age):
    if age <= 24:
        w = {"Student": 0.55, "Professional": 0.35, "Self-Employed": 0.10}
    elif age < 55:
        w = {"Professional": 0.72, "Self-Employed": 0.23, "Student": 0.05}
    elif age <= 64:
        w = {"Professional": 0.62, "Self-Employed": 0.20, "Retiree": 0.18}
    else:
        w = {"Retiree": 0.80, "Professional": 0.12, "Self-Employed": 0.08}
    return weighted_choice(w)


NEW_CUSTOMER_IDS = set(random.sample(range(1, N_CUSTOMERS + 1), N_NEW_CUSTOMERS))
CUST = {}
CUSTOMER_ROWS = []
for cid in range(1, N_CUSTOMERS + 1):
    age = pick_age()
    dob = WINDOW_END - dt.timedelta(days=int(age * 365.25) + random.randint(0, 364))
    age = int((WINDOW_END - dob).days // 365.25)
    citizenship = "Canada" if random.random() < CANADA_CITIZEN_SHARE else random.choice(CITIZENSHIP_OTHER)
    status = ("Citizen" if citizenship == "Canada"
              else random.choices(IMMIGRATION_NON_CITIZEN, weights=IMMIGRATION_NON_CITIZEN_W, k=1)[0])
    id_doc = ("Passport" if random.random() < PASSPORT_FALLBACK_RATE
              else random.choice(ID_DOC_BY_STATUS[status]))
    city = CITY_POOL.pick()
    fsa = random.choice(CITY_FSAS[city])
    branch = random.choice(BRANCHES_BY_CITY[city])
    channel = random.choices(["Online", "In Person"], weights=[0.65, 0.35], k=1)[0]
    CUST[cid] = dict(id=cid, age=age, city=city, branch=branch, channel=channel,
                     new=cid in NEW_CUSTOMER_IDS,
                     act=min(max(random.lognormvariate(0, 0.55), 0.3), 3.0),
                     chq=None, sav=None, debit=[], credit=[])
    CUSTOMER_ROWS.append((cid, fake.first_name(), fake.last_name(), dob.isoformat(),
                          random.choices(GENDERS, weights=GENDER_W, k=1)[0], citizenship,
                          FSA_LOC[fsa], fake.street_address(), branch, id_doc,
                          pick_occupation(age), status, channel))

# =====================================================================
# 5. Accounts
# =====================================================================
non_new = [c for c in CUST if not CUST[c]["new"]]
sav_customers = random.sample(non_new, N_SAVINGS)
specs = [(c, 1) for c in range(1, N_CUSTOMERS + 1)] + [(c, 2) for c in sav_customers]
random.shuffle(specs)
ACCT = {}
for aid, (cid, cat) in enumerate(specs, start=1):
    c = CUST[cid]
    if cat == 1 and c["new"]:
        opened = dt.date(2026, 5, 5) + dt.timedelta(days=random.randint(0, 128))   # to Sep 10
    else:
        opened = dt.date(2010, 1, 1) + dt.timedelta(days=random.randint(0, (dt.date(2026, 4, 15) - dt.date(2010, 1, 1)).days))
    ACCT[aid] = dict(id=aid, number=f"AC{aid:08d}", cat=cat, cust=cid, branch=c["branch"],
                     opened=opened, status="Active", new=(cat == 1 and c["new"]),
                     dormant=False, frozen_at=None, debit=None)
    if cat == 1:
        c["chq"] = aid
    else:
        c["sav"] = aid
dormant_ids = random.sample([a for a in ACCT if ACCT[a]["cat"] == 2],
                            int(N_SAVINGS * DORMANT_SAVINGS_SHARE))
for a in dormant_ids:
    ACCT[a]["dormant"] = True
    ACCT[a]["status"] = "Dormant"

# =====================================================================
# 6. Cards
# =====================================================================
CARD = {}
ACCT_DEBIT = {}
card_specs = []                       # (type, customer, account)
for cid, c in CUST.items():
    card_specs.append(("Debit", cid, c["chq"]))
sav_active = [a for a in ACCT if ACCT[a]["cat"] == 2 and not ACCT[a]["dormant"]]
for a in random.sample(sav_active, N_DEBIT_CARDS - N_CUSTOMERS):
    card_specs.append(("Debit", ACCT[a]["cust"], a))
credit_customers = random.sample(list(CUST), 1100)
for i, cid in enumerate(credit_customers):
    card_specs.append(("Credit", cid, CUST[cid]["chq"]))
    if i < N_CREDIT_CARDS - 1100:
        card_specs.append(("Credit", cid, CUST[cid]["chq"]))
assert len(card_specs) == N_CARDS, len(card_specs)
random.shuffle(card_specs)
for card_id, (ctype, cid, aid) in enumerate(card_specs, start=1):
    a = ACCT[aid]
    if a["new"]:
        issue = a["opened"] + dt.timedelta(days=random.randint(0, 3) if ctype == "Debit"
                                           else random.randint(5, 30))
    else:
        issue = dt.date(2022, 11, 1) + dt.timedelta(days=random.randint(0, (dt.date(2026, 4, 30) - dt.date(2022, 11, 1)).days))
        issue = max(issue, a["opened"])
    expiry = dt.date(issue.year + 4, issue.month, 1)
    CARD[card_id] = dict(id=card_id, cust=cid, acct=aid, type=ctype, issue=issue, expiry=expiry,
                         status="Active",
                         limit=(random.choices([1000, 2500, 5000, 7500, 10000, 15000, 25000],
                                               weights=[10, 15, 25, 20, 15, 10, 5], k=1)[0]
                                if ctype == "Credit" else None))
    if ctype == "Debit":
        CUST[cid]["debit"].append(card_id)
        ACCT_DEBIT[aid] = card_id
        if a["cat"] == 1:
            a["debit"] = card_id
    else:
        CUST[cid]["credit"].append(card_id)

# =====================================================================
# 7. Fraud plan, part 1: event specs and account-takeover victims
# =====================================================================
PATTERN_ROWS = {p: int(round(N_FRAUD * s)) for p, s in FRAUD_PATTERN_SHARES.items()}
assert sum(PATTERN_ROWS.values()) == N_FRAUD, PATTERN_ROWS

FRAUD_EVENTS = []


def new_fraud_event(pattern, rows, **extra):
    ev = dict(id=len(FRAUD_EVENTS) + 1, pattern=pattern, rows=rows,
              lag=random.randint(*PATTERN_LAG_DAYS[pattern]))
    ev.update(extra)
    FRAUD_EVENTS.append(ev)
    return ev


for size in split_sizes(PATTERN_ROWS["velocity_burst"], [3, 4, 5, 6], [0.35, 0.30, 0.20, 0.15]):
    new_fraud_event("velocity_burst", [dict(cat="Card Purchase") for _ in range(size)])

n_geo = PATTERN_ROWS["geolocation_anomaly"]
for i in range(n_geo):
    new_fraud_event("geolocation_anomaly", [dict(cat="Card Purchase")],
                    geo_kind="far" if i < int(round(n_geo * 0.55)) else "foreign")

for i in range(PATTERN_ROWS["amount_deviation"]):
    new_fraud_event("amount_deviation",
                    [dict(cat="Card Purchase" if random.random() < 0.70 else "e-Transfer")])

for size in split_sizes(PATTERN_ROWS["account_takeover_drain"], [2, 3, 4], [0.30, 0.45, 0.25]):
    n_atm = random.choice([0, 1, 1, 2]) if size >= 3 else random.choice([0, 1])
    n_atm = min(n_atm, size - 1)
    rows = [dict(cat="e-Transfer", dtype="etransfer") for _ in range(size - n_atm)] + \
           [dict(cat="Withdrawal", dtype="atm") for _ in range(n_atm)]
    new_fraud_event("account_takeover_drain", rows)

for i in range(PATTERN_ROWS["risky_online_vendor"]):
    new_fraud_event("risky_online_vendor", [dict(cat="Card Purchase")])

for size in split_sizes(PATTERN_ROWS["card_testing"], [3, 4, 5], [0.30, 0.40, 0.30]):
    new_fraud_event("card_testing", [dict(cat="Card Purchase") for _ in range(size)])

for i in range(PATTERN_ROWS["odd_hours"]):
    new_fraud_event("odd_hours", [dict(cat="Card Purchase")])

for size in split_sizes(PATTERN_ROWS["new_account_activity"], [1, 2, 3], [0.40, 0.35, 0.25]):
    new_fraud_event("new_account_activity",
                    [dict(cat="Card Purchase" if random.random() < 0.5 else "e-Transfer")
                     for _ in range(size)])

for size in split_sizes(PATTERN_ROWS["senior_scam_transfer"], [1, 2, 3], [0.40, 0.35, 0.25]):
    new_fraud_event("senior_scam_transfer",
                    [dict(cat="e-Transfer" if random.random() < 0.70 else "Bill Payment")
                     for _ in range(size)])

FRAUD_ROWS_BY_CAT = defaultdict(int)
for ev in FRAUD_EVENTS:
    for r in ev["rows"]:
        FRAUD_ROWS_BY_CAT[r["cat"]] += 1
assert sum(FRAUD_ROWS_BY_CAT.values()) == N_FRAUD

# account-takeover victims: old Chequing accounts that get drained at night
takeover_events = [ev for ev in FRAUD_EVENTS if ev["pattern"] == "account_takeover_drain"]
victim_pool = [a for a in ACCT.values() if a["cat"] == 1 and not a["new"] and a["debit"]]
for ev, a in zip(takeover_events, random.sample(victim_pool, len(takeover_events))):
    day = dt.date(2026, 6, 20) + dt.timedelta(days=random.randint(0, 117))      # to Oct 15
    ev["acct"] = a["id"]
    ev["t0"] = dt.datetime(day.year, day.month, day.day, random.randint(0, 4),
                           random.randint(0, 59), random.randint(0, 59))
    a["frozen_at"] = ev["t0"]
    a["status"] = "Frozen"
    CARD[a["debit"]]["status"] = "Blocked"

# =====================================================================
# 8. Spans: when each account / card can be used
# =====================================================================


def acct_span(a):
    start = (dt.datetime.combine(a["opened"] + dt.timedelta(days=1), dt.time.min)
             if a["new"] else WINDOW_START_DT)
    end = a["frozen_at"] - dt.timedelta(minutes=1) if a["frozen_at"] else WINDOW_END_DT
    return start, end


def card_span(c):
    issue = dt.datetime.combine(c["issue"], dt.time.min)
    if c["type"] == "Debit":
        s, e = acct_span(ACCT[c["acct"]])
        return max(s, issue), e
    return max(WINDOW_START_DT, issue), WINDOW_END_DT


def span_seconds(span):
    return max(0.0, (span[1] - span[0]).total_seconds())


FULL_SECONDS = (WINDOW_END_DT - WINDOW_START_DT).total_seconds()

# =====================================================================
# 9. Normal (legitimate) events
# =====================================================================
ALL_EVENTS = []


def make_event(acct_id, cat, when, amount, card_id=None, vendor_id=None, branch=None,
               country="Canada", city=None, kind=None, ledger=True, **extra):
    e = dict(acct=acct_id, cust=ACCT[acct_id]["cust"], cat=cat, dt=when, amount=amount,
             card=card_id, vendor=vendor_id, branch=branch, country=country, city=city,
             kind=kind, ledger=ledger, pattern=None, event=None, balance=None, rate=None,
             paid_card=None)
    e.update(extra)
    return e


def purchase_event(card, when, vid, amount, **extra):
    v = VENDOR[vid]
    return make_event(card["acct"], "Card Purchase", when, -abs(amount), card_id=card["id"],
                      vendor_id=vid, country=v["country"], city=v["city"],
                      ledger=(card["type"] == "Debit"), **extra)


# ---- Card purchases ---------------------------------------------------
debit_ids = [c["id"] for c in CARD.values() if c["type"] == "Debit"
             and not ACCT[c["acct"]]["dormant"]]
credit_ids = [c["id"] for c in CARD.values() if c["type"] == "Credit"]


def card_weight(c, savings_factor):
    w = CUST[c["cust"]]["act"] * span_seconds(card_span(c)) / FULL_SECONDS
    if c["type"] == "Debit" and ACCT[c["acct"]]["cat"] == 2:
        w *= savings_factor
    return w


POOL_DEBIT_PURCH = Pool(debit_ids, [card_weight(CARD[i], 0.12) for i in debit_ids])
POOL_CREDIT_PURCH = Pool(credit_ids, [card_weight(CARD[i], 1.0) for i in credit_ids])
POOL_ATM = Pool(debit_ids, [card_weight(CARD[i], 0.4) for i in debit_ids])

n_purchases = CATEGORY_TARGET["Card Purchase"] - FRAUD_ROWS_BY_CAT["Card Purchase"]
purchases = []
while len(purchases) < n_purchases:
    card = CARD[(POOL_CREDIT_PURCH if random.random() < P_CREDIT_SHARE else POOL_DEBIT_PURCH).pick()]
    start, end = card_span(card)
    when = rand_dt(start, end)
    home = CUST[card["cust"]]["city"]
    vid = pick_legit_vendor(home)
    purchases.append(purchase_event(card, when, vid, purchase_amount(VENDOR[vid]["category"])))
    if random.random() < P_FOLLOWUP:                  # harmless rapid purchases
        t = when
        for _ in range(random.choice([1, 1, 1, 1, 1, 2])):
            if len(purchases) >= n_purchases:
                break
            t = t + dt.timedelta(minutes=random.randint(4, 70))
            if t > end:
                break
            vid2 = vid if random.random() < 0.35 else pick_legit_vendor(home, force_type=VENDOR[vid]["type"])
            purchases.append(purchase_event(card, t, vid2, purchase_amount(VENDOR[vid2]["category"])))
ALL_EVENTS.extend(purchases)

# ---- ATM withdrawals --------------------------------------------------
for _ in range(CATEGORY_TARGET["Withdrawal"] - FRAUD_ROWS_BY_CAT["Withdrawal"]):
    card = CARD[POOL_ATM.pick()]
    a = ACCT[card["acct"]]
    start, end = card_span(card)
    home = CUST[a["cust"]]["city"]
    at_branch = random.random() < 0.35
    amt = -random.choices(ATM_AMOUNTS, weights=ATM_AMOUNT_W, k=1)[0]
    ALL_EVENTS.append(make_event(a["id"], "Withdrawal", rand_dt(start, end), float(amt),
                                 card_id=card["id"], branch=a["branch"] if at_branch else None,
                                 city=home))

# ---- Accounts that can have non-card activity -------------------------
live_accts = [a for a in ACCT.values() if not a["dormant"]]


def acct_weight(a, savings_factor):
    w = CUST[a["cust"]]["act"] * span_seconds(acct_span(a)) / FULL_SECONDS
    return w * (savings_factor if a["cat"] == 2 else 1.0)


# ---- e-Transfers ------------------------------------------------------
pool_et = Pool([a["id"] for a in live_accts], [acct_weight(a, 0.12) for a in live_accts])
for _ in range(CATEGORY_TARGET["e-Transfer"] - FRAUD_ROWS_BY_CAT["e-Transfer"]):
    a = ACCT[pool_et.pick()]
    start, end = acct_span(a)
    outflow = random.random() < (0.55 if a["cat"] == 1 else 0.30)
    amt = lognorm_amount(80, 1.0, 5, 3000)
    ALL_EVENTS.append(make_event(a["id"], "e-Transfer", rand_dt(start, end),
                                 -amt if outflow else amt, city=CUST[a["cust"]]["city"]))

# ---- Credit card payments (Bill Payment rows from Chequing) -----------
credit_charges = defaultdict(float)            # (card, month) -> amount bought
for e in purchases:
    if not e["ledger"]:
        credit_charges[(e["card"], e["dt"].month)] += -e["amount"]

card_payments = defaultdict(list)              # card -> payment events, in date order
for card_id in credit_ids:
    card = CARD[card_id]
    a = ACCT[card["acct"]]
    start, end = acct_span(a)
    due = 0.0
    for m in PAYMENT_MONTHS:
        due += credit_charges[(card_id, m - 1)]
        if due < MIN_PAYMENT_DUE:
            continue
        when = dt.datetime(2026, m, random.randint(3, 25),
                           random.choices(HOURS, cum_weights=HOUR_CUM, k=1)[0],
                           random.randint(0, 59), random.randint(0, 59))
        if not start <= when <= end:           # account not open yet, or frozen
            continue
        frac = 1.0 if random.random() < P_PAY_IN_FULL else random.uniform(*PARTIAL_PAY_RANGE)
        pay = round(due * frac, 2)
        due -= pay
        e = make_event(a["id"], "Bill Payment", when, -pay, city=CUST[a["cust"]]["city"],
                       paid_card=card_id)
        card_payments[card_id].append(e)
        ALL_EVENTS.append(e)
N_CARD_PAYMENTS = sum(len(v) for v in card_payments.values())

# ---- Other bill payments (Chequing only) ------------------------------
chq_live = [a for a in live_accts if a["cat"] == 1]
pool_bill = Pool([a["id"] for a in chq_live], [acct_weight(a, 1.0) for a in chq_live])
n_bills = CATEGORY_TARGET["Bill Payment"] - FRAUD_ROWS_BY_CAT["Bill Payment"] - N_CARD_PAYMENTS
assert n_bills > 0, n_bills
for _ in range(n_bills):
    a = ACCT[pool_bill.pick()]
    start, end = acct_span(a)
    ALL_EVENTS.append(make_event(a["id"], "Bill Payment", rand_dt(start, end),
                                 -lognorm_amount(120, 1.0, 15, 3500), city=CUST[a["cust"]]["city"]))

# ---- Deposits (amounts are scaled to income later) --------------------
n_dep = CATEGORY_TARGET["Deposit"]
dep_counts = {a["id"]: 1 for a in live_accts}                  # everyone gets at least one
pool_dep = Pool([a["id"] for a in live_accts], [acct_weight(a, 0.30) for a in live_accts])
for aid in random.choices(pool_dep.ids, cum_weights=pool_dep.cum, k=n_dep - len(live_accts)):
    dep_counts[aid] += 1
for aid, n in dep_counts.items():
    a = ACCT[aid]
    start, end = acct_span(a)
    n_regular = n
    if a["new"]:                                   # initial deposit on the opening day
        n_regular -= 1
        t0 = dt.datetime.combine(a["opened"], dt.time(random.randint(9, 15), random.randint(0, 59), 0))
        teller = random.random() < 0.5
        ALL_EVENTS.append(make_event(aid, "Deposit", t0, 1.0, kind="initial",
                                     branch=a["branch"] if teller else None,
                                     city=CUST[a["cust"]]["city"]))
    span = (end - start).total_seconds()
    for i in range(n_regular):                     # evenly spaced, like pay days
        frac = (i + random.uniform(0.1, 0.9)) / n_regular
        when = start + dt.timedelta(seconds=span * frac)
        method = random.choices(["direct", "teller", "atm"], weights=[0.78, 0.12, 0.10], k=1)[0]
        card_id, branch = None, None
        if method == "direct":
            when = when.replace(hour=random.randint(0, 5), minute=random.randint(0, 59), second=random.randint(0, 59))
        elif method == "teller":
            when = when.replace(hour=random.randint(9, 16), minute=random.randint(0, 59), second=random.randint(0, 59))
            branch = a["branch"]
        else:                                      # ATM deposit needs a debit card already issued
            dc = ACCT_DEBIT.get(aid)
            if dc and when >= dt.datetime.combine(CARD[dc]["issue"], dt.time.min):
                card_id = dc
                branch = a["branch"] if random.random() < 0.35 else None
            else:
                method = "direct"
        if when < start:
            when = start
        if when > end:
            when = end
        ALL_EVENTS.append(make_event(aid, "Deposit", when, 1.0, card_id=card_id, branch=branch,
                                     city=CUST[a["cust"]]["city"]))

# ---- Interest credits (month-end) -------------------------------------
month_ends = []
d = WINDOW_START
while d <= WINDOW_END:
    month_ends.append(dt.date(d.year, d.month, calendar.monthrange(d.year, d.month)[1]))
    d = (d.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
n_interest = CATEGORY_TARGET["Interest Credit"]
sav_order = [a for a in live_accts if a["cat"] == 2]
chq_order = [a for a in live_accts if a["cat"] == 1]
random.shuffle(chq_order)
interest_events = []
for a in sav_order + chq_order:
    rate = (random.uniform(0.010, 0.030) if a["cat"] == 2 else random.uniform(0.0002, 0.002))
    start, end = acct_span(a)
    for me in month_ends:
        when = dt.datetime(me.year, me.month, me.day, random.randint(0, 2), random.randint(10, 59), 0)
        if when <= start or when > end:
            continue
        if len(interest_events) >= n_interest:
            break
        interest_events.append(make_event(a["id"], "Interest Credit", when, None, kind="interest",
                                          rate=rate, city=CUST[a["cust"]]["city"]))
    if len(interest_events) >= n_interest:
        break
assert len(interest_events) == n_interest, len(interest_events)
ALL_EVENTS.extend(interest_events)

# ---- Scale deposit amounts so income roughly matches spending ----------
by_acct = defaultdict(list)
for e in ALL_EVENTS:
    by_acct[e["acct"]].append(e)
for aid, evs in by_acct.items():
    a = ACCT[aid]
    out = sum(-e["amount"] for e in evs if e["ledger"] and e["amount"] is not None and e["amount"] < 0)
    inflow_other = sum(e["amount"] for e in evs if e["cat"] == "e-Transfer" and e["amount"] > 0)
    deps = [e for e in evs if e["cat"] == "Deposit"]
    rho = random.uniform(0.92, 1.08)
    floor_each = 250 if a["cat"] == 1 else 150
    target = max(0.25 * out, out / rho - inflow_other, floor_each * len(deps))
    ws = [random.uniform(0.85, 1.15) for _ in deps]
    tw = sum(ws)
    for e, w in zip(deps, ws):
        e["amount"] = round(target * w / tw, 2)

# per-account stats used to size "amount deviation" fraud (card payments left out)
ACCT_STATS = {}
for aid, evs in by_acct.items():
    vals = [abs(e["amount"]) for e in evs if e["amount"] is not None and e["paid_card"] is None]
    purch = [abs(e["amount"]) for e in evs if e["cat"] == "Card Purchase"]
    ACCT_STATS[aid] = dict(n=len(vals), mean_all=sum(vals) / max(1, len(vals)),
                           mean_purch=(sum(purch) / len(purch)) if purch else 40.0)

# =====================================================================
# 10. Fraud plan, part 2: place every fraud event
# =====================================================================
FRAUD_ROW_EVENTS = []


def add_fraud_row(ev, when, amount, cat, acct_id, card=None, vid=None, branch=None, city=None,
                  kind=None):
    if card is not None and vid is not None:
        e = purchase_event(card, when, vid, amount)
    else:
        e = make_event(acct_id, cat, when, -abs(amount) if amount is not None else None,
                       card_id=card["id"] if card else None, branch=branch,
                       city=city or CUST[ACCT[acct_id]["cust"]]["city"],
                       ledger=True, kind=kind)
    e["pattern"] = ev["pattern"]
    e["event"] = ev["id"]
    e["fraud_lag"] = ev["lag"]
    FRAUD_ROW_EVENTS.append(e)
    return e


V_DEBIT = [c["id"] for c in CARD.values() if c["type"] == "Debit" and c["status"] == "Active"
           and ACCT[c["acct"]]["status"] == "Active" and span_seconds(card_span(c)) > 30 * 86400]
V_CREDIT = [c["id"] for c in CARD.values() if c["type"] == "Credit"
            and span_seconds(card_span(c)) > 30 * 86400]


def victim_card(p_debit=0.5):
    return CARD[random.choice(V_DEBIT if random.random() < p_debit else V_CREDIT)]


NEW_ONLINE_ACCTS = [x for x in ACCT.values() if x["new"] and CUST[x["cust"]]["channel"] == "Online"]
SENIOR_ACCTS = [x for x in ACCT.values() if x["cat"] == 1 and not x["new"]
                and x["status"] == "Active" and CUST[x["cust"]]["age"] >= 65]
DEV_ACCTS = [x["id"] for x in ACCT.values() if x["cat"] == 1 and x["status"] == "Active"
             and ACCT_STATS.get(x["id"], {}).get("n", 0) >= 15]


for ev in FRAUD_EVENTS:
    p = ev["pattern"]
    lag_max = PATTERN_LAG_DAYS[p][1]
    extra = PATTERN_EVENT_DAYS[p]

    if p == "velocity_burst":
        card = victim_card()
        start, end = card_span(card)
        t0 = rand_dt(start, clamp_latest(end, extra, lag_max))
        window = random.uniform(25, 110)
        offsets = sorted(random.uniform(0, window) for _ in ev["rows"])
        offsets[0] = 0
        for row, off in zip(ev["rows"], offsets):
            vid = POOL_ONLINE_ALL.pick()
            add_fraud_row(ev, t0 + dt.timedelta(minutes=off), lognorm_amount(110, 0.6, 20, 700),
                          "Card Purchase", card["acct"], card=card, vid=vid)

    elif p == "geolocation_anomaly":
        card = victim_card()
        start, end = card_span(card)
        when = rand_dt(start, clamp_latest(end, extra, lag_max))
        home = CUST[card["cust"]]["city"]
        if ev["geo_kind"] == "far":
            vid = POOL_PHYS_CITY[random.choice(FAR_CITIES[home])].pick()
        else:
            vid = POOL_PHYS_FOREIGN.pick()
        amt = purchase_amount(VENDOR[vid]["category"]) * random.uniform(1.0, 2.5)
        add_fraud_row(ev, when, round(amt, 2), "Card Purchase", card["acct"], card=card, vid=vid)

    elif p == "amount_deviation":
        row = ev["rows"][0]
        if row["cat"] == "Card Purchase":
            for _ in range(300):               # need an account with enough history
                card = victim_card()
                aid = card["acct"]
                if ACCT_STATS.get(aid, {}).get("n", 0) >= 15:
                    break
        else:
            card = None
            aid = random.choice(DEV_ACCTS)
        st = ACCT_STATS[aid]
        amount = max(st["mean_all"] * random.uniform(5, 9), st["mean_purch"] * random.uniform(8, 15))
        amount = round(min(max(amount, 400), 8000), 2)
        if card is not None:
            start, end = card_span(card)
            vid = POOL_ONLINE_ALL.pick() if random.random() < 0.6 else \
                POOL_PHYS_CITY[CUST[card["cust"]]["city"]].pick()
            when = rand_dt(start, clamp_latest(end, extra, lag_max))
            add_fraud_row(ev, when, amount, "Card Purchase", aid, card=card, vid=vid)
        else:
            start, end = acct_span(ACCT[aid])
            when = rand_dt(start, clamp_latest(end, extra, lag_max))
            add_fraud_row(ev, when, amount, "e-Transfer", aid)

    elif p == "account_takeover_drain":
        a = ACCT[ev["acct"]]
        t = ev["t0"]
        card_id = a["debit"]
        for row in ev["rows"]:
            e = add_fraud_row(ev, t, None, row["cat"], a["id"],
                              card=CARD[card_id] if row["dtype"] == "atm" else None,
                              kind="drain")
            e["dtype"] = row["dtype"]
            t = t + dt.timedelta(minutes=random.randint(8, 50))

    elif p == "risky_online_vendor":
        card = victim_card()
        start, end = card_span(card)
        when = rand_dt(start, clamp_latest(end, extra, lag_max))
        add_fraud_row(ev, when, lognorm_amount(220, 0.6, 60, 1200), "Card Purchase", card["acct"],
                      card=card, vid=random.choice(FRAUD_VENDORS))

    elif p == "card_testing":
        card = victim_card(0.4)
        start, end = card_span(card)
        t = rand_dt(start, clamp_latest(end, extra, lag_max))
        vid = POOL_ONLINE_ALL.pick()
        n = len(ev["rows"])
        for i in range(n):
            if i < n - 1:
                amt = round(random.uniform(0.5, 4.99), 2)
                t = t + dt.timedelta(minutes=random.randint(1, 8))
            else:
                amt = round(random.uniform(150, 900), 2)
                t = t + dt.timedelta(minutes=random.randint(4, 40))
            add_fraud_row(ev, t, amt, "Card Purchase", card["acct"], card=card, vid=vid)

    elif p == "odd_hours":
        card = victim_card()
        start, end = card_span(card)
        when = rand_dt_hours(start, clamp_latest(end, extra, lag_max), [1, 2, 3, 4])
        if random.random() < 0.70:
            vid = POOL_ONLINE_ALL.pick()
        else:
            vid = POOL_PHYS_CITY[CUST[card["cust"]]["city"]].pick()
        add_fraud_row(ev, when, lognorm_amount(180, 0.7, 40, 1800), "Card Purchase", card["acct"],
                      card=card, vid=vid)

    elif p == "new_account_activity":
        a = random.choice(NEW_ONLINE_ACCTS)
        card = CARD[a["debit"]]
        start, _ = acct_span(a)
        start = max(start, dt.datetime.combine(card["issue"], dt.time.min))
        first = start + dt.timedelta(days=random.uniform(1, 40), hours=random.uniform(0, 12))
        first = min(first, clamp_latest(WINDOW_END_DT, extra, lag_max))
        t = max(first, start)
        for row in ev["rows"]:
            if row["cat"] == "Card Purchase":
                add_fraud_row(ev, t, round(random.uniform(300, 2500), 2), "Card Purchase", a["id"],
                              card=card, vid=POOL_ONLINE_ALL.pick())
            else:
                add_fraud_row(ev, t, round(random.uniform(500, 3000), 2), "e-Transfer", a["id"])
            t = t + dt.timedelta(days=random.uniform(0.2, 4), hours=random.uniform(0, 6))

    elif p == "senior_scam_transfer":
        a = random.choice(SENIOR_ACCTS)
        start, end = acct_span(a)
        n = len(ev["rows"])
        t = rand_dt_hours(start, clamp_latest(end, 12 * (n - 1) + 1, lag_max), list(range(9, 18)))
        for row in ev["rows"]:
            if row["cat"] == "e-Transfer":
                amt = round(random.uniform(1200, 6000), 2)
            else:
                amt = round(random.uniform(800, 4000), 2)
            add_fraud_row(ev, t, amt, row["cat"], a["id"])
            t = t + dt.timedelta(days=random.uniform(1, 12))
            t = t.replace(hour=random.randint(9, 17))

ALL_EVENTS.extend(FRAUD_ROW_EVENTS)

# fraud charges on credit cards are billed too: add them to the next payment
for e in FRAUD_ROW_EVENTS:
    if not e["ledger"]:
        for pay in card_payments[e["card"]]:
            if pay["dt"].month > e["dt"].month:
                pay["amount"] = round(pay["amount"] + e["amount"], 2)   # both negative
                break

# =====================================================================
# 11. Running ledger: opening balances, balance_after, drain amounts
# =====================================================================
by_acct = defaultdict(list)
for e in ALL_EVENTS:
    by_acct[e["acct"]].append(e)
SNAP = {}          # account -> list of (month_end_date, balance)

for aid, a in ACCT.items():
    evs = sorted(by_acct.get(aid, []), key=lambda e: e["dt"])
    ledger = [e for e in evs if e["ledger"]]
    base = (random.lognormvariate(math.log(1800), 0.9) if a["cat"] == 1
            else random.lognormvariate(math.log(9000), 1.0))
    base = min(max(base, 150), 120000)
    buffer = random.uniform(40, 250)

    prefix, cum_min, cum_at_drain = 0.0, 0.0, None
    for e in ledger:
        if e["kind"] == "drain":
            if cum_at_drain is None:
                cum_at_drain = prefix
            continue
        if e["kind"] == "interest":
            continue
        prefix += e["amount"]
        cum_min = min(cum_min, prefix)

    if a["new"]:
        first = ledger[0]
        assert first["kind"] == "initial", (aid, first["kind"])
        deficit = max(0.0, buffer - cum_min)
        first["amount"] = round(first["amount"] + deficit + random.uniform(0, 400), 2)
        opening = 0.0
    else:
        opening = max(base, buffer - cum_min)
        if cum_at_drain is not None:
            target = random.uniform(1800, 7000)
            opening = max(opening, target - cum_at_drain)
        opening = round(opening, 2)

    bal = opening
    drain_done = False
    for e in ledger:
        if e["kind"] == "interest":
            e["amount"] = round(max(0.01, bal * e["rate"] / 12), 2)
        elif e["kind"] == "drain" and not drain_done:
            drain_done = True
            rows = [x for x in ledger if x["kind"] == "drain"]
            total = bal * random.uniform(0.72, 0.93)
            atm_rows = [x for x in rows if x["dtype"] == "atm"]
            et_rows = [x for x in rows if x["dtype"] == "etransfer"]
            used = 0.0
            for x in atm_rows:
                amt = min(1000, max(100, int(total * random.uniform(0.12, 0.30) // 20) * 20))
                x["amount"] = -float(amt)
                used += amt
            rest = total - used
            ws = [random.uniform(0.5, 1.5) for _ in et_rows]
            acc = 0.0
            for i, (x, w) in enumerate(zip(et_rows, ws)):
                amt = round(rest * w / sum(ws), 2) if i < len(et_rows) - 1 else round(rest - acc, 2)
                x["amount"] = -amt
                acc += amt
        bal = round(bal + e["amount"], 2)
        e["balance"] = bal
        assert bal >= 0, (aid, e["cat"], e["dt"], bal)

    # month-end snapshots
    snaps = []
    for me in month_ends:
        me_end = dt.datetime(me.year, me.month, me.day, 23, 59, 59)
        if a["new"] and dt.datetime.combine(a["opened"], dt.time.min) > me_end:
            continue
        b = opening
        for e in ledger:
            if e["dt"] <= me_end:
                b = e["balance"]
            else:
                break
        snaps.append((me.isoformat(), b))
    SNAP[aid] = snaps

# =====================================================================
# 12. Credit card ledger: available credit after each credit purchase
#     (every card starts the window with nothing owed)
# =====================================================================
card_activity = defaultdict(list)
for e in ALL_EVENTS:
    if not e["ledger"]:                          # credit card purchase
        card_activity[e["card"]].append(e)
    elif e["paid_card"] is not None:             # payment toward a card
        card_activity[e["paid_card"]].append(e)

N_LIMITS_RAISED = 0
for card_id in credit_ids:
    card = CARD[card_id]
    evs = sorted(card_activity[card_id], key=lambda e: e["dt"])
    owed, peak = 0.0, 0.0
    for e in evs:
        # a purchase (negative amount) raises what is owed; a payment lowers it
        owed += -e["amount"] if e["paid_card"] is None else e["amount"]
        peak = max(peak, owed)
    if peak > card["limit"]:                     # no card may go over its limit
        card["limit"] = next(t for t in LIMIT_TIERS if t >= peak * 1.05)
        N_LIMITS_RAISED += 1
    owed = 0.0
    for e in evs:
        if e["paid_card"] is None:
            owed = round(owed - e["amount"], 2)
            e["balance"] = round(card["limit"] - owed, 2)    # available credit
        else:
            owed = round(owed + e["amount"], 2)  # payment row keeps the Chequing balance

# =====================================================================
# 13. Assign transaction ids (chronological) and write the database
# =====================================================================
ALL_EVENTS.sort(key=lambda e: (e["dt"], e["acct"]))
assert len(ALL_EVENTS) == N_TRANSACTIONS, len(ALL_EVENTS)

if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
with open(SCHEMA_PATH, encoding="utf-8") as f:
    cur.executescript(f.read())

cur.executemany("INSERT INTO location VALUES (?,?,?,?,?,?,?)", LOC_ROWS)
cur.executemany("INSERT INTO account_category VALUES (?,?)", [(1, "Chequing"), (2, "Savings")])
cur.executemany("INSERT INTO transaction_category VALUES (?,?)",
                [(i, n) for n, i in CAT_ID.items()])
cur.executemany("INSERT INTO vendor VALUES (?,?,?,?,?,?)", VENDOR_ROWS)
cur.executemany("INSERT INTO branch VALUES (?,?,?,?,?,?)", BRANCH_ROWS)
cur.executemany("INSERT INTO customer VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", CUSTOMER_ROWS)
cur.executemany("INSERT INTO account VALUES (?,?,?,?,?,?,?)",
                [(a["id"], a["number"], a["cat"], a["cust"], a["branch"], a["opened"].isoformat(),
                  a["status"]) for a in ACCT.values()])
cur.executemany("INSERT INTO card VALUES (?,?,?,?,?,?,?,?,?)",
                [(c["id"], c["cust"], c["acct"], c["type"],
                  f"**** **** **** {random.randint(1000, 9999)}", c["limit"],
                  c["issue"].isoformat(), c["expiry"].isoformat(), c["status"])
                 for c in CARD.values()])

txn_rows, fraud_rows, key_rows = [], [], []
for tid, e in enumerate(ALL_EVENTS, start=1):
    txn_rows.append((tid, e["acct"], e["cust"], e["card"], e["vendor"], CAT_ID[e["cat"]],
                     e["branch"], e["dt"].strftime("%Y-%m-%d"), e["dt"].strftime("%H:%M:%S"),
                     e["country"], e["city"], round(e["amount"], 2), e["balance"],
                     e["paid_card"]))
    if e["pattern"]:
        lo, hi = PATTERN_RISK_RANGE[e["pattern"]]
        flag = e["dt"].date() + dt.timedelta(days=e["fraud_lag"])
        assert flag <= WINDOW_END, (e["pattern"], e["dt"], flag)
        fraud_rows.append((len(fraud_rows) + 1, tid, random.randint(lo, hi), flag.isoformat()))
        key_rows.append((tid, e["pattern"], e["event"]))
cur.executemany("INSERT INTO customer_transactions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", txn_rows)
cur.executemany("INSERT INTO fraud_transaction VALUES (?,?,?,?)", fraud_rows)
cur.executemany("INSERT INTO account_balances VALUES (?,?,?)",
                [(aid, d, b) for aid, snaps in SNAP.items() for d, b in snaps])
conn.commit()

with open(ANSWER_KEY_PATH, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["transaction_id", "fraud_pattern", "fraud_event_id"])
    w.writerows(key_rows)

# =====================================================================
# 14. Report
# =====================================================================


def q(sql):
    return cur.execute(sql).fetchall()


print("Row counts:")
for t in ["location", "account_category", "transaction_category", "vendor", "branch", "customer",
          "account", "card", "customer_transactions", "account_balances", "fraud_transaction"]:
    print(f"  {t}: {q(f'SELECT COUNT(*) FROM {t}')[0][0]}")
print("\nForeign key violations:", len(q("PRAGMA foreign_key_check")))
print("Rows with empty balance_after:",
      q("SELECT COUNT(*) FROM customer_transactions WHERE balance_after IS NULL")[0][0])
print("Negative balance_after:",
      q("SELECT COUNT(*) FROM customer_transactions WHERE balance_after < 0")[0][0])
print("Credit card payments:", N_CARD_PAYMENTS)
print("Credit limits raised:", N_LIMITS_RAISED)
print("\nFraud rows by pattern:")
for p, n in Counter(k[1] for k in key_rows).most_common():
    print(f"  {p}: {n} ({n / N_FRAUD:.1%})")
conn.close()
print(f"\nDone. Database: {DB_PATH}   Answer key: {ANSWER_KEY_PATH}")
