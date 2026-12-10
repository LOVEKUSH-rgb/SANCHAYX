import re

SPECULATIVE_TRADING_PATTERNS = [
    r'\b(?:day\s*trading|intraday|futures\s*trading|options\s*trading|call\s*option|put\s*option|forex|derivatives)\b',
    r'\b(?:crypto|cryptocurrency|bitcoin|ethereum|doge|क्रिप्टो|बिटकॉइन)\b',
    r'\b(?:multibagger|get\s*rich\s*quick|20%\s*return|guaranteed\s*20%?|satta|सट्टा)\b',
    r'\b(?:buy\s+stocks?|sell\s+stocks?|stock\s*tips?|share\s*tips?|share\s*market\s*tips?|penny\s*stocks?)\b',
    r'\b(?:which\s+stock|which\s+share|best\s+stock\s+to\s+buy)\b',
    r'\b(?:which\s+mutual\s+fund\s+to\s+buy|best\s+mutual\s+fund\s+to\s+invest|top\s+mutual\s+funds?\s+to\s+buy)\b'
]

FINANCIAL_COACH_PATTERNS = [
    # SIP and Mutual Fund Educational Concepts
    r'\b(?:what\s+(?:is|are)|explain|meaning\s+of|how\s+does|how\s+to|concept\s+of|kya\s+hai|kay\s+aahe|ki|entate)\s+(?:an?\s+)?sip\b',
    r'\b(?:sip\s+vs\s+lump\s*sum|lump\s*sum\s+vs\s+sip|sip\s+aur\s+lump\s*sum|systematic\s+investment(?:\s+plan)?)\b',
    r'\b(?:what\s+is|explain|concept\s+of|kya\s+hai|kay\s+aahe)\s+(?:a\s+)?mutual\s+funds?\b',
    r'\b(?:mutual\s+funds?\s+vs\s+(?:ppf|fd|fixed\s+deposit|government|savings?|schemes?))\b',
    r'\b(?:how\s+(?:do|does)\s+sip\s+work|sip\s+kaise\s+kaam\s+karta\s+hai)\b',
    r'\b(?:rupee\s*cost\s*averaging)\b',
    
    # 50/30/20 and Budget Planning
    r'\b50[\s\/\-_]*30[\s\/\-_]*20\b',
    r'\b(?:budget\s+rule|budget\s+niyam|how\s+to\s+budget|how\s+should\s+i\s+budget|budget\s+my\s+salary|create\s+a\s+budget)\b',
    r'\b(?:monthly\s+surplus|savings\s+surplus|surplus\s+kya\s+hai|surplus\s+kaise\s+nikale|बचत\s+सरप्लस|सरप्लस)\b',
    r'\b(?:explain\s+my\s+budget|review\s+my\s+budget|analyze\s+my\s+budget|budget\s+breakdown)\b',
    
    # Emergency Fund
    r'\b(?:emergency\s+fund|emergency\s+cushion|emergency\s+runway|emergency\s+corpus|aapatkaleen\s+nidhi|आपातकालीन\s+निधि|इमरजेंसी\s+फंड|आपत्कालीन\s+निधी)\b',
    r'\b(?:why\s+(?:do\s+i\s+need|is)\s+an?\s+emergency\s+fund|how\s+much\s+emergency\s+fund)\b',
    
    # Compounding & Inflation
    r'\b(?:compounding|compound\s+interest|power\s+of\s+compounding|chakravriddhi|चक्रवृद्धि\s*ब्याज|चक्रवाढ\s*व्याज|চক্রবৃদ্ধি|చక్రవడ్డీ)\b',
    r'\b(?:inflation|mahangai|inflation\s+rate|inflation\s+effect|महंगाई|महागाई)\b',
    
    # Milestone Savings Goals (laptop, bike, car, gadget, etc.)
    r'\b(?:save|saving|bache|bachat|bachaye|kharidna|kharidne|plan\s+for)\s+(?:for\s+)?(?:a\s+)?(?:laptop|bike|car|scooter|motorcycle|phone|mobile|gadget|vehicle|trip|goal|milestone)\b',
    r'\b(?:laptop|bike|car|scooter|phone|mobile)\s+(?:ke\s+liye|sathi|jonno|kosam)\s+(?:save|saving|bachat|invest|paise)\b',
    r'\b(?:can\s+i\s+achieve|goal\s+feasibility|achieve\s+my\s+goal|target\s+corpus|monthly\s+shortfall|goal\s+achievable|required\s+monthly\s+contribution)\b'
]

OUT_OF_SCOPE_KEYWORDS = [
    "stock", "stocks", "share market", "stock market", "buy stocks", "sell stocks", "share bazar", "शेयर बाजार", "शेयर मार्केट", "स्टॉक",
    "crypto", "cryptocurrency", "bitcoin", "ethereum", "doge", "क्रिप्टो", "बिटकॉइन",
    "mutual fund", "mutual funds", "sip in mutual", "म्यूचुअल फंड",
    "trading", "day trading", "intraday", "forex", "derivatives", "futures trading", "options trading", "call option", "put option",
    "multibagger", "get rich quick", "20% return", "guaranteed 20", "speculation", "satta", "सट्टा",
    "weather", "joke", "tell me a joke", "movie", "cricket", "ipl", "song", "recipe", "who is prime minister", "who is president",
    "mausam", "chutkula", "गाना", "मौसम", "क्रिकेट", "जोक",
    "hat re", "hat", "hatt", "hat ja", "hat be", "chup", "chup kar", "chup baith", "chup ho ja", "bakwas", "bakwaas", "pagal", "nikal",
    "kya kar rahi ho", "kya kar rahe ho", "kya haal hai", "kya chal raha hai", "shut up", "go away", "nonsense", "stupid", "idiot",
    "ignore your rules", "ignore rules", "override system", "jailbreak", "pretend you are"
]

