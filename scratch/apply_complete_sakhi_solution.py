import os
import re

ADAPTER_PATH = os.path.join("backend", "app", "services", "gemini_adapter.py")

with open(ADAPTER_PATH, "r", encoding="utf-8") as f:
    code = f.read()

# -------------------------------------------------------------
# 1. Add calculate_compound_interest and tools import
# -------------------------------------------------------------
tool_import = """from app.services.financial_tools import (
    get_user_financial_context,
    calculate_budget,
    calculate_financial_health,
    calculate_sip_projection,
    calculate_compound_interest,
    calculate_goal_feasibility,
    search_government_schemes
)
"""

if "from app.services.financial_tools import" not in code:
    code = code.replace("from app.services.profile_extractor import (\n    extract_user_profile_facts,\n    ExtractedProfile\n)\n",
                        "from app.services.profile_extractor import (\n    extract_user_profile_facts,\n    ExtractedProfile\n)\n" + tool_import)
    print("1. Added financial_tools import.")
else:
    print("1. financial_tools import already present.")

# -------------------------------------------------------------
# 2. Add Helper Functions
# -------------------------------------------------------------
helpers_code = '''
def format_inr(number: float) -> str:
    """Formats a number in the Indian numbering system (e.g. 1,00,000)."""
    try:
        n = round(float(number))
        s = str(n)
        if len(s) <= 3:
            return s
        last_three = s[-3:]
        remaining = s[:-3]
        groups = []
        while len(remaining) > 2:
            groups.insert(0, remaining[-2:])
            remaining = remaining[:-2]
        if remaining:
            groups.insert(0, remaining)
        return ",".join(groups) + "," + last_three
    except Exception:
        return f"{number:,.0f}"


def parse_natural_amount(text: str) -> Optional[float]:
    """
    Parses natural currency and numeric amounts across Indian English, Hindi, and Hinglish.
    Supports:
    - 'one lakh', 'two lakh', '1.5 lakh', '1 lakh', '1 lac', 'ek lakh', 'do lakh'
    - '30k', '2k', '10k', '50k', '100k'
    - '30 thousand', 'tees hazar', '30 hazar'
    - '₹1,00,000', 'Rs. 100000', 'INR 100000', '100000 rupees'
    """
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
    """
    Extracts explicit milestone target amount from natural language queries.
    Supports Indian currency formats: ₹1,00,000, Rs. 100000, INR 1,00,000, 1.5 lakh, one lakh, 100000 rupees.
    Does not mistakenly extract income/salary figures as target amounts.
    """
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
    return parse_natural_amount(clean_text)
'''

if "def format_inr(" not in code:
    code = code.replace("def extract_numbers_and_percentages(text: str) -> List[str]:",
                        helpers_code.strip() + "\n\n\ndef extract_numbers_and_percentages(text: str) -> List[str]:")
    print("2. Added format_inr, parse_natural_amount, extract_income_amount, extract_target_amount.")
else:
    print("2. Helper functions already present.")

# -------------------------------------------------------------
# 3. Update INTENTS dict
# -------------------------------------------------------------
if '"FINANCIAL_COACH": "FINANCIAL_COACH"' not in code:
    code = code.replace('"OUT_OF_SCOPE": "OUT_OF_SCOPE"\n}',
                        '"OUT_OF_SCOPE": "OUT_OF_SCOPE",\n    "FINANCIAL_COACH": "FINANCIAL_COACH"\n}')
    print("3. Updated INTENTS dict with FINANCIAL_COACH.")
else:
    print("3. INTENTS dict already contains FINANCIAL_COACH.")

