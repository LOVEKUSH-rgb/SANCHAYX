import os
import re

ADAPTER_PATH = os.path.join("backend", "app", "services", "gemini_adapter.py")

with open(ADAPTER_PATH, "r", encoding="utf-8") as f:
    code = f.read()

# 1. Add calculate_compound_interest to imports
old_import = """from app.services.financial_tools import (
    get_user_financial_context,
    calculate_budget,
    calculate_financial_health,
    calculate_sip_projection,
    calculate_goal_feasibility,
    search_government_schemes
)"""

new_import = """from app.services.financial_tools import (
    get_user_financial_context,
    calculate_budget,
    calculate_financial_health,
    calculate_sip_projection,
    calculate_compound_interest,
    calculate_goal_feasibility,
    search_government_schemes
)"""

assert old_import in code, "old_import not found"
code = code.replace(old_import, new_import, 1)
print("1. Imports updated.")

# 2. Update FINANCIAL_COACH_PATTERNS
old_patterns_target = """    # 50/30/20 and Budget Planning
    r'\\b50[\\s\\/\\-_]*30[\\s\\/\\-_]*20\\b',
    r'\\b(?:budget\\s+rule|budget\\s+niyam|how\\s+to\\s+budget|how\\s+should\\s+i\\s+budget|budget\\s+my\\s+salary|create\\s+a\\s+budget)\\b',
    r'\\b(?:monthly\\s+surplus|savings\\s+surplus|surplus\\s+kya\\s+hai|surplus\\s+kaise\\s+nikale|बचत\\s+सरप्लस|सरप्लस)\\b',
    r'\\b(?:explain\\s+my\\s+budget|review\\s+my\\s+budget|analyze\\s+my\\s+budget|budget\\s+breakdown)\\b',
    
    # Emergency Fund
    r'\\b(?:emergency\\s+fund|emergency\\s+cushion|emergency\\s+runway|emergency\\s+corpus|aapatkaleen\\s+nidhi|आपातकालीन\\s+निधि|इमरजेंसी\\s+फंड|आपत्कालीन\\s+निधी)\\b',
    r'\\b(?:why\\s+(?:do\\s+i\\s+need|is)\\s+an?\\s+emergency\\s+fund|how\\s+much\\s+emergency\\s+fund)\\b',
    
    # Compounding & Inflation
    r'(?:\\b(?:compounding|compound\\s+interest|power\\s+of\\s+compounding|chakravriddhi|interest\\s+on\\s+interest)\\b|चक्रवृद्धि|चक्रवाढ|চক্রবৃদ্ধি|చక్రవడ్డీ)',
    r'\\b(?:inflation|mahangai|inflation\\s+rate|inflation\\s+effect|महंगाई|महागाई)\\b',
    
    # Milestone Savings Goals & Natural Affordability (laptop, bike, car, gadget, etc.)
    r'\\b(?:can\\s+i\\s+(?:buy|afford|purchase|get|plan\\s+for))\\s+(?:a\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|house|flat|home|vehicle|trip|gadget)\\b',
    r'\\b(?:i\\s+want\\s+(?:to\\s+buy\\s+)?(?:a\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|gadget|vehicle))\\b',
    r'\\b(?:bike|laptop|car|scooter|motorcycle|phone|mobile)\\s+(?:worth|costing|for|price)\\b',
    r'\\b(?:can\\s+i\\s+afford|affordability\\s+of|afford\\s+a)\\b',
    r'\\b(?:how\\s+much\\s+(?:money|cash|balance)\\s+(?:do\\s+i\\s+have\\s+)?(?:left|remaining|bache))\\b',
    r'\\b(?:what\\s+is\\s+my\\s+(?:balance|surplus|remaining\\s+amount))\\b',
    r'\\b(?:where\\s+am\\s+i\\s+spending\\s+(?:too\\s+much|more|most|extra))\\b',
    r'\\b(?:am\\s+i\\s+(?:overspending|spending\\s+too\\s+much))\\b',
    r'\\b(?:what\\s+happens\\s+if\\s+i\\s+invest|what\\s+if\\s+i\\s+invest|invest\\s+(?:₹|rs\\.?|inr)?\\s*[\\d,]+(?:\\s*(?:per|\\/)\\s*month)?\\s*for\\s*[\\d\\w]+\\s*years?)\\b',
    r'\\b(?:what\\s+if\\s+i\\s+increase\\s+(?:my\\s+)?(?:monthly\\s+)?savings?)\\b',
    r'\\b(?:what\\s+if\\s+i\\s+take\\s+[\\d\\w]+\\s+years?)\\b',"""

