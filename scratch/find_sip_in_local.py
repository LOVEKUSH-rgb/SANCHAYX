with open("src/services/sakhiLocalResponder.js", "r", encoding="utf-8") as f:
    lines = f.readlines()

for i, line in enumerate(lines):
    if "isSIPTopic" in line or "isSIP" in line or "SIP" in line:
        if any(k in line for k in ["const", "let", "function", "if", "else if", "return"]):
            print(f"{i+1}: {line.strip()[:100]}")