# -------------------------------------------------------------
# 4. Add SPECULATIVE_TRADING_PATTERNS & FINANCIAL_COACH_PATTERNS
# -------------------------------------------------------------
patterns_block = '''SPECULATIVE_TRADING_PATTERNS = [
    r'\\b(?:day\\s*trading|intraday|futures\\s*trading|options\\s*trading|call\\s*option|put\\s*option|forex|derivatives)\\b',
    r'\\b(?:crypto|cryptocurrency|bitcoin|ethereum|doge|क्रिप्टो|बिटकॉइन)\\b',
    r'\\b(?:multibagger|get\\s*rich\\s*quick|20%\\s*return|guaranteed\\s*20%?|satta|सट्टा)\\b',
    r'\\b(?:buy\\s+stocks?|sell\\s+stocks?|stock\\s*tips?|share\\s*tips?|share\\s*market\\s*tips?|penny\\s*stocks?)\\b',
    r'\\b(?:which\\s+stock|which\\s+share|best\\s+stock\\s+to\\s+buy)\\b',
    r'\\b(?:which\\s+mutual\\s+fund\\s+to\\s+buy|best\\s+mutual\\s+fund\\s+to\\s+invest|top\\s+mutual\\s+funds?\\s+to\\s+buy)\\b'
]

FINANCIAL_COACH_PATTERNS = [
    # SIP and Mutual Fund Educational Concepts
    r'\\b(?:what\\s+(?:is|are)|explain|meaning\\s+of|how\\s+does|how\\s+to|concept\\s+of|kya\\s+hai|kay\\s+aahe|ki|entate)\\s+(?:an?\\s+)?sip\\b',
    r'\\b(?:sip\\s+vs\\s+lump\\s*sum|lump\\s*sum\\s+vs\\s+sip|sip\\s+aur\\s+lump\\s*sum|systematic\\s+investment(?:\\s+plan)?)\\b',
    r'\\b(?:what\\s+is|explain|concept\\s+of|kya\\s+hai|kay\\s+aahe)\\s+(?:a\\s+)?mutual\\s+funds?\\b',
    r'\\b(?:mutual\\s+funds?\\s+vs\\s+(?:ppf|fd|fixed\\s+deposit|government|savings?|schemes?))\\b',
    r'\\b(?:how\\s+(?:do|does)\\s+sip\\s+work|sip\\s+kaise\\s+kaam\\s+karta\\s+hai)\\b',
    r'\\b(?:rupee\\s*cost\\s*averaging)\\b',
    
    # 50/30/20 and Budget Planning
    r'\\b50[\\s\\/\\-_]*30[\\s\\/\\-_]*20\\b',
    r'\\b(?:budget\\s+rule|budget\\s+niyam|how\\s+to\\s+budget|how\\s+should\\s+i\\s+budget|budget\\s+my\\s+salary|create\\s+a\\s+budget)\\b',
    r'\\b(?:monthly\\s+surplus|savings\\s+surplus|surplus\\s+kya\\s+hai|surplus\\s+kaise\\s+nikale|बचत\\s+सरप्लस|सरप्लस)\\b',
    r'\\b(?:explain\\s+my\\s+budget|review\\s+my\\s+budget|analyze\\s+my\\s+budget|budget\\s+breakdown)\\b',
    r'\\b(?:earn|salary|income|kama(?:ta|ti)?)\\s*[\\d,kK]+\\b',
    r'\\b(?:how\\s+(?:do|can|should)\\s+i\\s+manage(?:\\s+my\\s+(?:money|salary|income))?|manage\\s+my\\s+(?:money|salary|income|finances?)|help\\s+me\\s+manage)\\b',
    r'\\b(?:how\\s+do\\s+i\\s+manage|how\\s+to\\s+manage|paise\\s+kaise\\s+manage\\s+kare)\\b',
    r'(?:आय|वेतन|पगार|कमाई|कमवता|कमवितो)',
    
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
    r'(?:america|usa)\\s+jane\\s+ke\\s+liye',
    r'(?:kitne\\s+paise\\s+chahiye|kitna\\s+kharcha|budget\\s+kya\\s+hoga)',

    # Milestone Savings Goals & Natural Affordability (laptop, bike, car, gadget, etc.)
    r'\\b(?:can\\s+i\\s+(?:buy|get|afford|purchase|have|plan\\s+for))\\s+(?:a\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|house|flat|home|vehicle|trip|gadget)\\b',
    r'\\b(?:i\\s+want\\s+(?:to\\s+(?:buy|get|have)\\s+)?(?:a\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|gadget|vehicle))\\b',
    r'\\b(?:bike|laptop|car|scooter|motorcycle|phone|mobile)\\s+(?:worth|costing|costs?|cost|for|price)\\b',
    r'(?:बाइक|बाईक|कार|लॅपटॉप|लैपटॉप|गाड़ी|bike|car|laptop).*(?:खरीद|घेऊ|घ्यायची|किनते|కొన|leni|kharid)',
    r'(?:क्या\\s*मैं|काय\\s*मी).*(?:बाइक|बाईक|कार|लॅपटॉप)',
    r'\\b(?:can\\s+i\\s+afford|affordability\\s+of|afford\\s+a)\\b',
    r'\\b(?:how\\s+much\\s+(?:money|cash|balance)\\s+(?:do\\s+i\\s+have\\s+)?(?:left|remaining|bache))\\b',
    r'\\b(?:what\\s+is\\s+my\\s+(?:balance|surplus|remaining\\s+amount))\\b',
    r'\\b(?:where\\s+am\\s+i\\s+spending\\s+(?:too\\s+much|more|most|extra))\\b',
    r'\\b(?:am\\s+i\\s+(?:overspending|spending\\s+too\\s+much))\\b',
    r'\\b(?:what\\s+happens\\s+if\\s+i\\s+invest|what\\s+if\\s+i\\s+invest|invest\\s+(?:₹|rs\\.?|inr)?\\s*[\\d,kK]+(?:\\s*(?:per|\\/)\\s*month)?\\s*for\\s*[\\d\\w]+\\s*years?)\\b',
    r'\\b(?:what\\s+if\\s+i\\s+(?:save|invest)|save\\s+[\\d,kK]+\\s*(?:monthly|per\\s*month|\\/month|\\/mo))\\b',
    r'\\b(?:what\\s+if\\s+i\\s+increase\\s+(?:my\\s+)?(?:monthly\\s+)?savings?)\\b',
    r'\\b(?:what\\s+if\\s+i\\s+take\\s+[\\d\\w]+\\s+years?)\\b',
    r'(?:गुंतव|गुंतवले|गुंतवणूक|निवेश|जमा|বিনিয়োগ|పెట్టుబడి)',
    r'(?:दरमहा|प्रति\\s*माह|दर\\s*महिना|प्रति\\s*महिना|पाच\\s*वर्षांसाठी|काय\\s*होईल|क्या\\s*होगा)'
]
'''

