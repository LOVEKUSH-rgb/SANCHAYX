import re
import json

with open("backend/app/services/financial_knowledge.py", "r", encoding="utf-8") as f:
    text = f.read()

m = re.search(r'\{\s*"id":\s*"sip_and_investing".*?\n    \},', text, re.DOTALL)
if m:
    with open("scratch/sip_knowledge_topic.txt", "w", encoding="utf-8") as out:
        out.write(m.group(0))
    print("Saved sip_and_investing topic to scratch/sip_knowledge_topic.txt")
else:
    print("Could not find sip_and_investing topic")

