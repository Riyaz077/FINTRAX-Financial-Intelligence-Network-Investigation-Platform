"""Hybrid detection: traceable rules + graph cycles + IsolationForest. Scores are heuristic risk scores, NOT fraud probabilities."""
import numpy as np, pandas as pd
from . import graph as G
DEFAULTS = dict(structuring_threshold=10000, structuring_min=3, velocity_n=6, velocity_window=3600, passthrough_ratio=0.8,
                passthrough_window=3600, passthrough_min_amount=1000, shared_min=3, cycle_max=4, anomaly_contamination=0.03, cycle_window=86400, cycle_retention=0.8)
WEIGHTS = dict(structuring=30, velocity=30, passthrough=30, circular=35, shared_device=25, shared_ip=15, anomaly=15)
def F(entity, rule, text, txns, detail=None):
    return dict(entity=entity, rule=rule, text=text, txns=[str(t) for t in list(txns)[:50]], detail=detail or {})
def structuring(df, p):
    T = p["structuring_threshold"]; b = df[(df.amount >= .85 * T) & (df.amount < T)]
    for a, g in b.groupby("src"):
        if len(g) >= p["structuring_min"]:
            yield F(a, "structuring", f"Possible structuring: {len(g)} transfers between {.85*T:,.0f} and {T:,.0f} (just under the {T:,.0f} threshold), total {g.amount.sum():,.2f}.", g.txn_id)
def velocity(df, p):
    n = p["velocity_n"]
    for a, g in df.dropna(subset=["ts"]).sort_values("ts").groupby("src"):
        t = g.ts.values
        if len(t) < n: continue
        ok = (t[n - 1:] - t[:len(t) - n + 1]) <= p["velocity_window"]
        if ok.any():
            i = int(np.argmax(ok)); yield F(a, "velocity", f"{n} outgoing transfers within {p['velocity_window']//60} minutes.", g.txn_id.iloc[i:i + n])
def passthrough(df, p):
    d = df.dropna(subset=["ts"]).sort_values("ts"); out = {a: g for a, g in d.groupby("src")}
    for a, gin in d.groupby("dst"):
        go = out.get(a)
        if go is None: continue
        ot = go.ts.values; cs = np.concatenate([[0], np.cumsum(go.amount.values)]); hits = []
        for r in gin.itertuples():
            if r.amount < p["passthrough_min_amount"]: continue
            lo = np.searchsorted(ot, r.ts, "left"); hi = np.searchsorted(ot, r.ts + p["passthrough_window"], "right")
            if cs[hi] - cs[lo] >= p["passthrough_ratio"] * r.amount: hits.append((r.txn_id, r.amount, cs[hi] - cs[lo]))
        if hits:
            yield F(a, "passthrough", f"{len(hits)} inbound transfer(s) (e.g. {hits[0][1]:,.2f}) were followed within {p['passthrough_window']//60} minutes by outflows of at least {int(p['passthrough_ratio']*100)}% of the amount ({hits[0][2]:,.2f}).", [h[0] for h in hits])
def _chain(E, cyc, p):
    """A cycle only counts if some time-ordered chain of real transactions returns value to its origin
    (each hop after the previous, within the window, amount within +/-(1-cycle_retention) of the previous hop)."""
    n = len(cyc)
    for r in range(n):
        c = cyc[r:] + cyc[:r]; edges = list(zip(c, c[1:] + c[:1]))
        for t0, a0, i0 in E[edges[0]][:20]:
            pt, pa, ids, ok = t0, a0, [i0], True
            for e in edges[1:]:
                nxt = next(((t, a, i) for t, a, i in E[e] if (pd.isna(t) or pd.isna(pt) or (pt <= t <= pt + p["cycle_window"])) and p["cycle_retention"] * pa <= a <= pa / p["cycle_retention"]), None)
                if not nxt: ok = False; break
                pt, pa = nxt[0], nxt[1]; ids.append(nxt[2])
            if ok: return ids
    return None