new_patterns_target = """    # 50/30/20 and Budget Planning
    r'\\b50[\\s\\/\\-_]*30[\\s\\/\\-_]*20\\b',
    r'\\b(?:budget\\s+rule|budget\\s+niyam|how\\s+to\\s+budget|how\\s+should\\s+i\\s+budget|budget\\s+my\\s+salary|create\\s+a\\s+budget)\\b',
    r'\\b(?:monthly\\s+surplus|savings\\s+surplus|surplus\\s+kya\\s+hai|surplus\\s+kaise\\s+nikale|बचत\\s+सरप्लस|सरप्लस)\\b',
    r'\\b(?:explain\\s+my\\s+budget|review\\s+my\\s+budget|analyze\\s+my\\s+budget|budget\\s+breakdown)\\b',
    r'\\b(?:earn|salary|income|kama(?:ta|ti)?)\\s*[\\d,kK]+\\b',
    r'\\b(?:how\\s+(?:do|can|should)\\s+i\\s+manage(?:\\s+my\\s+(?:money|salary|income))?|manage\\s+my\\s+(?:money|salary|income|finances?)|help\\s+me\\s+manage)\\b',
    r'\\b(?:how\\s+do\\s+i\\s+manage|how\\s+to\\s+manage|paise\\s+kaise\\s+manage\\s+kare)\\b',
    
    # Emergency Fund
    r'\\b(?:emergency\\s+fund|emergency\\s+cushion|emergency\\s+runway|emergency\\s+corpus|aapatkaleen\\s+nidhi|आपातकालीन\\s+निधि|इमरजेंसी\\s+फंड|आपत्कालीन\\s+निधी)\\b',
    r'\\b(?:why\\s+(?:do\\s+i\\s+need|is)\\s+an?\\s+emergency\\s+fund|how\\s+much\\s+emergency\\s+fund)\\b',
    
    # Compounding & Inflation (Conceptual & Numerical)
    r'(?:\\b(?:compounding|compound\\s+interest|power\\s+of\\s+compounding|chakravriddhi|interest\\s+on\\s+interest)\\b|चक्रवृद्धि|चक्रवाढ|চক্রবৃদ্ধি|చక్రవడ్డీ)',
    r'\\b(?:calculate\\s+compound\\s+interest|compound\\s+interest\\s+on)\\b',
    r'\\b(?:inflation|mahangai|inflation\\s+rate|inflation\\s+effect|महंगाई|महागाई)\\b',
    
    # Travel & Vacation Milestone Goals (USA, Europe, Domestic)
    r'\\b(?:go\\s+to|trip\\s+to|travel\\s+to|visit)\\s+(?:the\\s+)?(?:usa|us|america|europe|uk|london|dubai|thailand|singapore|bali|japan|canada|australia|goa|manali|kashmir|kerala)\\b',
    r'\\b(?:usa|us|america|europe|uk|london|dubai|thailand|singapore|bali|japan|canada|australia|trip|travel|vacation|tour|holiday|विदेश|यात्रा|घूमने)\\s*(?:ke\\s+liye|sathi|jonno|kosam)?\\s*(?:budget|kharcha|paisa|paise|kitne|cost|expenses?|खर्च|बजट|पैसे)\\b',
    r'\\b(?:how\\s+much\\s+(?:money|cash|budget)\\s+(?:should|do)\\s+i\\s+(?:need|keep|save|have))\\s+(?:for\\s+)?(?:the\\s+)?(?:usa|us|america|europe|trip|travel|vacation|tour)\\b',
    r'\\b(?:i\\s+want\\s+to\\s+go\\s+to|planning\\s+(?:a\\s+)?trip\\s+to|planning\\s+to\\s+travel\\s+to)\\b',
    r'\\b(?:america|usa)\\s+jane\\s+ke\\s+liye\\b',
    r'\\b(?:kitne\\s+paise\\s+chahiye|kitna\\s+kharcha|budget\\s+kya\\s+hoga)\\b',

    # Milestone Savings Goals & Natural Affordability (laptop, bike, car, gadget, etc.)
    r'\\b(?:can\\s+i\\s+(?:buy|get|afford|purchase|have|plan\\s+for))\\s+(?:a\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|house|flat|home|vehicle|trip|gadget)\\b',
    r'\\b(?:i\\s+want\\s+(?:to\\s+(?:buy|get|have)\\s+)?(?:a\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|gadget|vehicle))\\b',
    r'\\b(?:bike|laptop|car|scooter|motorcycle|phone|mobile)\\s+(?:worth|costing|costs?|cost|for|price)\\b',
    r'(?:बाइक|बाईक|कार|लॅपटॉप|लैपटॉप|गाड़ी|bike|car|laptop)\\s*(?:leni|kharidni|leni\\s+hai|kharid|घेऊ|घ्यायची)\\b',
    r'\\b(?:can\\s+i\\s+afford|affordability\\s+of|afford\\s+a)\\b',
    r'\\b(?:how\\s+much\\s+(?:money|cash|balance)\\s+(?:do\\s+i\\s+have\\s+)?(?:left|remaining|bache))\\b',
    r'\\b(?:what\\s+is\\s+my\\s+(?:balance|surplus|remaining\\s+amount))\\b',
    r'\\b(?:where\\s+am\\s+i\\s+spending\\s+(?:too\\s+much|more|most|extra))\\b',
    r'\\b(?:am\\s+i\\s+(?:overspending|spending\\s+too\\s+much))\\b',
    r'\\b(?:what\\s+happens\\s+if\\s+i\\s+invest|what\\s+if\\s+i\\s+invest|invest\\s+(?:₹|rs\\.?|inr)?\\s*[\\d,kK]+(?:\\s*(?:per|\\/)\\s*month)?\\s*for\\s*[\\d\\w]+\\s*years?)\\b',
    r'\\b(?:what\\s+if\\s+i\\s+(?:save|invest)|save\\s+[\\d,kK]+\\s*(?:monthly|per\\s*month|\\/month|\\/mo))\\b',
    r'\\b(?:what\\s+if\\s+i\\s+increase\\s+(?:my\\s+)?(?:monthly\\s+)?savings?)\\b',
    r'\\b(?:what\\s+if\\s+i\\s+take\\s+[\\d\\w]+\\s+years?)\\b',"""

