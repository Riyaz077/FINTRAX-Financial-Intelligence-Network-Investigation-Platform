# Sample data — SIMULATED
`transactions.csv` is **synthetic**. Planted patterns: structuring (SMURF01), a time-ordered round trip
(CYC_A/B/C), a layering chain (ACC010→L1→L2→L3→ACC077), a shared device/IP ring (RING0-3) and a velocity
burst (BURST01). The `is_fraud` column marks planted rows only; it is a demo label, not confirmed fraud.
Column names (`nameOrig`, `nameDest`, `Amount`...) deliberately differ from the internal schema to exercise auto-mapping.