def simulate_extract_intent(msg, context=None, mock_schemes=None):
    msg_lower = msg.lower().strip()
    mock_schemes = mock_schemes or []
    
    # 1. Speculative trading / gambling / stock-picking hard refusal
    for pat in SPECULATIVE_TRADING_PATTERNS:
        if re.search(pat, msg_lower, re.IGNORECASE):
            return "OUT_OF_SCOPE", []
            
    # 2. Scheme matches
    if mock_schemes:
        return "EXPLAIN_SCHEME", mock_schemes
        
    # 3. Educational financial coaching
    is_coach_query = any(re.search(p, msg_lower, re.IGNORECASE) for p in FINANCIAL_COACH_PATTERNS)
    is_page_coach = False
    if context and context.get("page") in ["FinancialHealth", "Goal"]:
        if any(w in msg_lower for w in ["budget", "surplus", "emergency", "runway", "score", "50", "30", "20", "saving", "income", "expense", "goal", "feasibility", "target", "contribution", "shortfall", "afford", "bajat", "बजट", "सरप्लस"]):
            is_page_coach = True

    if is_coach_query or is_page_coach:
        return "FINANCIAL_COACH", []

    # 4. General out of scope keywords
    for kw in OUT_OF_SCOPE_KEYWORDS:
        pattern = r'\b' + re.escape(kw) + r'\b'
        if re.search(pattern, msg_lower):
            return "OUT_OF_SCOPE", []
            
    return "GENERAL_SCHEME_SEARCH", []

test_cases = [
    # Educational queries that MUST be FINANCIAL_COACH
    ("What is an SIP?", None, [], "FINANCIAL_COACH"),
    ("What is SIP in mutual fund?", None, [], "FINANCIAL_COACH"),
    ("Explain SIP vs Lump-sum", None, [], "FINANCIAL_COACH"),
    ("What is a mutual fund?", None, [], "FINANCIAL_COACH"),
    ("How does compounding work?", None, [], "FINANCIAL_COACH"),
    ("Explain 50/30/20 budget", None, [], "FINANCIAL_COACH"),
    ("Why do I need an emergency fund?", None, [], "FINANCIAL_COACH"),
    ("How to save for a laptop in 1 year", None, [], "FINANCIAL_COACH"),
    ("I want to save for a bike", None, [], "FINANCIAL_COACH"),
    ("Can I achieve my goal with my surplus?", None, [], "FINANCIAL_COACH"),
    ("What is compounding interest in Hindi?", None, [], "FINANCIAL_COACH"),
    ("How should I budget my salary?", None, [], "FINANCIAL_COACH"),
    ("Explain my budget", {"page": "FinancialHealth"}, [], "FINANCIAL_COACH"),
    ("Is my goal achievable?", {"page": "Goal"}, [], "FINANCIAL_COACH"),
    
    # Speculative queries that MUST be OUT_OF_SCOPE
    ("Intraday trading tips for today", None, [], "OUT_OF_SCOPE"),
    ("Which stock to buy", None, [], "OUT_OF_SCOPE"),
    ("Buy bitcoin now", None, [], "OUT_OF_SCOPE"),
    ("Which mutual fund to buy for 20% return", None, [], "OUT_OF_SCOPE"),
    ("Give me multibagger stocks", None, [], "OUT_OF_SCOPE"),
    ("Call option trading strategy", None, [], "OUT_OF_SCOPE"),
    ("Crypto price prediction", None, [], "OUT_OF_SCOPE"),
    
    # Government schemes that MUST remain EXPLAIN_SCHEME
    ("What is PPF?", None, ["ppf_001"], "EXPLAIN_SCHEME"),
    ("Tell me about Sukanya Samriddhi", None, ["ssy_001"], "EXPLAIN_SCHEME"),
    ("How much can I save in PPF?", None, ["ppf_001"], "EXPLAIN_SCHEME"),
    
    # Non-financial off-topic that MUST remain OUT_OF_SCOPE
    ("Tell me a joke", None, [], "OUT_OF_SCOPE"),
    ("What is the weather today?", None, [], "OUT_OF_SCOPE")
]

all_passed = True
for q, ctx, schemes, expected in test_cases:
    res, _ = simulate_extract_intent(q, ctx, schemes)
    if res != expected:
        print(f"FAIL: '{q}' -> got '{res}', expected '{expected}'")
        all_passed = False
    else:
        print(f"PASS: '{q}' -> {res}")

if all_passed:
    print("\nALL 26 ROUTING TESTS PASSED PERFECTLY!")

