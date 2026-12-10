import re

with open('SANCHAY/backend/app/services/gemini_adapter.py', 'r', encoding='utf-8') as f:
    backend_adapter = f.read()

with open('SANCHAY/src/services/sakhiLocalResponder.js', 'r', encoding='utf-8') as f:
    local_responder = f.read()

paths = set(re.findall(r'["\']path["\']:\s*["\']([^"\']+)["\']', backend_adapter + local_responder))
print("All action button paths used in Sakhi:")
for p in sorted(paths):
    print(" -", p)

