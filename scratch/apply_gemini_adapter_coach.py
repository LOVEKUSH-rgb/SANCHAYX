import os

ADAPTER_PATH = os.path.join(os.path.dirname(__file__), "..", "backend", "app", "services", "gemini_adapter.py")
ADAPTER_PATH = os.path.abspath(ADAPTER_PATH)

with open(ADAPTER_PATH, "r", encoding="utf-8") as f:
    code = f.read()

# 1. Update INTENTS dictionary
old_intents = '    "GREETING": "GREETING",\n    "OUT_OF_SCOPE": "OUT_OF_SCOPE"\n}'
new_intents = '    "GREETING": "GREETING",\n    "OUT_OF_SCOPE": "OUT_OF_SCOPE",\n    "FINANCIAL_COACH": "FINANCIAL_COACH"\n}'

if old_intents in code:
    code = code.replace(old_intents, new_intents)
    print("1. Updated INTENTS dict")
else:
    print("Notice: old_intents not found")

# 2. Add SPECULATIVE_TRADING_PATTERNS and FINANCIAL_COACH_PATTERNS right before OUT_OF_SCOPE_KEYWORDS
coach_patterns_code = '''
SPECULATIVE_TRADING_PATTERNS = [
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
    
    # Emergency Fund
    r'\\b(?:emergency\\s+fund|emergency\\s+cushion|emergency\\s+runway|emergency\\s+corpus|aapatkaleen\\s+nidhi|आपातकालीन\\s+निधि|इमरजेंसी\\s+फंड|आपत्कालीन\\s+निधी)\\b',
    r'\\b(?:why\\s+(?:do\\s+i\\s+need|is)\\s+an?\\s+emergency\\s+fund|how\\s+much\\s+emergency\\s+fund)\\b',
    
    # Compounding & Inflation
    r'\\b(?:compounding|compound\\s+interest|power\\s+of\\s+compounding|chakravriddhi|चक्रवृद्धि\\s*ब्याज|चक्रवाढ\\s*व्याज|চক্রবৃদ্ধি|చక్రవడ్డీ)\\b',
    r'\\b(?:inflation|mahangai|inflation\\s+rate|inflation\\s+effect|महंगाई|महागाई)\\b',
    
    # Milestone Savings Goals (laptop, bike, car, gadget, etc.)
    r'\\b(?:save|saving|bache|bachat|bachaye|kharidna|kharidne|plan\\s+for)\\s+(?:for\\s+)?(?:a\\s+)?(?:laptop|bike|car|scooter|motorcycle|phone|mobile|gadget|vehicle|trip|goal|milestone)\\b',
    r'\\b(?:laptop|bike|car|scooter|phone|mobile)\\s+(?:ke\\s+liye|sathi|jonno|kosam)\\s+(?:save|saving|bachat|invest|paise)\\b',
    r'\\b(?:can\\s+i\\s+achieve|goal\\s+feasibility|achieve\\s+my\\s+goal|target\\s+corpus|monthly\\s+shortfall|goal\\s+achievable|required\\s+monthly\\s+contribution)\\b'
]
'''

if "OUT_OF_SCOPE_KEYWORDS = [" in code and "SPECULATIVE_TRADING_PATTERNS" not in code:
    code = code.replace("OUT_OF_SCOPE_KEYWORDS = [", coach_patterns_code.strip() + "\n\nOUT_OF_SCOPE_KEYWORDS = [")
    print("2. Added SPECULATIVE_TRADING_PATTERNS and FINANCIAL_COACH_PATTERNS")
else:
    print("Notice: patterns already present or anchor not found")

# 3. Update extract_intent()
old_intent_head = '''        msg_lower = message.lower().strip()

        # 1. Hard refusal check (Precise regex boundaries)
        for kw in OUT_OF_SCOPE_KEYWORDS:
            pattern = r'\\b' + re.escape(kw) + r'\\b'
            if re.search(pattern, msg_lower):
                return "OUT_OF_SCOPE", []'''

new_intent_head = '''        msg_lower = message.lower().strip()

        # 1. Speculative trading / gambling / stock-picking hard refusal
        for pat in SPECULATIVE_TRADING_PATTERNS:
            if re.search(pat, msg_lower, re.IGNORECASE):
                return "OUT_OF_SCOPE", []'''

