"""Local, rule-based, evidence-grounded assistant. No LLM; every answer is computed from stored data."""
import re, json
from . import service, graph, db
HELP = "I can answer (from your data only): 'why was ACC010 flagged', 'connected accounts of L1', 'top risk accounts', 'find suspicious communities', 'trace funds from ACC010 to ACC077'."
def ask(ds, q):
    c = service.ctx(ds); g = c["g"]; ql = q.lower(); ids = [n for n in g if re.search(r"(?<![A-Za-z0-9_])" + re.escape(n) + r"(?![A-Za-z0-9_])", q, re.I)]
    if not g.number_of_nodes(): return {"text": "No graph data in this dataset.", "data": None}
    if "trace" in ql and len(ids) >= 2:
        p = graph.trace(g, ids[0], ids[1]); return {"text": (f"Found {len(p)} path(s) from {ids[0]} to {ids[1]}; shortest has {p[0]['hops']} hops: {' -> '.join(p[0]['path'])}." if p else f"No directed path (<=5 hops) from {ids[0]} to {ids[1]} exists in the data."), "data": p}
    if ids and ("why" in ql or "explain" in ql or "flag" in ql):
        a = db.q("SELECT explanation FROM alerts WHERE dataset_id=? AND entity=?", (ds, ids[0]))
        return {"text": a[0]["explanation"] if a else f"{ids[0]} has no alert. Run detection first, or it was not flagged by any rule.", "data": None}
    if ids and ("connect" in ql or "neighbor" in ql or "related" in ql):
        nb = graph.neighborhood(g, ids[0], 1); o = [n["id"] for n in nb["nodes"] if n["id"] != ids[0]]; return {"text": f"{ids[0]} is directly connected to {len(o)} accounts: {', '.join(o[:15])}{'...' if len(o)>15 else ''}.", "data": nb}
    if "communit" in ql:
        cm = [x for x in graph.communities(g, service.alert_scores(ds)) if x["flagged"]][:5]
        return {"text": "Communities containing flagged accounts (Louvain): " + "; ".join(f"#{x['id']} ({x['accounts']} accts, risk {x['risk']}, patterns {list(x['patterns'])})" for x in cm) if cm else "No community contains flagged accounts. Run detection first.", "data": cm}
    if "top" in ql or "highest" in ql or "risk" in ql:
        t = db.q("SELECT entity,score,severity FROM alerts WHERE dataset_id=? ORDER BY score DESC LIMIT 5", (ds,)); return {"text": "Top risk scores (heuristic, not probabilities): " + ", ".join(f"{x['entity']} {x['score']}" for x in t) if t else "No alerts yet. Run detection first.", "data": t}
    return {"text": HELP, "data": None}