assert old_patterns_target in code, "old_patterns_target not found"
code = code.replace(old_patterns_target, new_patterns_target, 1)
print("2. Patterns updated.")

# 3. Add parse_natural_amount, extract_income_amount and updated extract_target_amount
old_extract_target = """def extract_target_amount(text: str) -> Optional[float]:
    \"\"\"
    Extracts explicit milestone target amount from natural language queries.
    Supports Indian currency formats: ₹1,00,000, Rs. 100000, INR 1,00,000, 1.5 lakh, 100000 rupees.
    Does not mistakenly extract income/salary figures as target amounts.
    \"\"\"
    if not text or not isinstance(text, str):
        return None

    # Step 0: Remove income/salary clauses so income numbers aren't mistaken for target amounts
    clean_text = re.sub(
        r'(?:earn(?:ing)?|salary|income|kama(?:ta|ti)?|आय|वेतन|पगार|कमवितो|मिळवतो|कमाई)\\s*(?:of|is|hai|आहे|होते|है)?\\s*(?:₹|rs\\.?|inr)?\\s*[\\d,]+(?:\\.\\d+)?(?:\\s*(?:per|\\/)\\s*(?:month|mo|साल|महिना|माह))?',
        ' ',
        text,
        flags=re.IGNORECASE
    )

    # 1. Lakh expressions (e.g. "1.5 lakh", "1 lakh", "1.2 लाख", "2 lakhs", "1 lac", "1.2 lac")
    lakh_m = re.search(r'([\\d]+(?:\\.[\\d]+)?)\\s*(?:lakhs?|lac|lacs|लाख)', clean_text, re.IGNORECASE)
    if lakh_m:
        try:
            return round(float(lakh_m.group(1)) * 100000.0, 2)
        except (ValueError, TypeError):
            pass

    # 2. Explicit patterns with worth/cost/for/target/budget or preceding goal item
    explicit_patterns = [
        r'(?:worth|costing|cost|price|target\\s*of|target|budget\\s*of|for)\\s*(?:₹|rs\\.?|inr)?\\s*([\\d,]+(?:\\.\\d+)?)\\s*(?:rupees?|रुपये|रु)?',
        r'(?:bike|laptop|car|scooter|motorcycle|phone|mobile|गाड़ी|कार|बाइक|बाईक|स्कूटर|लॅपटॉप|लैपटॉप)\\s*(?:of|for|worth|costing)?\\s*(?:₹|rs\\.?|inr)\\s*([\\d,]+(?:\\.\\d+)?)',
        r'(?:bike|laptop|car|scooter|motorcycle|phone|mobile|गाड़ी|कार|बाइक|बाईक|स्कूटर|लॅपटॉप|लैपटॉप)\\s+(?:of|for|worth|costing)\\s*([\\d,]+(?:\\.\\d+)?)',
        r'(?:₹|rs\\.?|inr)\\s*([\\d,]+(?:\\.\\d+)?)\\s*(?:worth|costing|ki|cha|chi|che|की|चा|ची|चे)?\\s*(?:bike|laptop|car|scooter|motorcycle|phone|mobile|गाड़ी|कार|बाइक|बाईक|स्कूटर|लॅपटॉप|लैपटॉप)',
        r'([\\d,]+(?:\\.\\d+)?)\\s*(?:rupees|रुपये|रु)\\s*(?:worth|costing|ki|cha|chi|che|की|चा|ची|चे)?\\s*(?:bike|laptop|car|scooter|गाड़ी|कार|बाइक|बाईक|स्कूटर|लॅपटॉप|लैपटॉप)'
    ]
    for pat in explicit_patterns:
        for m in re.finditer(pat, clean_text, re.IGNORECASE):
            num_str = m.group(1).replace(',', '').strip()
            try:
                val = float(num_str)
                if val >= 500:
                    return val
            except (ValueError, TypeError):
                pass

    # 3. Direct currency amounts if explicitly marked with ₹/Rs./INR and >= 5,000 (excluding calendar years)
    curr_patterns = [
        r'(?:₹|rs\\.?|inr)\\s*([\\d,]+(?:\\.\\d+)?)',
        r'([\\d,]+(?:\\.\\d+)?)\\s*(?:rupees|रुपये)'
    ]
    for pat in curr_patterns:
        for m in re.finditer(pat, clean_text, re.IGNORECASE):
            num_str = m.group(1).replace(',', '').strip()
            try:
                val = float(num_str)
                if val >= 5000 and val not in [2024, 2025, 2026, 2027]:
                    return val
            except (ValueError, TypeError):
                pass

    # 4. Any prominent comma-separated number >= 10,000 (e.g. "1,00,000" or "80,000")
    generic_m = re.findall(r'(?:₹|rs\\.?|inr)?\\s*(\\d{1,3}(?:,\\d{2,3})+)', clean_text, re.IGNORECASE)
    for g in generic_m:
        try:
            val = float(g.replace(',', ''))
            if val >= 10000 and val not in [2024, 2025, 2026, 2027]:
                return val
        except (ValueError, TypeError):
            pass

    return None"""

