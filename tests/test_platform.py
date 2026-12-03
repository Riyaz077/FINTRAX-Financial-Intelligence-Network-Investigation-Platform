import os, json, tempfile, threading, unittest, urllib.request, urllib.error
_t = tempfile.mkdtemp(); os.environ["FCIP_DB"] = os.path.join(_t, "t.sqlite"); os.environ["FCIP_SECRET"] = "x" * 32
for n in ("ADMIN", "SENIOR", "ANALYST"): os.environ[f"FCIP_{n}_PASSWORD"] = f"pw-{n.lower()}"
from fcip import db, auth, ingest, graph, detect, service, cases, copilot, demo, server
db.init(); auth.bootstrap()
CSV = b"id,sender,receiver,amt,date\n1,A,B,100,2026-01-01\n1,A,B,100,2026-01-01\n3,,B,5,2026-01-02\n4,A,C,abc,2026-01-02\n5,B,C,-4,2026-01-03\n6,C,A,50,not-a-date\n"
class Ingest(unittest.TestCase):
    def test_mapping_rejects_and_capabilities(self):
        d = ingest.ingest("m.csv", CSV)
        self.assertEqual((d["n_total"], d["n_valid"], d["n_rejected"]), (6, 2, 4))        # nothing silently dropped
        self.assertEqual(len(db.q("SELECT * FROM rejects WHERE dataset_id=?", (d["id"],))), 4)
        cap = json.loads(d["capabilities"]); self.assertFalse(cap["shared_device"]["available"]); self.assertIn("device", cap["shared_device"]["note"])
    def test_missing_required_and_bad_type(self):
        with self.assertRaises(ValueError): ingest.ingest("x.csv", b"a,b\n1,2\n")
        with self.assertRaises(ValueError): ingest.ingest("x.exe", b"MZ")
    def test_override_mapping_and_versioning(self):
        d = ingest.ingest("o.csv", b"p,q,z\nA,B,5\n", {"src": "p", "dst": "q", "amount": "z"}); self.assertEqual(d["n_valid"], 1)
        self.assertEqual(ingest.ingest("o.csv", b"p,q,z\nA,B,5\n", {"src": "p", "dst": "q", "amount": "z"})["version"], 2)