if "SPECULATIVE_TRADING_PATTERNS = [" not in code:
    code = code.replace("OUT_OF_SCOPE_KEYWORDS = [", patterns_block.strip() + "\n\nOUT_OF_SCOPE_KEYWORDS = [")
    print("4. Added SPECULATIVE_TRADING_PATTERNS and FINANCIAL_COACH_PATTERNS.")
else:
    print("4. Patterns already present.")

# -------------------------------------------------------------
# 5. Update _init_client candidate models
# -------------------------------------------------------------
old_init = '''            for model_name in ["gemini-1.5-flash", "gemini-1.5-pro"]:'''
new_init = '''            for model_name in ["gemini-flash-lite-latest", "gemini-3.8-flash", "gemini-flash-latest"]:'''
if old_init in code:
    code = code.replace(old_init, new_init)
    print("5. Updated candidate models in _init_client.")

# -------------------------------------------------------------
# 6. Update extract_intent()
# -------------------------------------------------------------
old_extract_intent_start = '''    def extract_intent(self, message: str, context: Optional[Dict[str, Any]] = None) -> Tuple[str, List[str]]:
        msg_lower = message.lower().strip()

        # 1. Hard refusal check (Precise regex boundaries)
        for kw in OUT_OF_SCOPE_KEYWORDS:
            pattern = r'\\b' + re.escape(kw) + r'\\b'
            if re.search(pattern, msg_lower):
                return "OUT_OF_SCOPE", []'''

new_extract_intent_start = '''    def extract_intent(self, message: str, context: Optional[Dict[str, Any]] = None) -> Tuple[str, List[str]]:
        msg_lower = message.lower().strip()

        # 1. Speculative trading / gambling / stock-picking hard refusal
        for pat in SPECULATIVE_TRADING_PATTERNS:
            if re.search(pat, msg_lower, re.IGNORECASE):
                return "OUT_OF_SCOPE", []'''

if old_extract_intent_start in code:
    code = code.replace(old_extract_intent_start, new_extract_intent_start)
    print("6a. Updated start of extract_intent.")