new_extract_target = """def parse_natural_amount(text: str) -> Optional[float]:
    \"\"\"
    Parses natural currency and numeric amounts across Indian English, Hindi, and Hinglish.
    Supports:
    - 'one lakh', 'two lakh', '1.5 lakh', '1 lakh', '1 lac', 'ek lakh', 'do lakh'
    - '30k', '2k', '10k', '50k', '100k'
    - '30 thousand', 'tees hazar', '30 hazar'
    - '₹1,00,000', 'Rs. 100000', 'INR 100000', '100000 rupees'
    \"\"\"
    if not text or not isinstance(text, str):
        return None
    t = text.lower().strip()

    word_to_num = {
        'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
        'ek': 1, 'do': 2, 'teen': 3, 'char': 4, 'panch': 5, 'a': 1, 'an': 1
    }

    # 1. Lakh in words or numbers (e.g. 'one lakh', '1 lakh', '1.5 lac', 'ek lakh', 'do lakh')
    lakh_m = re.search(r'\\b(one|two|three|four|five|six|seven|eight|nine|ten|ek|do|teen|char|panch|\\d+(?:\\.\\d+)?)\\s*(?:lakhs?|lac|lacs|लाख)\\b', t)
    if lakh_m:
        val_str = lakh_m.group(1).lower()
        multiplier = float(word_to_num.get(val_str, val_str))
        return round(multiplier * 100000.0, 2)

    # 2. 'k' abbreviation (e.g. '30k', '2k', '100k')
    k_m = re.search(r'\\b(\\d+(?:\\.\\d+)?)\\s*k\\b', t)
    if k_m:
        return round(float(k_m.group(1)) * 1000.0, 2)

    # 3. Thousands in words (e.g. 'thirty thousand', 'tees hazar', '10 thousand')
    th_m = re.search(r'\\b(\\d+|ten|twenty|thirty|forty|fifty|dus|bees|tees|chalis|pachas)\\s*(?:thousand|hazar|हजार)\\b', t)
    if th_m:
        w_map = {'ten': 10, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50, 'dus': 10, 'bees': 20, 'tees': 30, 'chalis': 40, 'pachas': 50}
        val_str = th_m.group(1).lower()
        val = float(w_map.get(val_str, val_str))
        return round(val * 1000.0, 2)

    # 4. Standard comma-separated or plain numbers: ₹1,00,000, 100000, Rs. 30000
    cur_m = re.search(r'(?:₹|rs\\.?|inr)?\\s*(\\d{1,3}(?:,\\d{2,3})+|\\d{4,9})', t)
    if cur_m:
        num = float(cur_m.group(1).replace(',', ''))
        if num not in [2024, 2025, 2026, 2027]:
            return round(num, 2)

    return None


def extract_income_amount(text: str) -> Optional[float]:
    \"\"\"
    Extracts explicit user monthly income from conversational statements like:
    - 'I earn 30k. How do I manage?'
    - 'I earn ₹30,000 per month. Help me manage my money.'
    - 'salary 35000'
    - 'income 50k'
    \"\"\"
    if not text or not isinstance(text, str):
        return None
    t = text.lower().strip()

    # 1. Earn/Salary/Income followed by number and optional multiplier
    m1 = re.search(r'(?:earn(?:ing)?|salary|income|kama(?:ta|ti)?|आय|वेतन|पगार|कमवितो|मिळवतो|कमाई|कमवता)\\s*(?:of|is|hai|आहे|होते|है)?\\s*(?:₹|rs\\.?|inr)?\\s*([\\d,]+(?:\\.\\d+)?)\\s*(k|thousand|hazar|lakh|lac)?', t)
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
    m2 = re.search(r'(?:₹|rs\\.?|inr)?\\s*([\\d,]+(?:\\.\\d+)?)\\s*k\\s*(?:salary|income|per\\s*month|\\/month|\\/mo|महिना|माह)?', t)
    if m2:
        num = float(m2.group(1).replace(',', ''))
        return round(num * 1000.0, 2)

    # 3. Standard '₹30,000 per month'
    m3 = re.search(r'(?:₹|rs\\.?|inr)?\\s*([\\d,]+(?:\\.\\d+)?)\\s*(?:per\\s*month|\\/month|\\/mo|प्रति\\s*माह|दरमहा)', t)
    if m3:
        num = float(m3.group(1).replace(',', ''))
        if num >= 1000:
            return round(num, 2)

    # 4. Standalone '30k' if query is about money management/budget
    if any(w in t for w in ['manage', 'budget', 'surplus', 'expense', 'खर्च', 'बचत']):
        k_m = re.search(r'\\b(\\d+(?:\\.\\d+)?)\\s*k\\b', t)
        if k_m and float(k_m.group(1)) >= 5:
            return round(float(k_m.group(1)) * 1000.0, 2)

    return None


def extract_target_amount(text: str) -> Optional[float]:
    \"\"\"
    Extracts explicit milestone target amount from natural language queries.
    Supports Indian currency formats: ₹1,00,000, Rs. 100000, INR 1,00,000, 1.5 lakh, one lakh, 100000 rupees.
    Does not mistakenly extract income/salary figures as target amounts.
    \"\"\"
    if not text or not isinstance(text, str):
        return None

    # Step 0: Remove income/salary clauses so income numbers aren't mistaken for target amounts
    clean_text = re.sub(
        r'(?:earn(?:ing)?|salary|income|kama(?:ta|ti)?|आय|वेतन|पगार|कमवितो|मिळवतो|कमाई)\\s*(?:of|is|hai|आहे|होते|है)?\\s*(?:₹|rs\\.?|inr)?\\s*[\\d,]+(?:\\.\\d+)?(?:\\s*(?:k|thousand|hazar|per|\\/)\\s*(?:month|mo|साल|महिना|माह))?',
        ' ',
        text,
        flags=re.IGNORECASE
    )

    # 1. Lakh in words or numbers (e.g. 'one lakh', '1 lakh', '1.5 lac', 'ek lakh', 'do lakh')
    word_lakh = re.search(r'\\b(one|two|three|four|five|six|seven|eight|nine|ten|ek|do|teen|char|panch|\\d+(?:\\.\\d+)?)\\s*(?:lakhs?|lac|lacs|लाख)\\b', clean_text, re.IGNORECASE)
    if word_lakh:
        w_map = {
            'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
            'ek': 1, 'do': 2, 'teen': 3, 'char': 4, 'panch': 5, 'a': 1, 'an': 1
        }
        v = word_lakh.group(1).lower()
        mul = float(w_map.get(v, v))
        return round(mul * 100000.0, 2)

    # 2. Explicit patterns with worth/cost/for/target/budget or preceding goal item
    explicit_patterns = [
        r'(?:worth|costing|costs?|cost|price|target\\s*of|target|budget\\s*of|for)\\s*(?:₹|rs\\.?|inr)?\\s*([\\d,]+(?:\\.\\d+)?)\\s*(?:rupees?|रुपये|रु|k)?',
        r'(?:bike|laptop|car|scooter|motorcycle|phone|mobile|गाड़ी|कार|बाइक|बाईक|स्कूटर|लॅपटॉप|लैपटॉप|trip|usa|america)\\s*(?:of|for|worth|costing|costs?)?\\s*(?:₹|rs\\.?|inr)\\s*([\\d,]+(?:\\.\\d+)?)',
        r'(?:bike|laptop|car|scooter|motorcycle|phone|mobile|गाड़ी|कार|बाइक|बाईक|स्कूटर|लॅपटॉप|लैपटॉप|trip|usa|america)\\s+(?:of|for|worth|costing|costs?)\\s*([\\d,]+(?:\\.\\d+)?)',
        r'(?:₹|rs\\.?|inr)\\s*([\\d,]+(?:\\.\\d+)?)\\s*(?:worth|costing|costs?|ki|cha|chi|che|की|चा|ची|चे)?\\s*(?:bike|laptop|car|scooter|motorcycle|phone|mobile|गाड़ी|कार|बाइक|बाईक|स्कूटर|लॅपटॉप|लैपटॉप)',
        r'([\\d,]+(?:\\.\\d+)?)\\s*(?:rupees|रुपये|रु)\\s*(?:worth|costing|costs?|ki|cha|chi|che|की|चा|ची|चे)?\\s*(?:bike|laptop|car|scooter|गाड़ी|कार|बाइक|बाईक|स्कूटर|लॅपटॉप|लैपटॉप)'
    ]
    for pat in explicit_patterns:
        for m in re.finditer(pat, clean_text, re.IGNORECASE):
            num_str = m.group(1).replace(',', '').strip()
            try:
                val = float(num_str)
                if val >= 500:
                    return val
            except (ValueError, TypeError):
                pass

    # 3. Direct parse from cleaned natural amount
    return parse_natural_amount(clean_text)"""

