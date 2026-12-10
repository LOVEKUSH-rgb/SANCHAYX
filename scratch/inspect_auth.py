import re

with open("backend/app/routers/auth.py", "r", encoding="utf-8") as f:
    text = f.read()

print("Routes in auth.py:")
for m in re.finditer(r'@router\.(get|post|put|delete)\(["\']([^"\']+)', text):
    print(f"  {m.group(1).upper()} {m.group(2)}")

print("\nAuth functions:")
for line in text.splitlines():
    if "def get_current_user" in line or "def get_optional_user" in line:
        print("  ", line.strip())

