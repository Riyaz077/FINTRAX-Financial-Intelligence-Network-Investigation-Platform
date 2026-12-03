"""Write the SYNTHETIC demo CSV: python scripts/generate_demo_data.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fcip.demo import generate
os.makedirs("sample_data", exist_ok=True); open("sample_data/transactions.csv", "w", newline="").write(generate()); print("wrote sample_data/transactions.csv")