assert old_extract_target in code, "old_extract_target not found"
code = code.replace(old_extract_target, new_extract_target, 1)
print("3. Number parser updated.")

# 4. Update Candidate models in _init_client
old_init_client = 'for model_name in ["gemini-3.8-flash", "gemini-flash-latest"]:'
new_init_client = 'for model_name in ["gemini-flash-lite-latest", "gemini-3.8-flash", "gemini-flash-latest"]:'
if old_init_client in code:
    code = code.replace(old_init_client, new_init_client, 1)
    print("4. _init_client model candidate list updated.")

# 5. Update _handle_financial_coach
old_coach_target = """        # -------------------------------------------------------------
        # 1. Dynamically bind request context to get_user_financial_context tool
        # -------------------------------------------------------------
        def bound_get_user_financial_context() -> Dict[str, Any]:
            \"\"\"Retrieves the user's declared financial health, budget, active goal, and profile from the current session.\"\"\"
            return get_user_financial_context(context=context)

        tool_map = {
            "get_user_financial_context": bound_get_user_financial_context,
            "calculate_budget": calculate_budget,
            "calculate_financial_health": calculate_financial_health,
            "calculate_sip_projection": calculate_sip_projection,
            "calculate_goal_feasibility": calculate_goal_feasibility,
            "search_government_schemes": search_government_schemes
        }"""

