import json

with open("scratch/sip_audit_results.json", "r", encoding="utf-8") as f:
    results = json.load(f)

for r in results:
    print("=" * 60)
    print(f"TYPE: {r['type']}")
    print(f"INTENT: {r['intent']}")
    print(f"ANSWER PREVIEW:\n{r['answer'][:400]}")
    print("\n---")

