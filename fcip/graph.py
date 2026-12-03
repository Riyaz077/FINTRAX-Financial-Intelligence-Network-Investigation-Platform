"""Graph construction and analysis (NetworkX)."""
import itertools
import networkx as nx
def build(df):
    g = nx.DiGraph()
    if len(df):
        for r in df.groupby(["src", "dst"]).agg(w=("amount", "sum"), n=("amount", "size")).reset_index().itertuples():
            g.add_edge(r.src, r.dst, weight=float(r.w), count=int(r.n))
    return g
def cycles(g, maxlen=4, cap=200):
    return list(itertools.islice((c for c in nx.simple_cycles(g, length_bound=maxlen) if len(c) >= 3), cap))
def communities(g, scores=None):
    if g.number_of_nodes() == 0: return []
    scores = scores or {}; out = []
    for i, nodes in enumerate(sorted(nx.community.louvain_communities(g.to_undirected(), seed=1), key=len, reverse=True)):
        sg = g.subgraph(nodes); sc = sorted((scores.get(n, {}).get("score", 0) for n in nodes), reverse=True); rules = {}
        for n in nodes:
            for r in scores.get(n, {}).get("rules", {}): rules[r] = rules.get(r, 0) + 1
        out.append({"id": i, "accounts": len(nodes), "edges": sg.number_of_edges(), "value": round(sum(d["weight"] for *_, d in sg.edges(data=True)), 2),
                    "txns": sum(d["count"] for *_, d in sg.edges(data=True)), "risk": round(sum(sc[:3]) / max(1, min(3, len(sc))), 1),
                    "flagged": sum(1 for s in sc if s >= 30), "patterns": rules, "members": sorted(nodes)[:200]})
    return sorted(out, key=lambda c: -c["risk"])
def centrality(g):
    if g.number_of_nodes() == 0: return {}
    pr = nx.pagerank(g, weight="weight"); bc = nx.betweenness_centrality(g, k=min(200, g.number_of_nodes()), seed=1)
    return {n: {"pagerank": pr[n], "betweenness": bc[n], "in": g.in_degree(n), "out": g.out_degree(n)} for n in g}
def neighborhood(g, node, hops=1, scores=None, limit=150):
    if node not in g: raise KeyError(node)
    dist = nx.single_source_shortest_path_length(g.to_undirected(as_view=True), node, cutoff=hops)
    keep = [n for n, _ in sorted(dist.items(), key=lambda kv: kv[1])[:limit]]; sg = g.subgraph(keep); scores = scores or {}
    return {"center": node, "truncated": len(dist) > limit, "nodes": [{"id": n, "risk": scores.get(n, {}).get("score", 0)} for n in sg],
            "edges": [{"source": a, "target": b, "weight": d["weight"], "count": d["count"]} for a, b, d in sg.edges(data=True)]}
def trace(g, src, dst, cutoff=5, maxn=10):
    if src not in g or dst not in g: return []
    res = []
    for p in itertools.islice(nx.all_simple_paths(g, src, dst, cutoff=cutoff), maxn):
        w = [g[a][b]["weight"] for a, b in zip(p, p[1:])]; res.append({"path": p, "hops": len(p) - 1, "bottleneck_value": round(min(w), 2)})
    return sorted(res, key=lambda r: r["hops"])