new_coach_target = """        # -------------------------------------------------------------
        # 1. Dynamically bind request context to get_user_financial_context tool
        # -------------------------------------------------------------
        def bound_get_user_financial_context() -> Dict[str, Any]:
            \"\"\"Retrieves the user's declared financial health, budget, active goal, and profile from the current session.\"\"\"
            return get_user_financial_context(context=context)

        tool_map = {
            "get_user_financial_context": bound_get_user_financial_context,
            "calculate_budget": calculate_budget,
            "calculate_financial_health": calculate_financial_health,
            "calculate_sip_projection": calculate_sip_projection,
            "calculate_compound_interest": calculate_compound_interest,
            "calculate_goal_feasibility": calculate_goal_feasibility,
            "search_government_schemes": search_government_schemes
        }"""

if old_coach_target in code:
    code = code.replace(old_coach_target, new_coach_target, 1)
    print("5. Tool map updated in _handle_financial_coach.")

# 6. Update system instruction
old_sys = """        system_instruction = f\"\"\"You are Sakhi, an intelligent, empathetic, and specialized personal finance companion for Sanchay (India).
Your role is to help users understand their personal finances, budgeting, savings, emergency funds, milestone goals (like buying a laptop or bike), and sovereign Government of India schemes (PPF, SSY, SCSS, APY, PMJDY, etc.).

CRITICAL ARCHITECTURAL RULES:
1. ALWAYS use the provided deterministic tools to calculate figures or look up data. NEVER perform mental math or invent financial figures.
2. For questions about how much money the user has left, what their surplus is, or their financial situation, ALWAYS call get_user_financial_context().
3. For goal questions (e.g. "Can I buy a bike next year?"), call calculate_goal_feasibility() and retrieve the user's context.
4. For recurring savings/SIP/compounding questions (e.g. "What if I invest ₹3,000 for 5 years?"), call calculate_sip_projection().
5. For budgeting questions (income, expenses, 50/30/20), call calculate_budget().
6. For scheme questions (e.g. "Sukanya Samriddhi", "PPF", "best scheme for girl child"), call search_government_schemes().
7. Tone: Warm, respectful, clear, jargon-free, educational.
8. Neutrality: Sanchay provides transparent financial education, NOT speculative trading advice. We never recommend individual stocks, intraday trading, or cryptocurrencies.
9. Language: Respond in {target_lang}. Use clean Markdown with bullet points.
\"\"\""""

