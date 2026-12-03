"""Schema-flexible ingestion: auto column mapping, validation, nothing silently dropped."""
import io, os, re, json, time
import pandas as pd
from . import db
MAX_BYTES = 50 * 1024 * 1024
EXT = {".csv", ".txt", ".json", ".jsonl", ".xlsx"}
ALIASES = {
 "txn_id": ["transactionid", "txnid", "txid", "transid", "id", "transactionref"],
 "src": ["sender", "senderaccount", "source", "from", "fromaccount", "nameorig", "origin", "payer", "src", "accountfrom", "orig", "originator"],
 "dst": ["receiver", "receiveraccount", "destination", "to", "toaccount", "namedest", "beneficiary", "payee", "dst", "accountto", "dest"],
 "amount": ["amount", "amt", "value", "transactionamount", "amountusd"],
 "ts": ["timestamp", "time", "date", "datetime", "transactiondate", "ts"],
 "type": ["type", "transactiontype", "txntype"],
 "device": ["device", "deviceid"], "ip": ["ip", "ipaddress"],
 "label": ["isfraud", "fraud", "label", "issuspicious", "issimulatedfraud"]}
REQUIRED = ("src", "dst", "amount")
def norm(s): return re.sub(r"[^a-z0-9]", "", str(s).lower())
def read_frame(name, data):
    ext = os.path.splitext(name)[1].lower()
    if len(data) > MAX_BYTES: raise ValueError("File exceeds the 50 MB upload limit.")
    if ext not in EXT: raise ValueError(f"Unsupported file type '{ext}'. Supported: {sorted(EXT)}")
    if ext in (".csv", ".txt"): return pd.read_csv(io.BytesIO(data), dtype=str, sep=None, engine="python")
    if ext == ".xlsx": return pd.read_excel(io.BytesIO(data), dtype=str)
    if ext == ".jsonl": return pd.DataFrame([json.loads(l) for l in data.decode().splitlines() if l.strip()])
    obj = json.loads(data.decode()); return pd.DataFrame(obj if isinstance(obj, list) else obj.get("records", []))
def discover(df, override=None):
    cols = {norm(c): c for c in df.columns}; m = dict(override or {})
    for k, al in ALIASES.items():
        if k in m: continue
        for a in al:
            if a in cols: m[k] = cols[a]; break
    return m
def _n(v): return None if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
def ingest(name, data, override=None, user="system", simulated=False):
    df = read_frame(name, data); m = discover(df, override)
    miss = [k for k in REQUIRED if k not in m]
    if miss: raise ValueError(f"Cannot map required fields {miss}. Columns found: {list(df.columns)}. Supply a mapping, e.g. {{'src':'<column>'}}.")
    w = pd.DataFrame({k: df[c] for k, c in m.items()}); w["row_no"] = range(2, len(w) + 2)
    amt = pd.to_numeric(w.amount, errors="coerce"); reasons = {}
    def bad(mask, why):
        for i in w.index[mask & ~w.index.isin(list(reasons))]: reasons[i] = why
    bad(w.src.isna() | (w.src.astype(str).str.strip() == ""), "missing sender account")
    bad(w.dst.isna() | (w.dst.astype(str).str.strip() == ""), "missing receiver account")
    bad(amt.isna(), "amount is not numeric"); bad(amt <= 0, "amount is zero or negative")
    warnings = []
    if "txn_id" in w: bad(w.txn_id.notna() & w.txn_id.duplicated(keep="first"), "duplicate transaction id")
    else:
        w["txn_id"] = ["R%d" % n for n in w.row_no]; warnings.append("No transaction-id column mapped: row-number identifiers (R<row>) were assigned.")
    ok = w[~w.index.isin(list(reasons))].copy(); ok["amount"] = amt[ok.index]
    for c in ("src", "dst"): ok[c] = ok[c].astype(str).str.strip()
    if "ts" in ok:
        t = pd.to_datetime(ok.ts, errors="coerce", utc=True, format="mixed"); nb = int(t.isna().sum())
        if nb: warnings.append(f"{nb} timestamps could not be parsed; those rows are kept without time.")
        ok["ts"] = (t - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds()
    for c in ("ts", "type", "device", "ip", "label"):
        if c not in ok: ok[c] = None
    cap = {"temporal": ("ts" in m and bool(ok.ts.notna().any()), "needs a parseable timestamp column: velocity and pass-through detection and timeline are unavailable"),
           "shared_device": ("device" in m, "needs a device column: shared-device detection unavailable"),
           "shared_ip": ("ip" in m, "needs an IP column: shared-IP detection unavailable"),
           "labels": ("label" in m, "no label column: precision/recall cannot be computed")}
    capabilities = {k: {"available": bool(v[0]), "note": "" if v[0] else v[1]} for k, v in cap.items()}
    n, nv = len(w), len(ok); ver = len(db.q("SELECT 1 FROM datasets WHERE name=?", (name,))) + 1
    did = db.x("INSERT INTO datasets(name,version,created,n_total,n_valid,n_rejected,quality,mapping,capabilities,warnings,simulated) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
               (name, ver, time.time(), n, nv, n - nv, round(100 * nv / n, 1) if n else 0, json.dumps(m), json.dumps(capabilities), json.dumps(warnings), int(simulated)))
    c = db.conn()
    try:
        c.executemany("INSERT INTO transactions(dataset_id,txn_id,src,dst,amount,ts,type,device,ip,label) VALUES(?,?,?,?,?,?,?,?,?,?)",
            [(did, str(r.txn_id), r.src, r.dst, float(r.amount), None if pd.isna(r.ts) else float(r.ts), _n(r.type), _n(r.device), _n(r.ip), _n(r.label)) for r in ok.itertuples()])
        c.executemany("INSERT INTO rejects(dataset_id,row_no,reason,raw) VALUES(?,?,?,?)",
            [(did, int(w.row_no[i]), why, json.dumps({k: str(v) for k, v in df.loc[i].items()})[:1000]) for i, why in reasons.items()])
        c.commit()
    finally: c.close()
    db.audit(user, "dataset_ingested", f"{name} v{ver}: {nv}/{n} valid")
    return db.q("SELECT * FROM datasets WHERE id=?", (did,))[0]
def load_tx(dataset_id):
    df = pd.DataFrame(db.q("SELECT txn_id,src,dst,amount,ts,type,device,ip,label FROM transactions WHERE dataset_id=?", (dataset_id,)))
    return df if len(df) else pd.DataFrame(columns=["txn_id", "src", "dst", "amount", "ts", "type", "device", "ip", "label"])