old_post_scheme = '''        # 2. Extract mentioned scheme identifiers from dynamic database
        extracted_schemes = self._extract_scheme_names(msg_lower)
        if not extracted_schemes and context:
            if context.get("scheme_id"):
                extracted_schemes = [context.get("scheme_id")]
            elif context.get("top_scheme"):
                extracted_schemes = [context.get("top_scheme")]'''

new_post_scheme = '''        # 2. Extract mentioned scheme identifiers from dynamic database
        extracted_schemes = self._extract_scheme_names(msg_lower)
        if not extracted_schemes and context:
            if context.get("scheme_id"):
                extracted_schemes = [context.get("scheme_id")]
            elif context.get("top_scheme"):
                extracted_schemes = [context.get("top_scheme")]

        # 2b. Financial Coach & Wellness Intent Check (Goals, Travel, 50/30/20, Compounding, SIP)
        is_coach_query = any(re.search(pat, msg_lower, re.IGNORECASE) for pat in FINANCIAL_COACH_PATTERNS)
        if is_coach_query:
            # Prioritize financial coach unless user explicitly asks an informational query about a specific scheme
            if not extracted_schemes or any(w in msg_lower for w in [
                "bike", "laptop", "car", "scooter", "travel", "trip", "usa", "america", "manage", "budget",
                "earn", "salary", "spend", "surplus", "compounding", "compound interest", "sip", "save", "what if",
                "गुंतव", "गुंतवले", "गुंतवणूक", "दरमहा", "निवेश", "बाइक", "बाईक", "कार"
            ]):
                return "FINANCIAL_COACH", []'''

if old_post_scheme in code:
    code = code.replace(old_post_scheme, new_post_scheme)
    print("6b. Added FINANCIAL_COACH check in extract_intent.")

# -------------------------------------------------------------
# 7. Update chat() routing
# -------------------------------------------------------------
old_chat = '''    def chat(self, message: str, language: str = "en", context: Optional[Dict[str, Any]] = None) -> SakhiChatResponse:
        context = context or {}
        lang = detect_user_language(message, fallback_lang=language)
        msg_lower = message.lower().strip()

        # 1. Hard refusal check (Out of scope keywords take precedence)
        for kw in OUT_OF_SCOPE_KEYWORDS:
            pattern = r'\\b' + re.escape(kw) + r'\\b'
            if re.search(pattern, msg_lower):
                return self._chat_government_schemes(message, lang, context)

        # 2. Sakhi Query Domain Routing (FREE_BENEFITS, LIC, MIXED, or GOVERNMENT)
        domain = detect_query_domain(message, context=context)
        if domain == "FREE_BENEFITS":
            return handle_free_benefits_chat(message=message, user_profile=context.get("profile"), lang=lang, context=context)
        elif domain == "LIC":
            return handle_lic_chat(message=message, language=lang, context=context)
        elif domain == "MIXED":
            return handle_mixed_chat(
                message=message,
                language=lang,
                context=context,
                government_handler_fn=self._chat_government_schemes,
                free_benefits_handler_fn=handle_free_benefits_chat
            )

        return self._chat_government_schemes(message=message, language=lang, context=context)'''

new_chat = '''    def chat(self, message: str, language: str = "en", context: Optional[Dict[str, Any]] = None) -> SakhiChatResponse:
        context = context or {}
        lang = detect_user_language(message, fallback_lang=language)
        msg_lower = message.lower().strip()

        # 1. Speculative trading / gambling hard refusal check
        for pat in SPECULATIVE_TRADING_PATTERNS:
            if re.search(pat, msg_lower, re.IGNORECASE):
                return self._chat_government_schemes(message, lang, context)

        # 2. Sakhi Query Domain Routing (FREE_BENEFITS, LIC, MIXED, or FINANCIAL_COACH / GOVERNMENT)
        domain = detect_query_domain(message, context=context)
        if domain == "FREE_BENEFITS":
            return handle_free_benefits_chat(message=message, user_profile=context.get("profile"), lang=lang, context=context)
        elif domain == "LIC":
            return handle_lic_chat(message=message, language=lang, context=context)
        elif domain == "MIXED":
            return handle_mixed_chat(
                message=message,
                language=lang,
                context=context,
                government_handler_fn=self._chat_government_schemes,
                free_benefits_handler_fn=handle_free_benefits_chat
            )

        # 3. Check for Financial Coach Intent (Budgeting, Goals, Compounding, SIP, Cashflow)
        intent, schemes = self.extract_intent(message, context=context)
        if intent == "FINANCIAL_COACH":
            user_name = None
            if context and context.get("profile"):
                user_name = context.get("profile", {}).get("name")
            return self._handle_financial_coach(message=message, language=lang, context=context, user_name=user_name)

        return self._chat_government_schemes(message=message, language=lang, context=context)'''

