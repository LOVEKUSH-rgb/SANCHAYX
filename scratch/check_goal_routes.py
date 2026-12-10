import os
import re

matches = []
for root, dirs, files in os.walk('SANCHAY/src'):
    for f in files:
        if f.endswith(('.jsx', '.js')):
            path = os.path.join(root, f)
            with open(path, 'r', encoding='utf-8', errors='ignore') as file:
                for idx, line in enumerate(file, 1):
                    if re.search(r'[\'"`]/goals?[\'"`]', line) or 'to="/goals"' in line or 'to="/goal"' in line or 'path="/goals"' in line or 'path="/goal"' in line or 'navigate(\'/goals\')' in line or 'navigate(\'/goal\')' in line:
                        matches.append((f, idx, line.strip()))

for f, idx, line in matches:
    print(f"{f}:{idx} -> {line}")

