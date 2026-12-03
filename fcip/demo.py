"""Deterministic SYNTHETIC demo data with planted patterns. All records are simulated."""
import random, csv, io, datetime as dt
def generate(seed=7):
    r = random.Random(seed); t0 = dt.datetime(2026, 1, 1); rows = []; n = [0]
    def add(a, b, amt, minutes, dev=None, ip=None, fraud=0):
        n[0] += 1; rows.append([f"T{n[0]:05d}", a, b, round(amt, 2), (t0 + dt.timedelta(minutes=minutes)).isoformat(), "TRANSFER", dev, ip, fraud])
    accts = [f"ACC{i:03d}" for i in range(120)]
    for a in accts: pass
    fav = {a: r.sample([x for x in accts if x != a], 5) for a in accts}   # each customer has a few usual counterparties
    for _ in range(1400):
        a = r.choice(accts); add(a, r.choice(fav[a]), r.lognormvariate(6, .8), r.randint(0, 43000), f"D{accts.index(a)}", f"10.0.{accts.index(a)%50}.{r.randint(1,250)}")
    for i in range(5): add("SMURF01", f"ACC{r.randint(0,119):03d}", r.uniform(9000, 9900), 5000 + i * 300, "DSM", "10.9.9.9", 1)   # structuring
    for a, b in (("CYC_A", "CYC_B"), ("CYC_B", "CYC_C"), ("CYC_C", "CYC_A")): add(a, b, 8000, 9000 + len(rows), None, None, 1)  # circular
    add("ACC010", "L1", 25000, 20000, "D10", "10.0.10.5", 1); add("L1", "L2", 24500, 20010, None, None, 1); add("L2", "L3", 24000, 20020, None, None, 1); add("L3", "ACC077", 23500, 20030, None, None, 1)  # layering
    for i in range(4): add(f"RING{i}", f"ACC{r.randint(0,119):03d}", r.uniform(500, 2500), 30000 + i * 50, "DEV_RING", "10.7.7.7", 1)  # shared device
    for i in range(8): add("BURST01", f"ACC{r.randint(0,119):03d}", r.uniform(100, 400), 35000 + i * 4, "DBU", "10.8.8.8", 1)  # velocity
    s = io.StringIO(); w = csv.writer(s); w.writerow(["TransactionID", "nameOrig", "nameDest", "Amount", "Timestamp", "Type", "device_id", "ip_address", "is_fraud"])
    w.writerows(rows); return s.getvalue()