if old_intent_head in code:
    code = code.replace(old_intent_head, new_intent_head)
    print("3a. Updated speculative check in extract_intent")
else:
    print("Notice: old_intent_head not found")

# Insert coach check and general out-of-scope check right after scheme extraction in extract_intent
old_scheme_post = '''        # 2. Extract mentioned scheme identifiers from dynamic database
        extracted_schemes = self._extract_scheme_names(msg_lower)
        if not extracted_schemes and context:
            if context.get("scheme_id"):
                extracted_schemes = [context.get("scheme_id")]
            elif context.get("top_scheme"):
                extracted_schemes = [context.get("top_scheme")]'''

new_scheme_post = '''        # 2. Extract mentioned scheme identifiers from dynamic database
        extracted_schemes = self._extract_scheme_names(msg_lower)
        if not extracted_schemes and context:
            if context.get("scheme_id"):
                extracted_schemes = [context.get("scheme_id")]
            elif context.get("top_scheme"):
                extracted_schemes = [context.get("top_scheme")]

        # 2b. Educational financial coaching intent (SIP, 50/30/20, emergency fund, compounding, milestone goals)
        is_coach_query = any(re.search(p, msg_lower, re.IGNORECASE) for p in FINANCIAL_COACH_PATTERNS)
        is_page_coach = False
        if context and context.get("page") in ["FinancialHealth", "Goal"]:
            if any(w in msg_lower for w in ["budget", "surplus", "emergency", "runway", "score", "50", "30", "20", "saving", "income", "expense", "goal", "feasibility", "target", "contribution", "shortfall", "afford", "bajat", "बजट", "सरप्लस"]):
                is_page_coach = True

        if not extracted_schemes and (is_coach_query or is_page_coach):
            return "FINANCIAL_COACH", []

        # 2c. General non-financial Out-of-Scope check (weather, jokes, slang, off-topic)
        for kw in OUT_OF_SCOPE_KEYWORDS:
            pattern = r'\\b' + re.escape(kw) + r'\\b'
            if re.search(pattern, msg_lower):
                return "OUT_OF_SCOPE", []'''

if old_scheme_post in code:
    code = code.replace(old_scheme_post, new_scheme_post)
    print("3b. Added FINANCIAL_COACH and non-financial OOS routing in extract_intent")
else:
    print("Notice: old_scheme_post not found")

# 4. In _chat_government_schemes, dispatch FINANCIAL_COACH right after OUT_OF_SCOPE check
old_after_oos = '''        # -------------------------------------------------------------
        # 1. Handle Out of Scope Refusal
        # -------------------------------------------------------------
        if intent == "OUT_OF_SCOPE":'''

new_after_oos = '''        # -------------------------------------------------------------
        # 1. Handle Out of Scope Refusal
        # -------------------------------------------------------------
        if intent == "OUT_OF_SCOPE":'''

old_oos_block_end = '''                action_buttons=[
                    SakhiActionButton(label="Find My Schemes", action="navigate", payload={"path": "/profile"}),
                    SakhiActionButton(label="Explore Catalog", action="navigate", payload={"path": "/explore"})
                ]
            )'''

new_coach_dispatch = '''                action_buttons=[
                    SakhiActionButton(label="Find My Schemes", action="navigate", payload={"path": "/profile"}),
                    SakhiActionButton(label="Explore Catalog", action="navigate", payload={"path": "/explore"})
                ]
            )

        # -------------------------------------------------------------
        # 1b. Handle Educational Financial Coaching
        # -------------------------------------------------------------
        if intent == "FINANCIAL_COACH":
            return self._handle_financial_coach(message=message, language=language, context=context, user_name=user_name)'''

if old_oos_block_end in code and "if intent == \"FINANCIAL_COACH\":" not in code:
    code = code.replace(old_oos_block_end, new_coach_dispatch, 1)
    print("4. Added FINANCIAL_COACH dispatch in _chat_government_schemes")
else:
    print("Notice: coach dispatch already present or anchor not found")

with open(ADAPTER_PATH, "w", encoding="utf-8") as f:
    f.write(code)

print("Base modifications saved to gemini_adapter.py.")

