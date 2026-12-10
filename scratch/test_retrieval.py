import sys
import os
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath('SANCHAY/backend'))
from app.services.financial_knowledge import retrieve_financial_knowledge, format_knowledge_for_context

queries = [
    "I earn ₹30,000. How should I manage my money?",
    "I want to go to the USA. What budget should I plan?",
    "I cannot save money despite earning ₹40,000.",
    "What is compound interest?",
    "Calculate SIP of ₹2,000 for 5 years.",
    "Can I buy a bike worth ₹1 lakh next year?",
    "What if I change the goal to two years?",
    "How do I manage my credit card debt?",
    "Explain PPF.",
    "Mujhe paise bachane hain, kaise shuru karu?"
]

for i, q in enumerate(queries, 1):
    matched = retrieve_financial_knowledge(q, limit=2)
    ids = [k["id"] for k in matched]
    print(f"{i:2d}. {q:<50} -> {ids}")
