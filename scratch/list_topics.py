import re

with open("backend/app/services/financial_knowledge.py", "r", encoding="utf-8") as f:
    text = f.read()

matches = re.findall(r'"id":\s*"([^"]+)"', text)
print("Knowledge Topics in financial_knowledge.py:")
for tid in matches:
    print(f"  - {tid}")

