with open('SANCHAY/backend/app/services/gemini_adapter.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

start_idx = None
end_idx = None

for i, line in enumerate(lines):
    if line.startswith('def extract_income_amount'):
        start_idx = i
    if line.startswith('def extract_target_amount'):
        end_idx = i
        break

assert start_idx is not None and end_idx is not None, "Could not locate extract_income_amount bounds"

new_code = [
    "def extract_income_amount(text: str) -> Optional[float]:\n",
    "    \"\"\"\n",
    "    Extracts explicit user monthly income from conversational statements like:\n",
    "    - 'I earn 30k. How do I manage?'\n",
    "    - 'I earn ₹30,000 per month. Help me manage my money.'\n",
    "    - 'salary 35000'\n",
    "    - 'income 50k'\n",
    "    \"\"\"\n",
    "    if not text or not isinstance(text, str):\n",
    "        return None\n",
    "    t = text.lower().strip()\n",
    "\n",
    "    # 1. Earn/Salary/Income followed by number and optional multiplier\n",
    "    m1 = re.search(r'(?:earn(?:ing)?|salary|income|kama(?:ta|ti)?|आय|वेतन|पगार|कमवितो|मिळवतो|कमाई|कमवता)\\s*(?:of|is|hai|आहे|होते|है)?\\s*(?:₹|rs\\.?|inr)?\\s*(\\d+(?:,\\d+)*(?:\\.\\d+)?)\\s*(k|thousand|hazar|lakh|lac)?', t)\n",
    "    if m1 and m1.group(1):\n",
    "        try:\n",
    "            num = float(m1.group(1).replace(',', ''))\n",
    "            unit = (m1.group(2) or '').lower()\n",
    "            if unit == 'k':\n",
    "                return round(num * 1000.0, 2)\n",
    "            elif unit in ['thousand', 'hazar']:\n",
    "                return round(num * 1000.0, 2)\n",
    "            elif unit in ['lakh', 'lac']:\n",
    "                return round(num * 100000.0, 2)\n",
    "            elif num >= 1000:\n",
    "                return round(num, 2)\n",
    "        except (ValueError, TypeError):\n",
    "            pass\n",
    "\n",
    "    # 2. Pattern: '30k salary' or '30k per month'\n",
    "    m2 = re.search(r'\\b(?:₹|rs\\.?|inr)?\\s*(\\d+(?:,\\d+)*(?:\\.\\d+)?)\\s*k\\s*(?:salary|income|per\\s*month|\\/month|\\/mo|महिना|माह)?\\b', t)\n",
    "    if m2 and m2.group(1):\n",
    "        try:\n",
    "            num = float(m2.group(1).replace(',', ''))\n",
    "            return round(num * 1000.0, 2)\n",
    "        except (ValueError, TypeError):\n",
    "            pass\n",
    "\n",
    "    # 3. Standard '₹30,000 per month'\n",
    "    m3 = re.search(r'\\b(?:₹|rs\\.?|inr)?\\s*(\\d+(?:,\\d+)*(?:\\.\\d+)?)\\s*(?:per\\s*month|\\/month|\\/mo|प्रति\\s*माह|दरमहा)\\b', t)\n",
    "    if m3 and m3.group(1):\n",
    "        try:\n",
    "            num = float(m3.group(1).replace(',', ''))\n",
    "            if num >= 1000:\n",
    "                return round(num, 2)\n",
    "        except (ValueError, TypeError):\n",
    "            pass\n",
    "\n",
    "    # 4. Standalone '30k' if query is about money management/budget\n",
    "    if any(w in t for w in ['manage', 'budget', 'surplus', 'expense', 'खर्च', 'बचत']):\n",
    "        k_m = re.search(r'\\b(\\d+(?:\\.\\d+)?)\\s*k\\b', t)\n",
    "        if k_m and k_m.group(1):\n",
    "            try:\n",
    "                val = float(k_m.group(1))\n",
    "                if val >= 5:\n",
    "                    return round(val * 1000.0, 2)\n",
    "            except (ValueError, TypeError):\n",
    "                pass\n",
    "\n",
    "    return None\n",
    "\n\n"
]

updated_lines = lines[:start_idx] + new_code + lines[end_idx:]

with open('SANCHAY/backend/app/services/gemini_adapter.py', 'w', encoding='utf-8') as f:
    f.writelines(updated_lines)

print(f"Updated extract_income_amount from line {start_idx} to {end_idx}")