class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = ingest.ingest("demo.csv", demo.generate().encode(), simulated=True)["id"]; cls.res = service.run_detection(cls.ds)
        cls.al = {a["entity"]: a for a in db.q("SELECT * FROM alerts WHERE dataset_id=?", (cls.ds,))}
    def test_graph_cycles_communities_trace(self):
        g = service.ctx(self.ds)["g"]; self.assertTrue(any(set(c) == {"CYC_A", "CYC_B", "CYC_C"} for c in graph.cycles(g)))
        self.assertTrue(graph.communities(g)); self.assertTrue(graph.trace(g, "L1", "ACC077"))
    def test_planted_patterns_detected(self):
        for ent, rule in (("SMURF01", "structuring"), ("CYC_A", "circular"), ("L2", "passthrough"), ("RING0", "shared_device"), ("BURST01", "velocity")):
            self.assertTrue(ent in self.al, f"{ent} not alerted"); self.assertTrue(rule in json.loads(self.al[ent]["rules"]), f"{ent} missing rule {rule}")
    def test_explanations_grounded_and_honest(self):
        e = self.al["SMURF01"]["explanation"]; self.assertIn("not a fraud probability", e); self.assertIn("9", e); self.assertTrue(json.loads(self.al["SMURF01"]["evidence"])["txns"])
    def test_normal_accounts_not_mass_flagged(self):
        normal = [a for a in self.al if a.startswith("ACC")]; self.assertLess(len(normal), 12, f"{len(normal)} normal accounts flagged")
    def test_duplicate_suppression(self):
        n = len(self.al); service.run_detection(self.ds); self.assertEqual(len(db.q("SELECT 1 FROM alerts WHERE dataset_id=?", (self.ds,))), n)
    def test_kpis_from_data(self):
        k = service.kpis(self.ds); self.assertEqual(k["transactions"], len(service.ctx(self.ds)["df"])); self.assertIsNotNone(k["detection_rate"]["recall"])
    def test_no_timestamps_degrades_gracefully(self):
        d = ingest.ingest("nt.csv", b"sender,receiver,amount\nA,B,10\nB,C,10\n"); r = service.run_detection(d["id"]); self.assertTrue(any("timestamps" in n for n in r["notes"]))
    def test_copilot(self):
        self.assertIn("Possible structuring", copilot.ask(self.ds, "why was SMURF01 flagged?")["text"]); self.assertIn("L1", copilot.ask(self.ds, "trace funds from L1 to ACC077")["text"])
        self.assertIn("No directed path", copilot.ask(self.ds, "trace from L3 to SMURF01")["text"])
    def test_case_lifecycle_and_rbac(self):
        a = self.al["CYC_A"]; cid = cases.create(self.ds, "t", "High", "analyst", a["id"])
        with self.assertRaises(ValueError): cases.create(self.ds, "t", "High", "analyst", a["id"])      # already converted
        with self.assertRaises(ValueError): cases.set_status(cid, "Resolved", "analyst", "analyst")      # illegal jump
        for s in ("Open", "Under Investigation", "Awaiting Review"): cases.set_status(cid, s, "analyst", "analyst")
        with self.assertRaises(cases.Denied): cases.set_status(cid, "Resolved", "analyst", "analyst", "x")
        with self.assertRaises(ValueError): cases.set_status(cid, "Resolved", "senior", "senior_investigator")  # reason required
        cases.set_status(cid, "Resolved", "senior", "senior_investigator", "Confirmed simulated pattern"); self.assertIsNotNone(service.kpis(self.ds)["avg_resolution_hours"])
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.make_server("127.0.0.1", 0, server.app, server_class=server.Srv, handler_class=server.Quiet); cls.port = cls.srv.server_port
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def call(self, m, p, body=None, tok=None, raw=None, headers=None):
        h = {"Content-Type": "application/json", **(headers or {})}
        if tok: h["Authorization"] = "Bearer " + tok
        rq = urllib.request.Request(f"http://127.0.0.1:{self.port}{p}", data=raw if raw is not None else (json.dumps(body).encode() if body is not None else None), method=m, headers=h)
        try:
            with urllib.request.urlopen(rq) as r: d = r.read(); return r.status, (d if "json" not in r.headers["Content-Type"] and "text/html" not in r.headers["Content-Type"] and "icon" not in r.headers["Content-Type"] else json.loads(d) if "json" in r.headers["Content-Type"] else d)
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
    def test_full_workflow(self):
        self.assertEqual(self.call("GET", "/api/kpis")[0], 401)
        self.assertEqual(self.call("POST", "/api/login", {"username": "analyst", "password": "bad"})[0], 401)
        an = self.call("POST", "/api/login", {"username": "analyst", "password": "pw-analyst"})[1]["token"]; sn = self.call("POST", "/api/login", {"username": "senior", "password": "pw-senior"})[1]["token"]
        s, d = self.call("POST", "/api/upload", tok=an, raw=demo.generate().encode(), headers={"X-Filename": "e2e.csv"}); self.assertEqual(s, 200); ds = d["id"]; self.assertEqual(d["n_rejected"], 0)
        self.assertEqual(self.call("POST", f"/api/upload", tok=an, raw=b"MZ", headers={"X-Filename": "evil.exe"})[0], 400)
        self.assertGreater(self.call("POST", f"/api/detect?dataset={ds}", {}, an)[1]["new_alerts"], 5)
        al = self.call("GET", f"/api/alerts?dataset={ds}", tok=an)[1]; self.assertTrue(al[0]["explanation"])
        top = al[0]["entity"]; g = self.call("GET", f"/api/graph?dataset={ds}&node={top}&hops=2", tok=an)[1]; self.assertIn(top, [n["id"] for n in g["nodes"]])
        cid = self.call("POST", f"/api/alerts/{al[0]['id']}/case", {"priority": "Critical"}, an)[1]["case_id"]
        self.assertEqual(self.call("POST", f"/api/cases/{cid}/evidence", {"kind": "graph", "ref": top, "payload": g}, an)[0], 200)
        self.assertEqual(self.call("POST", f"/api/cases/{cid}/evidence", {"kind": "note", "ref": "n", "payload": {"text": "reviewed"}}, an)[0], 200)
        self.assertGreater(len(self.call("GET", f"/api/account/{top}?dataset={ds}", tok=an)[1]["transactions"]), 0)
        for s_ in ("Open", "Under Investigation", "Awaiting Review"): self.assertEqual(self.call("POST", f"/api/cases/{cid}/status", {"status": s_}, an)[0], 200)
        self.assertEqual(self.call("POST", f"/api/cases/{cid}/status", {"status": "Resolved", "resolution": "ok"}, an)[0], 403)
        self.assertEqual(self.call("POST", f"/api/cases/{cid}/status", {"status": "Resolved", "resolution": "Confirmed simulated pattern"}, sn)[0], 200)
        s, pdf = self.call("GET", f"/api/cases/{cid}/report?format=pdf", tok=an); self.assertEqual(s, 200); self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertEqual(self.call("GET", "/api/audit", tok=an)[0], 403); self.assertGreater(len(self.call("GET", "/api/audit", tok=self.call("POST", "/api/login", {"username": "admin", "password": "pw-admin"})[1]["token"])[1]), 5)
        s, page = self.call("GET", "/"); self.assertEqual(s, 200); self.assertEqual(page.decode().count("Designed and Developed by Mohamed Riyaz S"), 1)
        self.assertEqual(self.call("GET", "/../../etc/passwd")[0], 404)
class DemoMode(unittest.TestCase):
    def test_guest_access_without_password(self):
        os.environ["FCIP_DEMO_MODE"] = "1"
        try:
            r = server.route("GET", "/api/me", {}, b"", None, {"user": "guest", "role": "senior_investigator", "demo": True}, {})
            self.assertTrue(r["demo"])
            with self.assertRaises(server.Err): server.route("POST", "/api/upload", {}, b"x", None, {"user": "guest", "role": "senior_investigator"}, {})
            with self.assertRaises(server.Err): server.route("GET", "/api/audit", {}, b"", None, {"user": "guest", "role": "senior_investigator"}, {})
        finally: del os.environ["FCIP_DEMO_MODE"]
if __name__ == "__main__": unittest.main()
