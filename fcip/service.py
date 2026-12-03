"""Dataset context cache, detection->alert pipeline, KPIs."""
import json, time, threading
from . import db, ingest, graph, detect
_cache, _lock = {}, threading.Lock()
def ctx(ds):
    with _lock:
        if ds not in _cache:
            df = ingest.load_tx(ds); _cache[ds] = {"df": df, "g": graph.build(df)}
        return _cache[ds]
def alert_scores(ds):
    return {a["entity"]: {"score": a["score"], "rules": json.loads(a["rules"])} for a in db.q("SELECT entity,score,rules FROM alerts WHERE dataset_id=?", (ds,))}
def run_detection(ds, params=None, user="system"):
    c = ctx(ds); res = detect.run(c["df"], c["g"], params); new = upd = 0; now = time.time()
    for ent, s in res["scores"].items():
        if s["score"] < 30: continue
        ev = sorted({t for f in s["findings"] for t in f["txns"]})[:100]; row = db.q("SELECT id,status FROM alerts WHERE dataset_id=? AND entity=?", (ds, ent))
        args = (s["score"], s["severity"], json.dumps(s["rules"]), s["explanation"], json.dumps({"txns": ev, "findings": [{k: f[k] for k in ("rule", "text", "detail")} for f in s["findings"]][:20]}))
        if row:  # duplicate suppression: refresh existing alert, never create a second one
            if row[0]["status"] in ("New", "Acknowledged"): db.x("UPDATE alerts SET score=?,severity=?,rules=?,explanation=?,evidence=?,updated=? WHERE id=?", args + (now, row[0]["id"]))
            upd += 1
        else: db.x("INSERT INTO alerts(dataset_id,entity,score,severity,rules,explanation,evidence,created,updated) VALUES(?,?,?,?,?,?,?,?,?)", (ds, ent) + args + (now, now)); new += 1
    db.audit(user, "detection_run", f"dataset {ds}: {new} new, {upd} refreshed alerts")
    return {"new_alerts": new, "refreshed_alerts": upd, "notes": res["notes"], "params": res["params"]}
def kpis(ds):
    c = ctx(ds); df = c["df"]; al = db.q("SELECT entity,severity,evidence,status FROM alerts WHERE dataset_id=?", (ds,))
    cases = db.q("SELECT status,created,resolved FROM cases WHERE dataset_id=?", (ds,)); cited = {t for a in al for t in json.loads(a["evidence"])["txns"]}
    done = [x["resolved"] - x["created"] for x in cases if x["resolved"]]; out = {
        "transactions": len(df), "total_value": round(float(df.amount.sum()), 2) if len(df) else 0, "accounts": c["g"].number_of_nodes(),
        "alerts": len(al), "alerts_by_severity": {s: sum(1 for a in al if a["severity"] == s) for s in ("Critical", "High", "Medium", "Low")},
        "flagged_accounts": len(al), "cases_by_status": {s: sum(1 for x in cases if x["status"] == s) for s in {x["status"] for x in cases}},
        "backlog": sum(1 for x in cases if x["status"] not in ("Resolved", "Closed")), "avg_resolution_hours": round(sum(done) / len(done) / 3600, 2) if done else None,
        "exposure_cited_by_alerts": round(float(df[df.txn_id.isin(cited)].amount.sum()), 2) if len(df) else 0,
        "exposure_note": "Value of transactions cited as alert evidence. Not confirmed loss.", "detection_rate": None}
    if len(df) and df.label.notna().any():
        pos = df[df.label.astype(str).str.lower().isin(["1", "true", "yes", "fraud"])]; truth = set(pos.src) | set(pos.dst); flagged = {a["entity"] for a in al}
        out["detection_rate"] = {"recall": round(len(truth & flagged) / len(truth), 3) if truth else None, "precision": round(len(truth & flagged) / len(flagged), 3) if flagged else None,
                                 "basis": "account-level vs supplied label column (synthetic labels in demo data)"}
    return out
def account(ds, acct):
    c = ctx(ds); df = c["df"]
    if acct not in c["g"]: raise KeyError(acct)
    tx = df[(df.src == acct) | (df.dst == acct)].sort_values("ts", na_position="last"); al = db.q("SELECT * FROM alerts WHERE dataset_id=? AND entity=?", (ds, acct))
    return {"id": acct, "sent": round(float(df[df.src == acct].amount.sum()), 2), "received": round(float(df[df.dst == acct].amount.sum()), 2),
            "counterparties": len(set(tx.src) | set(tx.dst)) - 1, "alert": al[0] if al else None, "transactions": tx.head(200).where(tx.head(200).notna(), None).to_dict("records")}
