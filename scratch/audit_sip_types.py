import sys
import json
from pathlib import Path

# Add backend to path
backend_path = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_path))

from app.services.gemini_adapter import sakhi_adapter
from app.services.financial_tools import calculate_sip_projection

sip_test_queries = [
    {
        "type": "Regular SIP",
        "query": "What is a regular SIP, and what if I invest ₹5,000 monthly for 10 years at 12%?"
    },
    {
        "type": "Step-up SIP",
        "query": "Explain Step-up SIP. What will be my corpus if I start with ₹5,000 monthly, increasing by 10% each year for 10 years at 12%?"
    },
    {
        "type": "Top-up SIP",
        "query": "What is a Top-up SIP, and how is it different from a Step-up SIP? Calculate if I add a top-up of ₹1,000 every year."
    },
    {
        "type": "Flexible SIP",
        "query": "What is a Flexible SIP (Flexi SIP)? Can I change my monthly SIP amount according to my cashflow, and how does it calculate returns?"
    },
    {
        "type": "Daily SIP",
        "query": "What is a Daily SIP? Calculate if I invest ₹200 daily for 5 years at 12%."
    },
    {
        "type": "Weekly SIP",
        "query": "Can I do a Weekly SIP? Calculate ₹1,000 weekly for 3 years at 10%."
    },
    {
        "type": "Quarterly SIP",
        "query": "What is a Quarterly SIP? What if I invest ₹15,000 every quarter for 5 years at 10%?"
    },
    {
        "type": "Perpetual SIP",
        "query": "What is a Perpetual SIP? How long does it run, and what happens if I do not set an end date?"
    },
    {
        "type": "Trigger-based SIP",
        "query": "What is a Trigger-based SIP? How do NAV or index triggers work in mutual funds?"
    },
    {
        "type": "Equity, Debt, Hybrid SIP",
        "query": "Compare Equity MF SIP, Debt MF SIP, and Hybrid MF SIP in terms of expected returns, risks, and recommended horizons."
    },
    {
        "type": "ELSS SIP",
        "query": "What is an ELSS SIP? How does the 3-year lock-in work for each monthly installment, and what are the Section 80C tax rules?"
    }
]

def run_sip_audit():
    results = []
    for item in sip_test_queries:
        print(f"Auditing: {item['type']}...")
        resp = sakhi_adapter.chat(item["query"], language="en")
        results.append({
            "type": item["type"],
            "query": item["query"],
            "intent": resp.intent,
            "answer": resp.answer,
            "sources": [s.dict() if hasattr(s, "dict") else str(s) for s in resp.sources] if resp.sources else []
        })

    with open("scratch/sip_audit_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print("Audit results saved to scratch/sip_audit_results.json")

if __name__ == "__main__":
    run_sip_audit()