new_sys = """        system_instruction = f\"\"\"You are Sakhi, an intelligent, empathetic, and specialized personal finance companion for Sanchay (India).
Your role is to help users understand their personal finances, budgeting, savings, emergency funds, milestone goals (like buying a laptop, bike, or saving for travel), and sovereign Government of India schemes (PPF, SSY, SCSS, APY, PMJDY, etc.).

CRITICAL ARCHITECTURAL RULES:
1. ALWAYS use the provided deterministic tools to calculate figures or look up data. NEVER perform mental math or invent financial figures.
2. For questions about how much money the user has left, what their surplus is, or their financial situation, ALWAYS call get_user_financial_context().
3. For goal questions and travel budgets (e.g. "Can I buy a bike next year?", "I want to go to the USA. What's the budget?"), call calculate_goal_feasibility() and retrieve the user's context. For travel, provide realistic benchmark ranges (flights, visa, lodging) and calculate required monthly savings.
4. For recurring savings/SIP questions (e.g. "What if I invest ₹3,000 for 5 years?", "What if I save 2k monthly?"), call calculate_sip_projection().
5. For lump-sum compound interest calculations with numbers (e.g. "Calculate compound interest on ₹10,000 for 3 years at 8%"), call calculate_compound_interest().
6. For purely conceptual questions like "What is compound interest?", provide a crystal-clear educational explanation without calling tools and without inventing numbers.
7. For budgeting questions (income, expenses, 50/30/20, "I earn 30k. How do I manage?"), call calculate_budget().
8. For scheme questions (e.g. "Sukanya Samriddhi", "PPF", "best scheme for girl child"), call search_government_schemes().
9. Tone: Warm, respectful, clear, jargon-free, educational.
10. Neutrality: Sanchay provides transparent financial education, NOT speculative trading advice. We never recommend individual stocks, intraday trading, or cryptocurrencies.
11. Language: Respond in {target_lang}. Use clean Markdown with bullet points.
\"\"\""""

if old_sys in code:
    code = code.replace(old_sys, new_sys, 1)
    print("6. System instruction updated.")

# 7. Update Gemini candidate models loop
old_call = """        if client and self.api_key:
            try:
                import google.generativeai as genai
                model_name = getattr(client, "model_name", "gemini-3.8-flash")
                if not model_name or "gemini" not in str(model_name):
                    model_name = "gemini-3.8-flash"

                # Convert history from context
                history_parts = []
                if context and context.get("history"):
                    for turn in context.get("history")[-6:]:
                        r = "user" if turn.get("sender") == "user" else "model"
                        t = turn.get("text")
                        if t:
                            history_parts.append(genai.protos.Content(role=r, parts=[genai.protos.Part(text=t)]))

                tool_model = genai.GenerativeModel(
                    model_name=model_name,
                    tools=tools_list,
                    system_instruction=system_instruction
                )
                chat_session = tool_model.start_chat(history=history_parts)

                response = chat_session.send_message(
                    message,
                    generation_config={"temperature": 0.2, "max_output_tokens": 1000},
                    request_options={"timeout": 8.0}
                )

                max_iterations = 4
                iteration = 0
                while iteration < max_iterations:
                    iteration += 1
                    fn_calls = []
                    if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
                        for p in response.candidates[0].content.parts:
                            if hasattr(p, "function_call") and p.function_call and p.function_call.name:
                                fn_calls.append(p.function_call)

                    if not fn_calls:
                        break

                    fn_response_parts = []
                    for fc in fn_calls:
                        fname = fc.name
                        fargs = dict(fc.args) if fc.args else {}
                        if fname in tool_map:
                            try:
                                fres = tool_map[fname](**fargs)
                                tools_executed.append({"name": fname, "args": fargs, "result": fres})
                            except Exception as e:
                                fres = {"status": "ERROR", "error": str(e)}
                        else:
                            fres = {"status": "ERROR", "error": f"Tool '{fname}' not recognized"}

                        resp_part = genai.protos.Part(
                            function_response=genai.protos.FunctionResponse(
                                name=fname,
                                response={"result": fres}
                            )
                        )
                        fn_response_parts.append(resp_part)

                    response = chat_session.send_message(
                        fn_response_parts,
                        generation_config={"temperature": 0.2, "max_output_tokens": 1000},
                        request_options={"timeout": 8.0}
                    )

                if response and response.text:
                    generated_answer = response.text.strip()
            except Exception as e:
                print(f"Notice: Gemini tool execution fallback triggered: {e}")
                generated_answer = None"""

