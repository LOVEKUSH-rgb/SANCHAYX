import os
import re

matches = []
for root, dirs, files in os.walk('SANCHAY/backend'):
    if '.venv' in root or '__pycache__' in root:
        continue
    for f in files:
        if f.endswith('.py'):
            path = os.path.join(root, f)
            with open(path, 'r', encoding='utf-8', errors='ignore') as file:
                for idx, line in enumerate(file, 1):
                    if re.search(r'[\'"`]/goals?[\'"`]', line) or '"path": "/goals"' in line or '"path": "/goal"' in line:
                        matches.append((f, idx, line.strip()))

for f, idx, line in matches:
    print(f"{f}:{idx} -> {line}")
