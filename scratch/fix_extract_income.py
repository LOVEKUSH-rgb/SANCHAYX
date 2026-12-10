import re

target_file = 'SANCHAY/backend/app/services/gemini_adapter.py'
with open(target_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Replace extract_income_amount implementation
old_income = '''def extract_income_amount(text: str) -> Optional[float]:
    """
    Extracts explicit user monthly income from conversational statements like:
    - 'I earn 30k. How do I manage?'
    - 'I earn ₹30,000 per month. Help me manage my money.'
    - 'salary 35000'
    - 'income 50k'
    """
    if not text or not isinstance(text, str):
        return None
    t = text.lower().strip()

    # 1. Earn/Salary/Income followed by number and optional multiplier
    m1 = re.search(r'(?:earn(?:ing)?|salary|income|kama(?:ta|ti)?|आय|वेतन|पगार|कमवितो|मिळवतो|कमाई|कमवता)\s*(?:of|is|hai|आहे|होते|है)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(k|thousand|hazar|lakh|lac)?', t)
    if m1:
        num = float(m1.group(1).replace(',', ''))
        unit = (m1.group(2) or '').lower()
        if unit == 'k':
            return round(num * 1000.0, 2)
        elif unit in ['thousand', 'hazar']:
            return round(num * 1000.0, 2)
        elif unit in ['lakh', 'lac']:
            return round(num * 100000.0, 2)
        elif num >= 1000:
            return round(num, 2)

    # 2. Pattern: '30k salary' or '30k per month'
    m2 = re.search(r'(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*k\s*(?:salary|income|per\s*month|\/month|\/mo|महिना|माह)?', t)
    if m2:
        num = float(m2.group(1).replace(',', ''))
        return round(num * 1000.0, 2)

    # 3. Standard '₹30,000 per month'
    m3 = re.search(r'(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(?:per\s*month|\/month|\/mo|प्रति\s*माह|दरमहा)', t)
    if m3:
        num = float(m3.group(1).replace(',', ''))
        if num >= 1000:
            return round(num, 2)

    # 4. Standalone '30k' if query is about money management/budget
    if any(w in t for w in ['manage', 'budget', 'surplus', 'expense', 'खर्च', 'बचत']):
        k_m = re.search(r'\b(\d+(?:\.\d+)?)\s*k\b', t)
        if k_m and float(k_m.group(1)) >= 5:
            return round(float(k_m.group(1)) * 1000.0, 2)

    return None'''

new_income = '''def extract_income_amount(text: str) -> Optional[float]:
    """
    Extracts explicit user monthly income from conversational statements like:
    - 'I earn 30k. How do I manage?'
    - 'I earn ₹30,000 per month. Help me manage my money.'
    - 'salary 35000'
    - 'income 50k'
    """
    if not text or not isinstance(text, str):
        return None
    t = text.lower().strip()

    # 1. Earn/Salary/Income followed by number and optional multiplier
    m1 = re.search(r'(?:earn(?:ing)?|salary|income|kama(?:ta|ti)?|आय|वेतन|पगार|कमवितो|मिळवतो|कमाई|कमवता)\s*(?:of|is|hai|आहे|होते|है)?\s*(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(k|thousand|hazar|lakh|lac)?', t)
    if m1 and m1.group(1):
        try:
            num = float(m1.group(1).replace(',', ''))
            unit = (m1.group(2) or '').lower()
            if unit == 'k':
                return round(num * 1000.0, 2)
            elif unit in ['thousand', 'hazar']:
                return round(num * 1000.0, 2)
            elif unit in ['lakh', 'lac']:
                return round(num * 100000.0, 2)
            elif num >= 1000:
                return round(num, 2)
        except (ValueError, TypeError):
            pass

    # 2. Pattern: '30k salary' or '30k per month'
    m2 = re.search(r'\b(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*k\s*(?:salary|income|per\s*month|\/month|\/mo|महिना|माह)?\b', t)
    if m2 and m2.group(1):
        try:
            num = float(m2.group(1).replace(',', ''))
            return round(num * 1000.0, 2)
        except (ValueError, TypeError):
            pass

    # 3. Standard '₹30,000 per month'
    m3 = re.search(r'\b(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:per\s*month|\/month|\/mo|प्रति\s*माह|दरमहा)\b', t)
    if m3 and m3.group(1):
        try:
            num = float(m3.group(1).replace(',', ''))
            if num >= 1000:
                return round(num, 2)
        except (ValueError, TypeError):
            pass

    # 4. Standalone '30k' if query is about money management/budget
    if any(w in t for w in ['manage', 'budget', 'surplus', 'expense', 'खर्च', 'बचत']):
        k_m = re.search(r'\b(\d+(?:\.\d+)?)\s*k\b', t)
        if k_m and k_m.group(1):
            try:
                val = float(k_m.group(1))
                if val >= 5:
                    return round(val * 1000.0, 2)
            except (ValueError, TypeError):
                pass

    return None'''

assert old_income in content, "old_income block not matched in gemini_adapter.py"
content = content.replace(old_income, new_income)

with open(target_file, 'w', encoding='utf-8') as f:
    f.write(content)

print("SUCCESS: extract_income_amount safely updated!")
