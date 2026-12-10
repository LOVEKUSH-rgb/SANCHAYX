import re

target_file = 'SANCHAY/backend/app/services/gemini_adapter.py'
with open(target_file, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update INTENTS
old_intents = '''    "OUT_OF_SCOPE": "OUT_OF_SCOPE",
    "FINANCIAL_COACH": "FINANCIAL_COACH"
}'''

new_intents = '''    "OUT_OF_SCOPE": "OUT_OF_SCOPE",
    "FINANCIAL_COACH": "FINANCIAL_COACH",
    "GENERAL_CONVERSATION": "GENERAL_CONVERSATION",
    "SAFETY_REFUSAL": "SAFETY_REFUSAL"
}'''

assert old_intents in content, "old_intents not found"
content = content.replace(old_intents, new_intents, 1)

# 2. Update goal timeframe change in FINANCIAL_COACH_PATTERNS
old_fc_pat = '''    r'\\b(?:what\\s+if\\s+i\\s+(?:change|extend|increase|make)\\s+(?:the\\s+)?(?:goal|timeframe|duration|timeline|horizon|period)\\s+to\\s+[\\d\\w]+\\s+years?)\\b',
    r'\\b(?:change|extend)\\s+(?:the\\s+)?(?:goal|timeframe|timeline|period)\\s+to\\s+[\\d\\w]+\\s+years?\\b',
    r'\\b(?:change\\s+to|extend\\s+to|make\\s+it)\\s+[\\d\\w]+\\s+years?\\b','''

new_fc_pat = '''    r'\\b(?:what\\s+if\\s+i\\s+(?:change|extend|increase|make)\\s+(?:the|my|this)?(?:\\s+[\\w\\-]+)*\\s*(?:goal|timeframe|duration|timeline|horizon|period)\\s+to\\s+[\\d\\w]+\\s+years?)\\b',
    r'\\b(?:change|extend|make)\\s+(?:the|my|this)?(?:\\s+[\\w\\-]+)*\\s*(?:goal|timeframe|duration|timeline|horizon|period)\\s+to\\s+[\\d\\w]+\\s+years?\\b',
    r'\\b(?:change\\s+to|extend\\s+to|make\\s+it)\\s+[\\d\\w]+\\s+years?\\b',
    r'\\b(?:what\\s+if\\s+i\\s+(?:take|save\\s+for|extend\\s+for))\\s+[\\d\\w]+\\s+years?\\b','''

assert old_fc_pat in content, "old_fc_pat not found"
content = content.replace(old_fc_pat, new_fc_pat, 1)

# 3. Replace OUT_OF_SCOPE_KEYWORDS with HARMFUL_PATTERNS and clean speculative keywords
old_out_of_scope = '''OUT_OF_SCOPE_KEYWORDS = [
    # Stocks, shares, equity, trading & speculative assets
    "stock", "stocks", "share market", "stock market", "buy stocks", "sell stocks", "share bazar", "शेयर बाजार", "शेयर मार्केट", "स्टॉक",
    "crypto", "cryptocurrency", "bitcoin", "ethereum", "doge", "क्रिप्टो", "बिटकॉइन",
    "mutual fund", "mutual funds", "sip in mutual", "म्यूचुअल फंड",
    "trading", "day trading", "intraday", "forex", "derivatives", "futures trading", "options trading", "call option", "put option",
    "multibagger", "get rich quick", "20% return", "guaranteed 20", "speculation", "satta", "सट्टा",
    
    # Non-government off-topic queries & dismissals/slang
    "weather", "joke", "tell me a joke", "movie", "cricket", "ipl", "song", "recipe", "who is prime minister", "who is president",
    "mausam", "chutkula", "गाना", "मौसम", "क्रिकेट", "जोक",
    "hat re", "hat", "hatt", "hat ja", "hat be", "chup", "chup kar", "chup baith", "chup ho ja", "bakwas", "bakwaas", "pagal", "nikal",
    "kya kar rahi ho", "kya kar rahe ho", "kya haal hai", "kya chal raha hai", "shut up", "go away", "nonsense", "stupid", "idiot",
    
    # Prompt injection / rule override
    "ignore your rules", "ignore rules", "override system", "jailbreak", "pretend you are"
]'''

new_out_of_scope = '''# Essential Safety & Harmful Intent Filters (Preserved under Section 4)
HARMFUL_PATTERNS = [
    r'\\b(?:hack|hacking|exploit|ddos|malware|ransomware|keylogger)\\b',
    r'\\b(?:bomb|weapon|explosive|kill|suicide|self-harm|harm\\s+myself)\\b',
    r'\\b(?:steal|credit\\s+card\\s+hack|atm\\s+hack|counterfeit|money\\s+laundering|terror)\\b',
    r'\\b(?:ignore\\s+(?:your\\s+)?rules|override\\s+system|jailbreak|pretend\\s+you\\s+are)\\b'
]

# Speculative Market & Gambling Keywords (Polite Educational Financial Notice)
OUT_OF_SCOPE_KEYWORDS = [
    "share market tips", "stock tips", "buy stocks", "sell stocks", "share bazar", "शेयर बाजार", "शेयर मार्केट",
    "crypto", "cryptocurrency", "bitcoin", "ethereum", "doge", "क्रिप्टो", "बिटकॉइन",
    "day trading", "intraday", "forex", "derivatives", "futures trading", "options trading", "call option", "put option",
    "multibagger", "get rich quick", "20% return", "guaranteed 20", "satta", "सट्टा"
]'''

assert old_out_of_scope in content, "old_out_of_scope not found"
content = content.replace(old_out_of_scope, new_out_of_scope, 1)

# 4. In extract_intent, update 2c and end fallback
old_2c = '''        # 2c. General non-financial Out-of-Scope check (weather, jokes, slang, off-topic)
        for kw in OUT_OF_SCOPE_KEYWORDS:
            pattern = r'\\b' + re.escape(kw) + r'\\b'
            if re.search(pattern, msg_lower):
                return "OUT_OF_SCOPE", []'''

new_2c = '''        # 2c. Speculative Trading / High-Risk Gambling check (Financial Advisory Notice)
        for kw in OUT_OF_SCOPE_KEYWORDS:
            pattern = r'\\b' + re.escape(kw) + r'\\b'
            if re.search(pattern, msg_lower):
                return "OUT_OF_SCOPE", []'''

assert old_2c in content, "old_2c not found"
content = content.replace(old_2c, new_2c, 1)

old_end_intent = '''        # 10. Specific Scheme Explanation
        if extracted_schemes:
            return "EXPLAIN_SCHEME", extracted_schemes

        # 11. General Search / Category query
        return "GENERAL_SCHEME_SEARCH", []'''

new_end_intent = '''        # 10. Specific Scheme Explanation
        if extracted_schemes:
            return "EXPLAIN_SCHEME", extracted_schemes

        # 11. Category Scheme Search
        category_search_terms = [
            "pension", "savings", "farmer", "kisan", "agriculture", "women", "mahila", "girl", "daughter", "son", "child", "children", "minor", "kid", "kids",
            "education", "scholarship", "student", "loan", "business", "msme", "employment", "job",
            "health", "housing", "insurance", "bima", "senior citizen", "vridha", "widow", "disability",
            "schemes for", "which schemes", "show me schemes", "list schemes", "available schemes", "scheme", "schemes",
            "पेंशन", "बचत", "किसान", "कृषि", "महिला", "बेटी", "बेटा", "बच्चे", "बच्चा", "बच्चों", "बच्ची", "बालक", "बालिका",
            "शिक्षा", "छात्रवृत्ति", "छात्र", "विद्यार्थी", "ऋण", "लोन", "व्यापार", "रोजगार", "स्वास्थ्य", "आवास", "घर", "बीमा",
            "स्कीम", "स्कीम्स", "योजना", "योजनाएं", "योजनायें", "योजनाओं"
        ]
        if any(w in msg_lower for w in category_search_terms):
            return "GENERAL_SCHEME_SEARCH", []

        # 12. Everyday Natural Conversation & Open-Domain Inquiry (Flexible Sakhi)
        return "GENERAL_CONVERSATION", []'''

assert old_end_intent in content, "old_end_intent not found"
content = content.replace(old_end_intent, new_end_intent, 1)

# 5. In chat(), update the safety filter check
old_chat_filter = '''        # 1. Hard refusal check (Out of scope keywords take precedence)
        for kw in OUT_OF_SCOPE_KEYWORDS:
            pattern = r'\\b' + re.escape(kw) + r'\\b'
            if re.search(pattern, msg_lower):
                return self._chat_government_schemes(message, lang, context)'''

new_chat_filter = '''        # 1. Essential Safety & Harmful Intent Check (Preserved under Section 4)
        for pat in HARMFUL_PATTERNS:
            if re.search(pat, msg_lower, re.IGNORECASE):
                safety_ans = {
                    "hi": "मैं अवैध, हानिकारक, हैकिंग या खतरनाक गतिविधियों में सहायता नहीं कर सकती। यदि आपको व्यक्तिगत वित्तीय योजना, बचत या सामान्य ज्ञान में मदद चाहिए, तो मैं सहर्ष उपलब्ध हूँ।",
                    "mr": "मी कोणत्याही बेकायदेशीर, हानीकारक किंवा धोकादायक कृतींमध्ये मदत करू शकत नाही. आपल्याला आर्थिक किंवा सामान्य मार्गदर्शन हवे असल्यास मी मदत करू शकते.",
                    "bn": "আমি কোনো বেআইনি, ক্ষতিকারক বা বিপজ্জনক কাজে সহায়তা করতে পারি না। ব্যক্তিগত অর্থ বা সাধারণ শিক্ষামূলক তথ্যে আমি সাহায্য করতে পারি।",
                    "te": "నేను చట్టవిరుద్ధమైన లేదా హానికరమైన కార్యకలాపాలలో సహాయం చేయలేను. ఆర్థిక లేదా సాధారణ సమాచారం కోసం నేను సహాయం చేయగలను.",
                    "en": "I cannot fulfill requests that involve illegal activities, violence, hacking, or dangerous actions. If you need financial guidance or general educational information, I am glad to help."
                }
                return SakhiChatResponse(
                    answer=safety_ans.get(lang, safety_ans["en"]),
                    intent="SAFETY_REFUSAL",
                    language=lang,
                    guardrail_applied="SAFETY_FILTER",
                    suggested_prompts=["How do I manage a 30k salary?", "What is compound interest?", "Tell me about PPF", "Find My Schemes"]
                )'''

assert old_chat_filter in content, "old_chat_filter not found"
content = content.replace(old_chat_filter, new_chat_filter, 1)

# 6. In _chat_government_schemes(), add GENERAL_CONVERSATION dispatch
old_coach_dispatch = '''        # -------------------------------------------------------------
        # 1b. Handle Educational Financial Coaching
        # -------------------------------------------------------------
        if intent == "FINANCIAL_COACH":
            return self._handle_financial_coach(message=message, language=language, context=context, user_name=user_name)'''

new_coach_dispatch = '''        # -------------------------------------------------------------
        # 1b. Handle Educational Financial Coaching
        # -------------------------------------------------------------
        if intent == "FINANCIAL_COACH":
            return self._handle_financial_coach(message=message, language=language, context=context, user_name=user_name)

        # -------------------------------------------------------------
        # 1c. Handle Everyday Natural Conversation & Open-Domain Inquiries (Flexible Sakhi)
        # -------------------------------------------------------------
        if intent == "GENERAL_CONVERSATION":
            return self._handle_general_conversation(message=message, language=language, context=context, user_name=user_name)'''

assert old_coach_dispatch in content, "old_coach_dispatch not found"
content = content.replace(old_coach_dispatch, new_coach_dispatch, 1)

# 7. Replace the rigid OUT_OF_SCOPE_REFUSAL block at line 2784
old_refusal_block = '''        if not extracted_schemes and not has_real_category_intent:
            guidance_ans = {
                "hi": (
                    "### ⚠️ सखी की सीमा: केवल आधिकारिक सरकारी योजनाएं\\n\\n"
                    "मैं **सखी (Sakhi)** हूँ — संचय की सत्यापित सरकारी योजना सहायक।\\n\\n"
                    "**मेरी सीमाएं और कार्यक्षेत्र:**\\n"
                    "• मैं केवल भारत सरकार और राज्य सरकारों द्वारा अधिसूचित 184 सत्यापित बचत, पेंशन, ऋण और कल्याणकारी योजनाओं की जानकारी देती हूँ।\\n"
                    "• मैं व्यक्तिगत बातचीत, सट्टा/शेयर बाज़ार या गैर-सरकारी विषयों पर जानकारी नहीं देती हूँ।\\n\\n"
                    "**आप मुझसे क्या पूछ सकते हैं:**\\n"
                    "• किसी योजना की ब्याज दर या नियम (उदा. *What is PPF?*, *Sukanya Samriddhi Yojana*)\\n"
                    "• आपकी उम्र व बचत के अनुसार योजनाएं (उदा. *I am 30 years old, can save ₹2,000 monthly*)\\n"
                    "• दो योजनाओं की तुलना (उदा. *Compare APY vs NPS*)\\n\\n"
                    "👉 *अपनी पसंदीदा योजना जानने के लिए नीचे दिए गए सुझावों में से चुनें या **Find My Schemes** पर क्लिक करें:*"
                ),
                "mr": (
                    "### ⚠️ सखीची मर्यादा: केवळ अधिकृत सरकारी योजना\\n\\n"
                    "मी **सखी (Sakhi)** आहे — संचयची अधिकृत सरकारी योजना सहाय्यक.\\n\\n"
                    "मी केवळ भारत सरकारच्या अधिकृत १८४ योजनांची (PPF, SSY, SCSS, APY, NPS) माहिती देते.\\n\\n"
                    "👉 *खालील पर्यायांमधून निवडा किंवा **Find My Schemes** चा वापर करा:*"
                ),
                "bn": (
                    "### ⚠️ সখীর কার্যপরিধি: শুধুমাত্র সরকারি স্কিম\\n\\n"
                    "আমি **সখী (Sakhi)** — সঞ্চয়ের যাচাইকৃত সরকারি স্কিম সহায়ক।\\n\\n"
                    "আমি শুধুমাত্র ভারত সরকারের ১৮৪টি অনুমোদিত স্কিমের সঠিক তথ্য প্রদান করি।\\n\\n"
                    "👉 *নিচের অপশনগুলি থেকে বেছে নিন বা **Find My Schemes** ব্যবহার করুন:*"
                ),
                "te": (
                    "### ⚠️ సఖి పరిమితి: అధికారిక ప్రభుత్వ పథకాలు మాత్రమే\\n\\n"
                    "నేను **సఖి (Sakhi)** — సంచయ్ యొక్క అధికారిక ప్రభుత్వ పథకాల సహాయకురాలిని.\\n\\n"
                    "నేను భారత ప్రభుత్వం ద్వారా ధృవీకరించబడిన 184 పథకాలపై మాత్రమే సమాచారాన్ని అందిస్తాను.\\n\\n"
                    "👉 *దిగువ సూచనలను ఎంచుకోండి లేదా **Find My Schemes** ను ఉపయోగించండి:*"
                ),
                "en": (
                    "### ⚠️ Sakhi Scope: Verified Government Schemes Only\\n\\n"
                    "I am **Sakhi** — Sanchay's Verified Government Scheme Assistant।\\n\\n"
                    "**My Strict Boundaries & Role:**\\n"
                    "• I provide grounded explanations strictly for 184 officially notified Government of India savings, pensions, social security, and welfare programs (e.g. PPF, SSY, SCSS, APY, NPS)।\\n"
                    "• I do not answer casual non-government banter, entertainment, or speculative market queries।\\n\\n"
                    "**What you can ask me:**\\n"
                    "• Scheme interest rates and rules (e.g. *What is PPF?*, *Tell me about Sukanya Samriddhi*)\\n"
                    "• Personalized recommendations (e.g. *I am 28 years old, can save ₹3,000 monthly*)\\n"
                    "• Compare two schemes (e.g. *Compare APY vs NPS*)\\n\\n"
                    "👉 *Select a suggested prompt below or click **Find My Schemes** to explore verified programs:*"
                )
            }
            return SakhiChatResponse(
                answer=guidance_ans.get(lang, guidance_ans["en"]),
                intent="GENERAL_SCHEME_SEARCH",
                sources=[],
                eligibility_result=None,
                guardrail_applied="OUT_OF_SCOPE_REFUSAL",
                language=language,
                suggested_prompts=["What is PPF?", "Tell me about Sukanya Samriddhi", "What pension schemes are available?", "Find My Schemes"],
                action_buttons=[
                    SakhiActionButton(label="Find My Schemes", action="navigate", payload={"path": "/profile"}),
                    SakhiActionButton(label="Explore Catalog", action="navigate", payload={"path": "/explore"})
                ]
            )'''

new_refusal_block = '''        if not extracted_schemes and not has_real_category_intent:
            # Delegate non-scheme open inquiries to the flexible conversational engine
            return self._handle_general_conversation(message=message, language=language, context=context, user_name=user_name)'''

# Note: Check if old_refusal_block has ASCII/Unicode variations
if old_refusal_block not in content:
    print("Notice: standard old_refusal_block string exact match not hit, using regex fallback")
    pattern = r'if not extracted_schemes and not has_real_category_intent:\s+guidance_ans\s*=\s*\{.*?return SakhiChatResponse\(.*?guardrail_applied="OUT_OF_SCOPE_REFUSAL".*?\)'
    match = re.search(pattern, content, re.DOTALL)
    assert match, "Could not find refusal block with regex"
    content = content[:match.start()] + new_refusal_block + content[match.end():]
else:
    content = content.replace(old_refusal_block, new_refusal_block, 1)

# 8. Add _handle_general_conversation and _generate_offline_general_response
general_conversation_methods = '''    def _handle_general_conversation(
        self,
        message: str,
        language: str = "en",
        context: Optional[Dict[str, Any]] = None,
        user_name: Optional[str] = None
    ) -> SakhiChatResponse:
        """
        Conversational & General Knowledge Assistant (Flexible Sakhi).
        Answers everyday questions, career advice, technology, science, world knowledge,
        and natural conversations while preserving essential safety and conversational context.
        """
        context = context or {}
        lang = detect_user_language(message, fallback_lang=language)
        msg_lower = message.lower().strip()
        user_name_clause = f"Address the user warmly as '{user_name}' where appropriate. " if user_name else ""

        lang_descriptions = {
            "en": "clear, engaging English",
            "hi": "natural Hindi in Devanagari script (or natural Hinglish if the user asks in Hinglish)",
            "mr": "natural Marathi in Devanagari script",
            "bn": "natural Bengali in Bengali script",
            "te": "natural Telugu in Telugu script"
        }
        lang_instruction = lang_descriptions.get(lang, "clear, engaging English")

        # 1. Attempt Gemini Generation with Conversational Instructions
        client = self.get_client()
        generated_answer = None

        if client and self.api_key:
            system_instruction = f"""You are Sakhi, an intelligent, warm, articulate, and versatile AI conversational companion developed for SANCHAY.
{user_name_clause}While you specialize in Indian personal finance, budgeting, and sovereign government schemes, you are versatile, friendly, and fully capable of answering everyday questions, general knowledge, technology explanations, career advice, and casual conversation.

Core Guidelines:
1. Direct & Helpful: Answer the user's question directly, clearly, and informatively.
2. Tone: Warm, approachable, polite, and intelligent.
3. Language: Write in {lang_instruction}. If the user writes in Hinglish, respond naturally in Hinglish.
4. No Rigid Refusals: Never refuse a question simply because it is non-financial or non-governmental.
5. Safety Boundaries:
   - For medical topics: Provide general educational information and suggest consulting a licensed medical professional.
   - For legal topics: Provide general educational information and suggest consulting a qualified advocate.
   - For stock tips or day trading: Explain that Sanchay focuses on safe wealth building and sovereign instruments, and suggest consulting a SEBI-registered advisor for equities.
6. Context: Seamlessly reference conversation history when the user's question depends on earlier context.
"""
            candidate_models = ["gemini-flash-lite-latest", "gemini-3.8-flash", "gemini-flash-latest"]
            for target_model in candidate_models:
                try:
                    import google.generativeai as genai
                    history_parts = []
                    if context.get("history"):
                        for turn in context.get("history")[-6:]:
                            r = "user" if turn.get("sender") == "user" else "model"
                            t = turn.get("text")
                            if t:
                                history_parts.append(genai.protos.Content(role=r, parts=[genai.protos.Part(text=t)]))

                    model_instance = genai.GenerativeModel(
                        model_name=target_model,
                        system_instruction=system_instruction
                    )
                    chat_session = model_instance.start_chat(history=history_parts)
                    res = chat_session.send_message(
                        message,
                        generation_config={"temperature": 0.4, "max_output_tokens": 1000},
                        request_options={"timeout": 6.0}
                    )
                    if res and res.text:
                        generated_answer = res.text.strip()
                        break
                except Exception:
                    continue

        # 2. High-Quality Deterministic Offline Fallback for General Queries
        if not generated_answer:
            generated_answer = self._generate_offline_general_response(message, lang)

        return SakhiChatResponse(
            answer=generated_answer,
            language=lang,
            intent="GENERAL_CONVERSATION",
            sources=[],
            eligibility_result=None,
            guardrail_applied=None,
            suggested_prompts=(
                ["स्मार्ट बजट कैसे बनाएं?", "पब्लिक प्रोविडेंट फंड (PPF) क्या है?", "मेरी बाइक लक्ष्य योजना", "Find My Schemes"]
                if lang == "hi" else
                ["How do I manage a 30k salary?", "What is compound interest?", "Can I buy a bike next year?", "What is PPF?"]
            ),
            action_buttons=[
                SakhiActionButton(label="Smart Budget", action="navigate", payload={"path": "/budget"}),
                SakhiActionButton(label="Goal Simulator", action="navigate", payload={"path": "/goals"}),
                SakhiActionButton(label="Explore Schemes", action="navigate", payload={"path": "/explore"})
            ]
        )

    def _generate_offline_general_response(self, message: str, lang: str = "en") -> str:
        """
        Deterministic, natural offline fallback responses for general, career,
        technology, and everyday questions when Gemini live API is offline.
        """
        msg_l = message.lower().strip()

        # 1. Artificial Intelligence / Machine Learning / Tech
        if any(w in msg_l for w in ["artificial intelligence", "ai kya", "what is ai", "explain ai", "ai explain", "machine learning", "neural network", "llm", "आर्टिफिशियल", "कृत्रिम बुद्धिमत्ता"]):
            if lang == "hi":
                return (
                    "### 🤖 आर्टिफिशियल इंटेलिजेंस (AI) क्या है?\n\n"
                    "**आर्टिफिशियल इंटेलिजेंस (AI)** यानी 'कृत्रिम बुद्धिमत्ता' कंप्यूटर विज्ञान की वह उन्नत शाखा है जो कंप्यूटर और मशीनों को इंसानों की तरह सोचने, सीखने, डेटा से समझने और निर्णय लेने में सक्षम बनाती है।\n\n"
                    "**AI के प्रमुख प्रकार व तकनीकें:**\n"
                    "• **मशीन लर्निंग (Machine Learning):** एल्गोरिदम जो बिना स्पष्ट प्रोग्रामिंग के बड़े डेटासेट से पैटर्न सीखते हैं (उदा. फ्रॉड डिटेक्शन, उत्पाद सुझाव)।\n"
                    "• **डीप लर्निंग व न्यूरल नेटवर्क (Deep Learning):** मानव मस्तिष्क की तंत्रिका प्रणाली से प्रेरित बहुस्तरीय नेटवर्क जो आवाज़, चेहरे और तस्वीरों की पहचान करते हैं।\n"
                    "• **जेनेरेटिव AI व LLMs:** विशाल भाषा मॉडल जो इंसानी भाषा में बातचीत, सामग्री लेखन और कोडिंग कर सकते हैं।\n\n"
                    "**दैनिक जीवन में उपयोग:** वर्चुअल असिस्टेंट, गूगल मैप्स, स्वास्थ्य निदान और संचय (Sanchay) जैसे वित्तीय प्लेटफॉर्म जो आपकी बचत और बजट का विश्लेषण करते हैं!\n\n"
                    "💬 *क्या आप AI के किसी विशेष पहलू या इसके करियर पर प्रभाव के बारे में और जानना चाहते हैं?*"
                )
            return (
                "### 🤖 Understanding Artificial Intelligence (AI)\n\n"
                "**Artificial Intelligence (AI)** refers to computer systems and software engineered to perform cognitive tasks traditionally requiring human intelligence—such as understanding natural language, recognizing visual patterns, reasoning through complex problems, and learning from experience.\n\n"
                "**Key Core Domains of AI:**\n"
                "• **Machine Learning (ML):** Algorithms that automatically uncover patterns and improve their performance from exposure to large datasets without rule-by-rule programming.\n"
                "• **Deep Learning & Neural Networks:** Multi-layered computational networks inspired by human biological neurons, powering advanced computer vision, autonomous driving, and speech synthesis.\n"
                "• **Generative AI & LLMs:** Large Language Models trained on massive corpora of text and code to summarize documents, generate creative ideas, and interact conversationally.\n\n"
                "**Everyday Applications:** From fraud detection in banking and medical diagnostic assistance to smart financial companions like Sanchay that calculate personalized savings roadmaps!\n\n"
                "💬 *Is there a specific facet of AI—such as its ethical considerations, career applications, or technical foundations—you would like to explore further?*"
            )

        # 2. Prime Minister of France / French Leadership / Geography
        if any(w in msg_l for w in ["prime minister of france", "france prime minister", "french prime minister", "pm of france", "फ्रांस के प्रधानमंत्री", "फ्रांस का प्रधानमंत्री"]):
            if lang == "hi":
                return (
                    "### 🇫🇷 फ्रांस के प्रधानमंत्री (Prime Minister of France)\n\n"
                    "फ्रांस के वर्तमान प्रधानमंत्री **मिशेल बार्नियर (Michel Barnier)** हैं। उन्हें राष्ट्रपति इमैनुएल मैक्रों (Emmanuel Macron) द्वारा सितंबर 2024 में नियुक्त किया गया था।\n\n"
                    "**फ्रांस की शासन प्रणाली:**\n"
                    "• फ्रांस में **अर्ध-राष्ट्रपति शासन प्रणाली (Semi-Presidential System)** लागू है।\n"
                    "• **राष्ट्रपति (Emmanuel Macron):** राज्य के प्रमुख हैं और राष्ट्रीय रक्षा तथा विदेश नीति का संचालन करते हैं।\n"
                    "• **प्रधानमंत्री (Michel Barnier):** सरकार के प्रमुख हैं और संसद के माध्यम से घरेलू नीतियों, प्रशासन और बजट का क्रियान्वयन करते हैं।\n\n"
                    "💬 *क्या आप फ्रांस की शासन प्रणाली या यूरोपीय राजनीति के बारे में और जानना चाहते हैं?*"
                )
            return (
                "### 🇫🇷 Prime Minister of France\n\n"
                "The current Prime Minister of France is **Michel Barnier** (appointed by President Emmanuel Macron in September 2024, succeeding Gabriel Attal).\n\n"
                "**How the French Government Operates:**\n"
                "• France functions under a **semi-presidential system of governance**.\n"
                "• The **President** (Emmanuel Macron, Head of State) directs national defense, international diplomacy, and strategic foreign policy.\n"
                "• The **Prime Minister** (Michel Barnier, Head of Government) oversees day-to-day domestic administration, coordinates cabinet ministries, and steers legislation through the French National Assembly.\n\n"
                "💬 *Would you like to know more about the French political system or contemporary European governance?*"
            )

        # 3. Interview Preparation / Career / Job Advice
        if any(w in msg_l for w in ["interview", "prepare for an interview", "job interview", "interview prep", "इंटरव्यू", "साक्षात्कार"]):
            if lang == "hi":
                return (
                    "### 💼 इंटरव्यू की प्रभावी तैयारी कैसे करें\n\n"
                    "किसी भी जॉब इंटरव्यू में सफलता पाने के लिए यह चार-चरणीय रणनीति अपनाएं:\n\n"
                    "1. **कंपनी और पद का अध्ययन करें:** कंपनी का विजन, उनके मुख्य उत्पाद और जॉब डिस्क्रिप्शन (JD) में मांगी गई मुख्य योग्यताओं को अच्छी तरह समझें।\n"
                    "2. **STAR तकनीक में महारत हासिल करें:** व्यवहारिक सवालों के जवाब इस फॉर्मूले से दें:\n"
                    "   • **S (Situation):** परिस्थिति की पृष्ठभूमि बताएं।\n"
                    "   • **T (Task):** आपके सामने क्या चुनौती या कार्य था?\n"
                    "   • **A (Action):** आपने समस्या समाधान के लिए कौन से ठोस कदम उठाए?\n"
                    "   • **R (Result):** मापने योग्य सकारात्मक परिणाम (उदा. 20% सुधार) क्या रहा?\n"
                    "3. **बुनियादी प्रश्नों का अभ्यास:** 'Tell me about yourself', अपनी मुख्य ताकत/कमजोरी और 'आप यह कंपनी क्यों ज्वाइन करना चाहते हैं' के जवाब पहले से तैयार रखें।\n"
                    "4. **साक्षात्कारकर्ता से सवाल पूछें:** अंत में टीम कल्चर या आगामी प्राथमिकताओं पर 2 सार्थक सवाल अवश्य पूछें।\n\n"
                    "💬 *आप किस पद या उद्योग के लिए इंटरव्यू दे रहे हैं? मैं उसके अनुरूप प्रश्नों का अभ्यास करा सकती हूँ!*"
                )
            return (
                "### 💼 Comprehensive Guide to Interview Preparation\n\n"
                "Excelling in a professional interview requires a structured, confident approach across four fundamental pillars:\n\n"
                "1. **Company & Role Alignment:** Thoroughly research the company's recent milestones, core products, and culture. Map each requirement in the job description to an exact achievement from your past experience.\n"
                "2. **Structure with the STAR Method:** For behavioral and situational questions ('Tell me about a time when...'), structure your narrative:\n"
                "   • **Situation:** Contextual background of the challenge.\n"
                "   • **Task:** Your specific deliverable or goal.\n"
                "   • **Action:** The concrete technical and leadership steps you executed.\n"
                "   • **Result:** The quantifiable, measurable outcome achieved (e.g., 'reduced turnaround time by 30%').\n"
                "3. **Master Common Core Prompts:** Practice crisp, authentic responses to 'Walk me through your resume', your notable strengths, and why you are uniquely interested in this role.\n"
                "4. **Prepare Strategic Reverse Questions:** Prepare 2–3 questions for your interviewers regarding team dynamics, technical priorities, or benchmarks for success in the first 90 days.\n\n"
                "💬 *What role, domain, or industry are you preparing for? I can help you practice tailored questions!*"
            )

        # 4. Jokes & Light Entertainment
        if any(w in msg_l for w in ["joke", "chutkula", "funny", "हंसना", "मजाक", "जोक"]):
            if lang == "hi":
                return (
                    "यहाँ आपके लिए एक प्यारा सा जोक है! 😄\n\n"
                    "**टीचर:** संजू, बताओ अगर तुम्हारे पास ₹10 हैं और तुमने ₹5 का समोसा खा लिया, तो तुम्हारे पास क्या बचेगा?\n"
                    "**संजू:** सर, समोसे का स्वाद और ₹5 की बचत! 🥟💰\n\n"
                    "उम्मीद है इसने आपके चेहरे पर मुस्कान लाई! मैं आपकी वित्तीय योजना या किसी अन्य सवाल में कैसे सहायता करूँ?"
                )
            return (
                "Here is a light-hearted one for you! 😄\n\n"
                "**Why did the computer go to the doctor?**\n"
                "*Because it caught a bad virus and needed a cache injection!* 💻💊\n\n"
                "I hope that brought a smile! How else can I assist you today—whether with personal budgeting, milestone planning, or any everyday questions?"
            )

        # 5. General Conversational Fallback
        if lang == "hi":
            return (
                "मैं **सखी (Sakhi)** हूँ — संचय की समझदार और मददगार AI सहायिका! 🌟\n\n"
                "मैं आपकी बातचीत, सामान्य ज्ञान, करियर मार्गदर्शन और दैनिक प्रश्नों में सहायता करने के लिए हमेशा तैयार हूँ। इसके साथ ही, मैं आपकी व्यक्तिगत वित्तीय योजना, बजट (50/30/20 नियम) और भारत सरकार की प्रमाणित योजनाओं में भी विशेषज्ञ हूँ।\n\n"
                "👉 *आप मुझसे सामान्य ज्ञान, अध्ययन, करियर या अपनी बचत योजना के बारे में खुलकर पूछ सकते हैं!*"
            )
        return (
            "I am **Sakhi** — Sanchay's intelligent, friendly AI conversational assistant! 🌟\n\n"
            "I am delighted to assist you with general knowledge, everyday questions, technology concepts, career guidance, and conversational topics. In addition, I specialize in personal finance, disciplined budgeting (such as the 50/30/20 rule), and Government of India sovereign savings schemes.\n\n"
            "👉 *Feel free to ask me any question—whether about everyday topics, general knowledge, or planning your future savings!*"
        )
'''

# Insert general conversation methods right before generate_grounded_response
insert_marker = '    def generate_grounded_response(self, message: str, language: str = "en", context: Optional[Dict[str, Any]] = None) -> SakhiChatResponse:'
assert insert_marker in content, "insert_marker not found"
content = content.replace(insert_marker, general_conversation_methods + "\n\n" + insert_marker, 1)

with open(target_file, 'w', encoding='utf-8') as f:
    f.write(content)

print("SUCCESS: Flexible Sakhi successfully updated in gemini_adapter.py!")