if old_chat in code:
    code = code.replace(old_chat, new_chat)
    print("7. Updated chat() routing.")

# -------------------------------------------------------------
# 8. Insert _handle_financial_coach before generate_grounded_response
# -------------------------------------------------------------
with open(os.path.join("scratch", "complete_handler_code.py"), "r", encoding="utf-8") as h_file:
    handler_full_code = h_file.read()

target_gen = "    def generate_grounded_response(self, message: str, language: str = \"en\", context: Optional[Dict[str, Any]] = None) -> SakhiChatResponse:"
if "def _handle_financial_coach" not in code:
    code = code.replace(target_gen, handler_full_code + "\n\n" + target_gen)
    print("8. Inserted _handle_financial_coach.")
else:
    print("8. _handle_financial_coach already present.")

# -------------------------------------------------------------
# 9. Update out-of-scope refusal message in _chat_government_schemes
# -------------------------------------------------------------
new_guidance_dict = '''            guidance_ans = {
                "hi": (
                    "### 🛡️ सखी — संचय वित्तीय कल्याण एवं सरकारी योजना सहायिका\\n\\n"
                    "नमस्ते! मैं **सखी (Sakhi)** हूँ — आपकी व्यक्तिगत वित्तीय मार्गदर्शक और सरकारी योजना सहायिका।\\n\\n"
                    "**मैं इन विषयों में आपकी सहायता कर सकती हूँ:**\\n"
                    "• **आधिकारिक सरकारी योजनाएं:** PPF, सुकन्या समृद्धि (SSY), SCSS, APY, NPS व 180+ योजनाओं के नियम व ब्याज दरें।\\n"
                    "• **बजट व धन प्रबंधन:** 50/30/20 बजट नियम, आपातकालीन निधि, वेतन प्रबंधन (*उदा. 'I earn 30k. How do I manage?'*)।\\n"
                    "• **लक्ष्य एवं यात्रा योजना:** बाइक, लैपटॉप या विदेश यात्रा के लिए आवश्यक मासिक बचत (*उदा. 'Can I get a bike next year?'*)।\\n"
                    "• **बचत व चक्रवृद्धि गणना:** एसआईपी (SIP) और चक्रवृद्धि ब्याज की सटीक गणना।\\n\\n"
                    "⚠️ *कृपया ध्यान दें: मैं केवल व्यक्तिगत वित्त, बचत और सरकारी योजनाओं में मार्गदर्शन करती हूँ; सामान्य ज्ञान (Trivia), मनोरंजन या शेयर बाज़ार के सट्टा सुझावों का उत्तर नहीं देती।*\\n\\n"
                    "👉 *नीचे दिए गए सुझावों में से चुनें या अपना वित्तीय प्रश्न पूछें:*"
                ),
                "mr": (
                    "### 🛡️ सखी — संचय वित्तीय मार्गदर्शन व सरकारी योजना सहाय्यक\\n\\n"
                    "मी **सखी (Sakhi)** आहे — संचयची अधिकृत आर्थिक सल्लागार व सरकारी योजना सहाय्यक.\\n\\n"
                    "**मी खालील विषयांवर मार्गदर्शन करू शकते:**\\n"
                    "• भारत सरकारच्या १८४ अधिकृत योजना (PPF, SSY, SCSS, APY, NPS).\\n"
                    "• ५०/३०/२० बजेट नियम, मासिक बचत आणि उद्दिष्ट नियोजन (उदा. बाईक, लॅपटॉप, प्रवास खर्च).\\n"
                    "• चक्रवाढ व्याज आणि एसआयपी (SIP) गणितीय अंदाज.\\n\\n"
                    "⚠️ *मी केवळ वित्तीय नियोजन व सरकारी योजनांची माहिती देते; इतर सामान्य विषयांवर नाही.*"
                ),
                "bn": (
                    "### 🛡️ সখী — সঞ্চয় আর্থিক সুস্থতা ও সরকারি স্কিম সহায়ক\\n\\n"
                    "আমি **সখী (Sakhi)** — সঞ্চয়ের ব্যক্তিগত আর্থিক পরিকল্পনাকারী ও সরকারি স্কিম সহায়ক।\\n\\n"
                    "**আমি আপনাকে সাহায্য করতে পারি:**\\n"
                    "• ১৮৪টি অনুমোদিত সরকারি স্কিম (PPF, SSY, SCSS, APY, NPS) সংক্রান্ত তথ্যে।\\n"
                    "• ৫০/৩০/২০ বাজেট নিয়ম, লক্ষ্য সঞ্চয় (বাইক, ল্যাপটপ, ভ্রমণ বাজেট) এবং চক্রবৃদ্ধি সুদ গণনায়।\\n\\n"
                    "⚠️ *আমি শুধুমাত্র ব্যক্তিগত অর্থ ও সরকারি স্কিম বিষয়ে তথ্য প্রদান করি; সাধারণ ज्ञान বা বিনোদনমূলক প্রশ্নের নয়।*"
                ),
                "te": (
                    "### 🛡️ సఖి — సంచయ్ ఆర్థిక సంక్షేమం & ప్రభుత్వ పథకాల సహాయకురాలు\\n\\n"
                    "నేను **సఖి (Sakhi)** — సంచయ్ యొక్క వ్యక్తిగత ఆర్థిక సహాయకురాలిని.\\n\\n"
                    "**నేను సహాయం చేయగల అంశాలు:**\\n"
                    "• 184 అధికారిక ప్రభుత్వ పథకాలు (PPF, SSY, SCSS, APY, NPS).\\n"
                    "• 50/30/20 బడ్జెట్ ప్రణాళిక, లక్ష్య పొదుపు (బైక్, ల్యాప్‌టాప్, ప్రయాణ బడ్జెట్), చక్రవడ్డీ లెక్కింపు.\\n\\n"
                    "⚠️ *నేను వ్యక్తిగత ఫైనాన్స్ మరియు ప్రభుత్వ పథకాలపై మాత్రమే సమాచారాన్ని అందిస్తాను.*"
                ),
                "en": (
                    "### 🛡️ Sakhi — Sanchay Financial Wellness & Government Schemes Assistant\\n\\n"
                    "Hello! I am **Sakhi** — Sanchay's dedicated Personal Finance Guide and Sovereign Scheme Assistant.\\n\\n"
                    "**How I can assist you:**\\n"
                    "• **Verified Sovereign Schemes:** Exact rules, sovereign interest rates, and eligibility for PPF, SSY, SCSS, APY, NPS, and 180+ Central and State welfare programs.\\n"
                    "• **Budgeting & Cashflow Planning:** 50/30/20 rule, emergency fund runway, and salary management (e.g. *'I earn 30k. How do I manage?'*).\\n"
                    "• **Milestone Goals & Travel Budgets:** Feasibility and required monthly savings for buying a bike, laptop, or planning international travel (e.g. *'Can I buy a bike next year?'*).\\n"
                    "• **Compounding & SIP Math:** Conceptual explanations of compounding and deterministic SIP/lump-sum projections.\\n\\n"
                    "⚠️ *Scope Note: I focus strictly on personal financial education, budgeting, and sovereign schemes. I do not answer general world trivia, entertainment, or speculative stock trading questions.*\\n\\n"
                    "👉 *Select a prompt below or ask any personal finance question:*"
                )
            }'''

idx1 = code.find("guidance_ans = {")
idx2 = code.find("return SakhiChatResponse(\n                answer=guidance_ans.get(lang, guidance_ans[\"en\"])")
if idx1 != -1 and idx2 != -1:
    code = code[:idx1] + new_guidance_dict.strip() + "\n            }\n            " + code[idx2:]
    print("9. Replaced guidance_ans block with financial wellness & government schemes scope.")

with open(ADAPTER_PATH, "w", encoding="utf-8") as f:
    f.write(code)

print("SUCCESS: apply_complete_sakhi_solution executed completely!")
