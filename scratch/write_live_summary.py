import json

with open("scratch/sip_audit_results_live_gemini.json", "r", encoding="utf-8") as f:
    results = json.load(f)

with open("scratch/sip_live_summary.txt", "w", encoding="utf-8") as out:
    for r in results:
        out.write("=" * 70 + "\n")
        out.write(f"SIP TYPE: {r['type']}\n")
        out.write(f"INTENT: {r['intent']}\n")
        out.write(f"QUERY: {r['query']}\n")
        out.write("-" * 70 + "\n")
        out.write(f"ANSWER:\n{r['answer']}\n\n")

print("Saved to scratch/sip_live_summary.txt")

