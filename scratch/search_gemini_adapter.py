import re

with open('SANCHAY/backend/app/services/gemini_adapter.py', 'r', encoding='utf-8') as f:
    content = f.read()

for m in re.finditer(r'/goals?', content):
    start = max(0, m.start() - 60)
    end = min(len(content), m.end() + 60)
    print(f"Match at {m.start()}: {content[start:end]}")