def circular(df, g, p):
    E = {k: sorted(zip(x.ts, x.amount, x.txn_id), key=lambda v: (pd.isna(v[0]), v[0])) for k, x in df.groupby(["src", "dst"])}
    for cyc in G.cycles(g, p["cycle_max"]):
        ids = _chain(E, cyc, p)
        if ids:
            for a in cyc: yield F(a, "circular", f"Time-ordered round trip: funds left and returned to origin via {' -> '.join(cyc + [cyc[0]])} within {p['cycle_window']//86400} days, with each hop within {int((1-p['cycle_retention'])*100)}% of the previous amount.", ids, {"cycle": cyc})
def shared(df, col, rule, p):
    if col not in df or df[col].isna().all(): return
    for k, g in df.dropna(subset=[col]).groupby(col):
        accts = sorted(set(g.src))
        if len(accts) >= p["shared_min"]:
            for a in accts: yield F(a, rule, f"{col} '{k}' is used by {len(accts)} sending accounts ({', '.join(accts[:6])}).", g.txn_id, {"identifier": k, "accounts": accts})
def anomaly(df, p):
    from sklearn.ensemble import IsolationForest
    o = df.groupby("src").agg(out_n=("amount", "size"), out_sum=("amount", "sum"), out_mean=("amount", "mean"), cp=("dst", "nunique"))
    i = df.groupby("dst").agg(in_n=("amount", "size"), in_sum=("amount", "sum")); X = o.join(i, how="outer").fillna(0)
    if len(X) < 30: return [], "Isolation Forest skipped: fewer than 30 accounts."
    m = IsolationForest(n_estimators=200, contamination=p["anomaly_contamination"], random_state=7).fit(X.values)
    s = -m.score_samples(X.values); nrm = (s - s.min()) / (np.ptp(s) or 1); med = X.median(); mad = (X - med).abs().median().replace(0, 1); fs = []
    for k, acct in enumerate(X.index):
        if m.predict(X.values[k:k + 1])[0] != -1: continue
        z = ((X.loc[acct] - med) / mad); top = z.abs().sort_values(ascending=False).index[:2]
        txt = "; ".join(f"{c}={X.loc[acct, c]:,.2f} vs median {med[c]:,.2f}" for c in top)
        fs.append(F(acct, "anomaly", f"Behaviour is statistically unusual versus other accounts (uncalibrated anomaly score {s[k]:.3f}). Largest deviations: {txt}.", [], {"anomaly_score": float(s[k]), "norm": float(nrm[k])}))
    return fs, ""
def severity(s): return "Critical" if s >= 80 else "High" if s >= 60 else "Medium" if s >= 40 else "Low"
def run(df, g, params=None):
    p = {**DEFAULTS, **(params or {})}; fs = []; notes = []
    if df.empty: return {"scores": {}, "findings": [], "notes": ["Dataset has no valid transactions."], "params": p}
    fs += structuring(df, p); fs += circular(df, g, p)
    if df.ts.notna().any(): fs += velocity(df, p); fs += passthrough(df, p)
    else: notes.append("No timestamps: velocity and pass-through rules not run.")
    fs += shared(df, "device", "shared_device", p); fs += shared(df, "ip", "shared_ip", p)
    a, note = anomaly(df, p); fs += a
    if note: notes.append(note)
    scores = {}
    for f in fs:
        s = scores.setdefault(f["entity"], {"score": 0.0, "rules": {}, "findings": []})
        w = WEIGHTS[f["rule"]] * ((0.5 + 0.5 * f["detail"]["norm"]) if f["rule"] == "anomaly" else 1)
        if f["rule"] not in s["rules"]: s["rules"][f["rule"]] = round(w, 1); s["score"] = min(100.0, s["score"] + w)
        s["findings"].append(f)
    for e, s in scores.items():
        s["score"] = round(s["score"], 1); s["severity"] = severity(s["score"])
        s["explanation"] = (f"Risk score {s['score']}/100 ({s['severity']}) - a rule-weighted heuristic, not a fraud probability. Observed: " +
                            " ".join(dict((f["rule"], f["text"]) for f in s["findings"]).values()) + " Human review is required before any conclusion.")
    return {"scores": scores, "findings": fs, "notes": notes, "params": p}