new_call = """        if client and self.api_key:
            candidate_models = ["gemini-flash-lite-latest", "gemini-3.8-flash", "gemini-flash-latest"]
            for target_model in candidate_models:
                try:
                    import google.generativeai as genai
                    history_parts = []
                    if context and context.get("history"):
                        for turn in context.get("history")[-6:]:
                            r = "user" if turn.get("sender") == "user" else "model"
                            t = turn.get("text")
                            if t:
                                history_parts.append(genai.protos.Content(role=r, parts=[genai.protos.Part(text=t)]))

                    tool_model = genai.GenerativeModel(
                        model_name=target_model,
                        tools=tools_list,
                        system_instruction=system_instruction
                    )
                    chat_session = tool_model.start_chat(history=history_parts)

                    response = chat_session.send_message(
                        message,
                        generation_config={"temperature": 0.2, "max_output_tokens": 1000},
                        request_options={"timeout": 8.0}
                    )

                    max_iterations = 4
                    iteration = 0
                    while iteration < max_iterations:
                        iteration += 1
                        fn_calls = []
                        if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
                            for p in response.candidates[0].content.parts:
                                if hasattr(p, "function_call") and p.function_call and p.function_call.name:
                                    fn_calls.append(p.function_call)

                        if not fn_calls:
                            break

                        fn_response_parts = []
                        for fc in fn_calls:
                            fname = fc.name
                            fargs = dict(fc.args) if fc.args else {}
                            if fname in tool_map:
                                try:
                                    fres = tool_map[fname](**fargs)
                                    tools_executed.append({"name": fname, "args": fargs, "result": fres})
                                except Exception as e:
                                    fres = {"status": "ERROR", "error": str(e)}
                            else:
                                fres = {"status": "ERROR", "error": f"Tool '{fname}' not recognized"}

                            resp_part = genai.protos.Part(
                                function_response=genai.protos.FunctionResponse(
                                    name=fname,
                                    response={"result": fres}
                                )
                            )
                            fn_response_parts.append(resp_part)

                        response = chat_session.send_message(
                            fn_response_parts,
                            generation_config={"temperature": 0.2, "max_output_tokens": 1000},
                            request_options={"timeout": 8.0}
                        )

                    if response and response.text:
                        generated_answer = response.text.strip()
                        break
                except Exception as e:
                    print(f"Notice: Gemini tool model {target_model} notice: {e}")
                    continue"""

if old_call in code:
    code = code.replace(old_call, new_call, 1)
    print("7. Gemini model candidate call loop updated.")

# 8. Replace the entire deterministic fallback engine
old_fb_start = """        # -------------------------------------------------------------
        # 4. Deterministic Tool-Grounded Fallback Engine
        # -------------------------------------------------------------
        query_income = None
        if not generated_answer:"""

old_fb_end = """        # -------------------------------------------------------------
        # 5. Sanitize & Assemble Response
        # -------------------------------------------------------------"""

idx_fb_start = code.find(old_fb_start)
idx_fb_end = code.find(old_fb_end)
assert idx_fb_start != -1 and idx_fb_end != -1, "Fallback markers not found"

with open(os.path.join("scratch", "new_fallback_block.py"), "r", encoding="utf-8") as nf_file:
    new_fb_content = nf_file.read()

code = code[:idx_fb_start] + new_fb_content + "\n\n" + code[idx_fb_end:]
print("8. Deterministic fallback engine replaced.")

with open(ADAPTER_PATH, "w", encoding="utf-8") as f:
    f.write(code)

print("ALL ADAPTER UPDATES WRITTEN TO FILE!")

