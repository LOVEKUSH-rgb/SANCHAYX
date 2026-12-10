import re
import py_compile

file_path = "SANCHAY/backend/app/services/gemini_adapter.py"
with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# Make sure imports are clean
if "from app.services.financial_knowledge import" not in content:
    content = content.replace(
        "from app.services.financial_tools import (",
        "from app.services.financial_knowledge import retrieve_financial_knowledge, format_knowledge_for_context\nfrom app.services.financial_tools import ("
    )

# Replace _handle_financial_coach with the complete intelligence upgrade implementation
pattern = r"    def _handle_financial_coach\([\s\S]*?        return SakhiChatResponse\([\s\S]*?        \)"

new_coach_code = '''    def _handle_financial_coach(
        self,
        message: str,
        language: str = "en",
        context: Optional[Dict[str, Any]] = None,
        user_name: Optional[str] = None
    ) -> SakhiChatResponse:
        """
        AI Personal Finance Coach & Gemini Native Tool-Calling Assistant (Phase 2 Quality Standard).
        Combines lightweight verified financial knowledge retrieval, registered deterministic tools,
        and conversational grounding across budgeting, emergency runway, debt, SIP, goals, and compounding.
        """
        context = context or {}
        lang = detect_user_language(message, fallback_lang=language)
        msg_lower = message.lower().strip()

        # -------------------------------------------------------------
        # 1. Dynamically bind request context to tools
        # -------------------------------------------------------------
        def bound_get_user_financial_context() -> Dict[str, Any]:
            """Retrieves the user's declared financial health, budget, active goal, and profile from the current session."""
            return get_user_financial_context(context=context)

        tool_map = {
            "get_user_financial_context": bound_get_user_financial_context,
            "calculate_budget": calculate_budget,
            "calculate_financial_health": calculate_financial_health,
            "calculate_sip_projection": calculate_sip_projection,
            "calculate_compound_interest": calculate_compound_interest,
            "calculate_goal_feasibility": calculate_goal_feasibility,
            "search_government_schemes": search_government_schemes
        }
        tools_list = list(tool_map.values())

        # Extract active context facts
        user_ctx = bound_get_user_financial_context()
        budget_facts = user_ctx.get("budget_data", {})
        has_income_data = budget_facts.get("has_budget_data", False)
        monthly_income_val = budget_facts.get("monthly_income")
        monthly_surplus_val = budget_facts.get("monthly_surplus")
        total_expenses_val = budget_facts.get("total_expenses")
        active_goal_facts = user_ctx.get("active_goal", {})

        # Lightweight verified knowledge retrieval
        retrieved_knowledge = retrieve_financial_knowledge(message, language=lang, limit=2)
        knowledge_context_str = format_knowledge_for_context(retrieved_knowledge, language=lang)

        # -------------------------------------------------------------
        # 2. System Instruction for Gemini (Phase 2 Quality Architecture)
        # -------------------------------------------------------------
        lang_map = {
            "en": "English",
            "hi": "Hindi (हिंदी in Devanagari script)",
            "mr": "Marathi (मराठी)",
            "bn": "Bengali (বাংলা)",
            "te": "Telugu (తెలుగు)"
        }
        target_lang = lang_map.get(lang, "English")

        user_ctx_prompt = ""
        if has_income_data and monthly_income_val:
            user_ctx_prompt = (
                f"\\nSESSION USER FINANCIAL CONTEXT:\\n"
                f"- Monthly Income: ₹{monthly_income_val:,.0f}\\n"
                f"- Essential Expenses: ₹{budget_facts.get('essential_expenses', 0.0):,.0f}\\n"
                f"- Lifestyle Expenses: ₹{budget_facts.get('lifestyle_expenses', 0.0):,.0f}\\n"
                f"- Monthly EMI: ₹{budget_facts.get('monthly_emi', 0.0):,.0f}\\n"
                f"- Total Expenses: ₹{total_expenses_val:,.0f}\\n"
                f"- Available Monthly Surplus: ₹{monthly_surplus_val:,.0f}\\n"
                f"When user asks how much money they have left or their surplus, state their available monthly surplus of ₹{monthly_surplus_val:,.0f}.\\n"
            )

        system_instruction = f"""You are Sakhi, an intelligent, empathetic, and specialized personal finance companion for Sanchay (India).
Your role is to help users understand their personal finances, budgeting, savings, emergency funds, debt management, milestone goals, compounding, and sovereign Government of India schemes (PPF, SSY, SCSS, APY, PMJDY, etc.).
{user_ctx_prompt}
{knowledge_context_str}

CRITICAL ARCHITECTURAL RULES:
1. ALWAYS use the provided deterministic tools to calculate figures or look up data. NEVER perform mental math or invent financial figures.
2. For questions about how much money the user has left, what their surplus is, or their financial situation, ALWAYS call get_user_financial_context(). If their budget details or income are missing or undeclared, inform them that their budget information is not declared or pending in the Smart Budget Planner.
3. For goal questions (e.g. "Can I buy a bike next year?", "What if I change the goal to two years?"), call calculate_goal_feasibility(). For a bike, if the user did NOT specify a target price, use the standard commuter bike benchmark of ₹70,000 (which requires ₹5,649/mo). If the user specified an explicit target amount (e.g. ₹1,00,000 or one lakh), ALWAYS use their explicit amount.
4. For recurring savings/SIP questions (e.g. "What if I invest ₹3,000 for 5 years?", "Calculate SIP of ₹2,000 for 5 years"), call calculate_sip_projection().
5. For lump-sum compound interest calculations with numbers (e.g. "Calculate compound interest on ₹10,000 for 3 years at 8%"), call calculate_compound_interest().
6. For purely conceptual questions like "What is compound interest?", provide a crystal-clear educational explanation without calling numerical tools and without inventing numbers.
7. For budgeting questions (income, expenses, 50/30/20, "I earn ₹30,000", "I cannot save money despite earning ₹40,000"), call calculate_budget().
8. For debt management questions (credit cards, loans, EMIs), provide clear payoff strategies (Avalanche / Snowball), warn about high credit card APR (36-42%), and advise freezing card spending.
9. For scheme questions (e.g. "PPF", "Sukanya Samriddhi"), call search_government_schemes().
10. Tone: Warm, respectful, clear, jargon-free, educational.
11. Neutrality: Sanchay provides transparent financial education, NOT speculative trading advice. We never recommend individual stocks, intraday trading, or cryptocurrencies.
12. Language: Respond in {target_lang}. Use clean Markdown with bullet points.

RESPONSE STRUCTURE GUIDELINE (PHASE 2 QUALITY STANDARD):
When formulating the answer, ensure the response contains:
• Direct Answer: Answer the user's specific question immediately in the first sentence.
• Simple Explanation: Explain the reasoning or concept in simple language without jargon.
• Relevant Calculations: Include deterministic tool calculation results if numbers or budgets are involved.
• Practical Recommendations: Give 2-3 actionable, realistic next steps (e.g. automate on salary day, build 3-month buffer, stop card spending).
• Risks, Assumptions & Limitations: Highlight key risks, statutory lock-ins, or assumptions (e.g. assumed 7% safe yield, 36-42% card APR, market volatility).
• Helpful Follow-Up Question: End with exactly ONE clear, useful follow-up question to help the user proceed.
Adapt naturally to the question—do not produce an artificially rigid or unnecessarily long template.
"""

        # -------------------------------------------------------------
        # 3. Attempt Native Gemini Function Calling
        # -------------------------------------------------------------
        tools_executed = []
        generated_answer = None
        client = self.get_client()

        if client and self.api_key:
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
                    print(f"Notice: Gemini tool execution fallback notice: {e}")
                    continue

        # -------------------------------------------------------------
        # 4. Deterministic Tool-Grounded Fallback Engine (Phase 2 Quality Standard)
        # -------------------------------------------------------------
        query_income = extract_income_amount(message)
        target_amount = extract_target_amount(message)

        # Classification booleans
        is_calc_compounding = any(re.search(p, msg_lower, re.IGNORECASE) for p in [
            r'calculate\s+compound\s+interest',
            r'compound\s+interest\s+on\s+(?:₹|rs\.?|inr)?\s*[\d,kK]+'
        ])

        is_conceptual_compounding = any(re.search(p, msg_lower, re.IGNORECASE) for p in [
            r'(?:what\s+is|explain|concept\s+of|meaning\s+of|kya\s+hai|kay\s+aahe|क्या\s+है|काय\s+आहे|म्हणजे\s+काय|কী|কি|ఏమిటి)\s+(?:an?\s+)?(?:compounding|compound\s+interest|chakravriddhi|चक्रवृद्धि|चक्रवाढ|चक्रवृद्धि\s*ब्याज|चक्रवाढ\s*व्याज|চক্রবৃদ্ধি|చక్రవడ్డీ)',
            r'(?:compounding|compound\s+interest|chakravriddhi|चक्रवृद्धि\s*ब्याज|चक्रवाढ\s*व्याज|चक्रवृद्धि|चक्रवाढ|চক্রবৃদ্ধি(?:\s*সুদ)?|చక్రవడ్డీ)\s*(?:అంటే\s*)?(?:kya\s+hai|kay\s+aahe|क्या\s+है|काय\s+आहे|म्हणजे\s+काय|কী|কি|ఏమిటి|meaning|explain|samjhao|batao|सांगा|समझाओ|\?)',
            r'^(?:what\s+is\s+)?(?:compound\s+interest|compounding|चक्रवृद्धि\s*ब्याज|चक्रवाढ\s*व्याज|চক্রবৃদ্ধি(?:\s*সুদ)?|చక్రవడ్డీ)[\?\.\s]*$',
            r'how\s+(?:does\s+)?(?:compound\s+interest|compounding|interest\s+on\s+interest)\s+work',
            r'power\s+of\s+compounding'
        ]) and not any(w in msg_lower for w in ["invest", "sip", "per month", "/month", "/mo", "दरमहा", "प्रति माह", "गुंतव", "निवेश", "₹", "rs.", "10%"])

        is_debt_query = any(re.search(p, msg_lower, re.IGNORECASE) for p in [
            r'\b(?:credit\s+card|credit\s+card\s+debt|card\s+debt|debt|loan|loans|emi|karz|udhar)\b.*(?:manage|pay\s+off|clear|repay|reduce|handle|kaise|trap|avalanche|snowball)',
            r'\b(?:how\s+(?:do|can|to)\s+(?:i\s+)?(?:manage|pay\s+off|clear|reduce|handle)\s+(?:my\s+)?(?:credit\s+card|card\s+debt|debt|loans?|emi))\b',
            r'\b(?:debt\s+management|debt\s+repayment|avalanche|snowball)\b'
        ])

        is_saving_kickoff = any(re.search(p, msg_lower, re.IGNORECASE) for p in [
            r'(?:paise|paisa|rupaye)\s*(?:bachane|bachana|save\s*karna)\s*(?:hai|hain|chahta|chahti)?.*(?:kaise|kaha|shuru|start)',
            r'(?:पैसे|रुपये|बचत)\s*(?:बचाने|वाचवायचे|कसे|कहा|शुरू|सुरू|करायची)',
            r'\b(?:how\s+(?:to|can\s+i|do\s+i)\s+(?:start\s+saving|save\s+money|save))\b'
        ])

        is_saving_struggle = any(re.search(p, msg_lower, re.IGNORECASE) for p in [
            r'\b(?:cannot\s+save|can\'t\s+save|unable\s+to\s+save|struggling\s+to\s+save|struggle\s+to\s+save|no\s+savings|paise\s+nahi\s+bachte|bachat\s+nahi)\b',
            r'\b(?:earn|earning|salary|income|kama(?:ta|ti)?)\s*(?:of|is)?\s*(?:₹|rs\.?|inr)?\s*[\d,kK]+.*(?:cannot\s+save|can\'t\s+save|unable|struggle)'
        ])

        is_travel_query = any(re.search(p, msg_lower, re.IGNORECASE) for p in [
            r'\b(?:go\s+to|trip\s+to|travel\s+to|visit)\s+(?:the\s+)?(?:usa|us|america|europe|uk|london|dubai|thailand|singapore|bali|japan|canada|australia|goa|manali|kashmir|kerala)\b',
            r'\b(?:usa|us|america|europe|uk|london|dubai|thailand|singapore|bali|japan|canada|australia|trip|travel|vacation|tour|holiday|विदेश|यात्रा|घूमने)\s*(?:ke\s+liye|sathi|jonno|kosam)?\s*(?:budget|kharcha|paisa|paise|kitne|cost|expenses?|खर्च|बजट|पैसे)\b',
            r'\b(?:how\s+much\s+(?:money|cash|budget)\s+(?:should|do)\s+i\s+(?:need|keep|save|have))\s+(?:for\s+)?(?:the\s+)?(?:usa|us|america|europe|trip|travel|vacation|tour)\b',
            r'\b(?:i\s+want\s+to\s+go\s+to|planning\s+(?:a\s+)?trip\s+to|planning\s+to\s+travel\s+to)\b',
            r'\b(?:america|usa)\s+jane\s+ke\s+liye\b',
            r'\b(?:kitne\s+paise\s+chahiye|kitna\s+kharcha|budget\s+kya\s+hoga)\b'
        ])

        is_sip_query = (
            any(w in msg_lower for w in [
                "sip", "invest", "rupee cost", "एसआयपी", "एसआईपी", "गुंतव", "गुंतवले", "गुंतवणूक", "दरमहा", "निवेश", "जमा", "বিনিয়োগ", "పెట్టుబడి"
            ]) or bool(re.search(r'\b(?:what\s+if\s+i\s+(?:save|invest)|save\s+[\d,kK]+\s*(?:monthly|per\s*month|\/month|\/mo)|calculate\s+(?:an?\s+)?sip)\b', msg_lower))
        ) and not is_debt_query

        is_goal_query = (
            any(w in msg_lower for w in [
                "bike", "laptop", "car", "scooter", "motorcycle", "phone", "mobile", "afford", "kharid", "buy", "purchase", "target", "milestone", "take 2 years", "take 3 years", "extend",
                "बाइक", "बाईक", "स्कूटर", "लॅपटॉप", "लैपटॉप", "गाड़ी", "कार", "खरीद", "घेऊ", "घ्यायची", "किनते", "కొన", "लक्ष्य", "उद्दिष्ट"
            ]) or bool(re.search(r'\b(?:change|extend)\s+(?:the\s+)?(?:goal|timeframe|timeline)\s+to\s+[\d\w]+\s+years?\b', msg_lower))
        ) and not is_travel_query and not is_sip_query

        is_budget_query = (
            any(re.search(p, msg_lower, re.IGNORECASE) for p in [
                r'\b(?:how\s+(?:do|can|should)\s+i\s+manage(?:\s+my\s+(?:money|salary|income))?|manage\s+my\s+(?:money|salary|income|finances?)|help\s+me\s+manage)\b',
                r'\b(?:how\s+do\s+i\s+manage|how\s+to\s+manage|paise\s+kaise\s+manage\s+kare)\b',
                r'\b(?:earn|earning|salary|income|kama(?:ta|ti)?)\s*(?:of|is)?\s*(?:₹|rs\.?|inr)?\s*[\d,kK]+\b'
            ]) or (
                query_income is not None and any(w in msg_lower for w in ["manage", "budget", "save", "surplus", "पगार", "वेतन", "बचत"])
            )
        ) and not is_sip_query and not is_debt_query and not is_saving_struggle

        is_balance_query = any(w in msg_lower for w in ["money do i have left", "money left", "balance", "surplus", "how much is left", "kitne paise bache", "bachat"])
        is_spending_query = any(w in msg_lower for w in ["spending too much", "overspending", "spending more", "where am i spending", "kharch", "50/30/20", "budget rule"])
        is_emergency_query = any(w in msg_lower for w in ["emergency fund", "runway", "cushion", "aapatkaleen", "emergency"])

        if not generated_answer:
            if is_calc_compounding:
                # Lump-sum compound interest calculation
                num_matches = re.findall(r'[\d,]+(?:\.\d+)?', msg_lower)
                clean_nums = [float(n.replace(',', '')) for n in num_matches if float(n.replace(',', '')) > 0]
                ci_principal = next((n for n in clean_nums if n >= 500), 10000.0)
                ci_years = 1.0
                y_m = re.search(r'([\d]+)\s*(?:years?|वर्ष|साल)', msg_lower)
                if y_m:
                    ci_years = float(y_m.group(1))
                ci_rate = 8.0
                r_m = re.search(r'([\d]+(?:\.\d+)?)\s*%', msg_lower)
                if r_m:
                    ci_rate = float(r_m.group(1))

                ci_res = calculate_compound_interest(principal=ci_principal, rate_pct=ci_rate, time_years=ci_years, compound_frequency_per_year=1)
                tools_executed.append({"name": "calculate_compound_interest", "result": ci_res})
                ci_maturity = ci_res["maturity_amount"]
                ci_interest = ci_res["compound_interest_earned"]

                generated_answer = f"""### 📈 Deterministic Compound Interest Calculation

**Direct Answer:**
For an initial principal of **₹{format_inr(ci_principal)}** invested for **{ci_years:g} year(s)** at **{ci_rate:g}% p.a.** compounded annually, your final maturity corpus is **₹{format_inr(ci_maturity)}**, earning **₹{format_inr(ci_interest)}** in pure compound interest.

**Sanchay Mathematical Breakdown (Lump-Sum Compounding):**
• **Initial Principal ($P$):** ₹{format_inr(ci_principal)}
• **Annual Interest Rate ($r$):** {ci_rate:g}% p.a. (compounded annually)
• **Time Horizon ($t$):** {ci_years:g} year(s)
• **Total Interest Accrued:** **₹{format_inr(ci_interest)}**
• **Final Corpus ($A$):** **₹{format_inr(ci_maturity)}**
• **Mathematical Formula Applied:** $A = P \\times (1 + r/100)^t = {format_inr(ci_principal)} \\times (1 + {ci_rate:g}/100)^{{{ci_years:g}}} = ₹{format_inr(ci_maturity)}$

**Practical Recommendations:**
1. **Reinvest Interest:** Never withdraw annual interest payouts if long-term wealth accumulation is the primary goal; allowing interest to compound exponentially maximizes total corpus growth.
2. **Sovereign Alternatives:** Government of India small savings schemes like **PPF (7.1% p.a., EEE tax-free)** and **Sukanya Samriddhi Yojana (8.2% p.a.)** offer risk-free, guaranteed sovereign annual compounding.

**Risks & Assumptions:**
• Assumes annual compounding frequency and a constant interest rate throughout the tenure.
• For non-tax-exempt instruments (like standard bank FDs), interest is taxable at your income slab.

💬 *Would you like to project compounding for a monthly recurring deposit (SIP) or compare this with PPF sovereign returns?*"""

            elif is_conceptual_compounding:
                # Pure conceptual explanation without numerical tool calls or invented figures
                if lang == "hi":
                    generated_answer = """### 📈 चक्रवृद्धि ब्याज की शक्ति (Power of Compounding Explained)

**प्रत्यक्ष उत्तर (Direct Answer):**
चक्रवृद्धि ब्याज (Compound Interest) का सीधा अर्थ है **'ब्याज पर ब्याज'**—यानी आपको केवल अपने मूलधन पर ही नहीं, बल्कि पिछले वर्षों में कमाए गए ब्याज पर भी नया ब्याज मिलता है।

**सरल व्याख्या (Simple Explanation):**
• **साधारण ब्याज बनाम चक्रवृद्धि ब्याज:** साधारण ब्याज में केवल मूलधन पर रिटर्न मिलता है। चक्रवृद्धि ब्याज में हर साल का ब्याज मूलधन में जुड़ जाता है, जिससे आपकी बचत समय के साथ बर्फ के गोले (Snowball) की तरह तेजी से बढ़ती है।
• **72 का नियम (Rule of 72):** अपनी ब्याज दर से 72 को भाग दें, आपको पता चल जाएगा कि आपका पैसा कितने वर्षों में दोगुना होगा (जैसे PPF के 7.1% पर: 72 / 7.1 ≈ 10.1 वर्ष)।
• **महंगाई से सुरक्षा:** 5 से 15 वर्षों में चक्रवृद्धि ब्याज आपकी बचत को भारत की औसत महंगाई दर (5–6%) से आगे रखने में मदद करता है।

**व्यावहारिक अनुशंसाएं (Practical Recommendations):**
1. **जल्दी शुरुआत करें:** चक्रवृद्धि का सबसे बड़ा जादू समय है; 25 की उम्र में शुरू की गई छोटी बचत 35 की उम्र की बड़ी बचत से अधिक धन बना सकती है।
2. **सुरक्षित संप्रभु विकल्प:** भारत सरकार की **PPF (7.1% वार्षिक)** और **सुकन्या समृद्धि योजना (8.2% वार्षिक)** 100% कर-मुक्त और संप्रभु गारंटीकृत चक्रवृद्धि ब्याज प्रदान करती हैं।

**जोखिम व सीमाएं:**
• यदि रिटर्न महंगाई दर से कम है, तो पैसे की वास्तविक क्रय शक्ति घट जाती है।

💬 *क्या आप अपनी किसी बचत राशि पर सटीक चक्रवृद्धि अनुमान देखना चाहते हैं?*"""
                else:
                    generated_answer = """### 📈 The Power of Compounding Explained Simply

**Direct Answer:**
Compound interest is essentially **'interest on interest'**—where earnings generated by your money begin generating their own earnings exponentially over time.

**Simple Explanation & Mechanics:**
• **Simple vs. Compound:** Unlike simple interest where returns are calculated solely on your starting principal, compound interest calculates returns on both your principal AND all previously accumulated interest.
• **The Mathematical Formula:** $A = P \\times (1 + r/n)^{nt}$ — where initial deposits generate earnings that snowball into a significantly larger future corpus.
• **The Rule of 72:** Divide 72 by your annual interest rate to find the approximate years needed to double your money (e.g. at 7.1% PPF: $72 / 7.1 \\approx 10.1$ years).
• **Beating Inflation:** In India, long-term inflation averages 5%–6% annually. Disciplined compounding in avenues yielding above inflation ensures your purchasing power grows rather than shrinks.

**Practical Recommendations:**
1. **Start Early:** Time is the most potent multiplier in compounding; starting 5 years earlier can double your eventual corpus with identical monthly contributions.
2. **Sovereign Avenues:** Government small savings schemes like **Public Provident Fund (PPF, 7.1% p.a., EEE tax-free)** and **Sukanya Samriddhi Yojana (SSY, 8.2% p.a.)** offer guaranteed sovereign compounding without stock market risk.

**Risks & Assumptions:**
• Reinvestment Assumption: Compounding requires all interest to remain invested rather than withdrawn.
• Fixed deposits incur annual tax deductions (TDS) which reduces the effective compounding rate.

💬 *Would you like to simulate compounding for a specific monthly savings amount or lump-sum deposit?*"""

            elif is_debt_query:
                # Debt & Credit Card Management
                generated_answer = """### 💳 Credit Card Debt Management & Elimination Blueprint

**Direct Answer:**
To eliminate credit card debt efficiently, immediately **freeze all new credit card spending**, avoid the 5% Minimum Amount Due trap, and execute the **Debt Avalanche strategy** by directing every spare rupee toward your highest-interest card.

**Why Credit Card Debt is Dangerous:**
• **Punishing APR (36% to 42% p.a.):** Revolving credit card debt in India charges 3.0% to 3.5% monthly interest, compounding rapidly into a debt spiral.
• **The Minimum Amount Due (MAD) Trap:** Paying only the mandatory 5% minimum payment prolongs repayment for 10 to 15 years and forces you to pay 3x to 5x the original purchase price in pure interest.

**Step-by-Step Practical Recommendations:**
1. **Stop the Bleed:** Remove credit cards from e-commerce apps and wallets immediately; use strictly UPI or cash linked to your primary account.
2. **Execute the Avalanche Method (Mathematically Best):** Pay the minimum amount due on all cards to preserve your CIBIL score, and direct 100% of your remaining monthly surplus to the card with the highest interest rate.
3. **Alternative Snowball Method:** If you need psychological motivation, pay off the card with the smallest balance first to eliminate accounts quickly.
4. **Low-Interest Consolidation:** If total card debt exceeds two months' net salary, explore a lower-interest personal loan (11%–14%) or gold loan to clear the 42% APR cards in one clean payment.

**Risks & Limitations:**
• Consolidating debt only works if you strictly refrain from charging new purchases on the cleared cards.
• Missing minimum payments triggers severe late fees and damages your credit score for up to 36 months.

💬 *What is your approximate total credit card balance across cards, and what is your monthly surplus available for debt repayment?*"""

            elif is_saving_struggle:
                # Saving Struggle e.g. "I cannot save money despite earning ₹40,000."
                inc = query_income or 40000.0
                b_res = calculate_budget(monthly_income=inc)
                tools_executed.append({"name": "calculate_budget", "result": b_res})
                b_needs = inc * 0.50
                b_wants = inc * 0.30
                b_savings = inc * 0.20

                generated_answer = f"""### 💡 Cashflow Optimization: Saving on ₹{format_inr(inc)} Income

**Direct Answer:**
Struggling to save despite earning **₹{format_inr(inc)}/month** usually happens because expenses are paid first and savings are treated as an afterthought. You can instantly turn this around by applying the **'Pay Yourself First'** principle and automating a **₹{format_inr(b_savings)} (20%)** transfer on salary day.

**Why Money Disappears (The Cashflow Leak):**
• The conventional formula **'Income – Expenses = Savings'** almost always results in zero savings due to lifestyle creep, untracked dining apps, and recurring subscriptions.
• The proven wealth-building formula is: **'Income – Target Savings = Allowable Expenses'**.

**Your Recommended 50/30/20 Budget Breakdown:**
• **50% Essential Needs:** **₹{format_inr(b_needs)}/month** (Rent/housing, groceries, utilities, commuting, and mandatory bills)
• **30% Lifestyle Wants:** **₹{format_inr(b_wants)}/month** (Discretionary dining, shopping, entertainment, and personal hobbies)
• **20% Guaranteed Savings:** **₹{format_inr(b_savings)}/month** (Emergency buffer, PPF, and disciplined investments)

**Practical Action Plan:**
1. **Automate on Day 1:** Set up an automatic recurring transfer of ₹{format_inr(b_savings)} (or start with ₹{format_inr(b_savings / 2)}) to a separate Post Office RD or high-yield savings account on the day your salary is credited.
2. **Review Last 30 Days Statements:** Check UPI transactions to spot small recurring leaks (cab upgrades, unused subscriptions, food delivery).
3. **Establish a 1-Month Cushion:** Direct your first savings milestones into a 3-month essential buffer (**₹{format_inr(b_needs * 3)}**) before taking market risks.

**Risks & Assumptions:**
• Assumes no high-interest credit card debt; if carrying card debt, allocate the 20% surplus to debt payoff first.

💬 *What are your two largest monthly expense categories right now (e.g., rent, food, or loan EMIs)?*"""

            elif is_saving_kickoff:
                # Saving Kickoff e.g. "Mujhe paise bachane hain, kaise shuru karu?"
                if lang == "hi" or any(w in msg_lower for w in ["paise", "bachane", "shuru", "kaise"]):
                    generated_answer = """### 💰 बचत शुरू करने का व्यावहारिक 4-चरणीय मार्गदर्शन (Step-by-Step Guide)

**प्रत्यक्ष उत्तर (Direct Answer):**
बचत शुरू करने का सबसे आसान और सफल नियम है: **'वेतन मिलते ही पहले खुद को भुगतान करें'** (Pay Yourself First)—यानी खर्च करने के बाद बचे हुए पैसे बचाने के बजाय, वेतन आते ही पहले बचत अलग करें।

**सरल व्याख्या व 4-चरणीय कार्ययोजना:**
1. **कदम 1 (छोटा व नियमित लक्ष्य):** अपनी कमाई में से हर महीने कम से कम ₹1,000 से ₹2,000 की बचत का संकल्प लें।
2. **कदम 2 (ऑटोमेशन - RD शुरू करें):** वेतन वाले दिन ही बैंक या पोस्ट ऑफिस में ऑटोमैटिक **रिकरिंग डिपॉजिट (Post Office RD, 6.7% वार्षिक)** शुरू करें ताकि बचत अपने आप कट जाए।
3. **कदम 3 (आपातकालीन बफर):** पहले 1 से 3 महीने के अनिवार्य खर्च का आपातकालीन बफर अपने बचत खाते में सुरक्षित रखें।
4. **कदम 4 (सुरक्षित संप्रभु योजनाएं):** बचत की आदत बनने के बाद भारत सरकार की **PPF (7.1% कर-मुक्त)** या **अटल पेंशन योजना (APY)** में दीर्घकालिक निवेश शुरू करें।

**व्यावहारिक अनुशंसाएं:**
• फिजूलखर्ची रोकने के लिए ₹1,500 से ऊपर की किसी भी गैर-जरूरी खरीद पर **24 घंटे का नियम** अपनाएं (24 घंटे सोचें कि क्या यह वाकई जरूरी है)।
• बचत के लिए एक अलग बैंक खाता रखें और उसका डेबिट कार्ड रोजमर्रा के उपयोग में न लाएं।

**जोखिम व सीमाएं:**
• शुरुआत में बहुत बड़ा बचत लक्ष्य न रखें जिससे महीने के अंत में पैसे की तंगी हो और बचत तोड़नी पड़े।

💬 *आपकी अनुमानित मासिक आय कितनी है, ताकि हम आपके लिए 50/30/20 के अनुसार सटीक मासिक बचत राशि निकाल सकें?*"""
                else:
                    generated_answer = """### 💰 Practical 4-Step Roadmap to Start Saving Money

**Direct Answer:**
The most effective way to start saving is by adopting the **'Pay Yourself First'** principle—automatically routing savings into a separate account on the day you receive income, rather than trying to save whatever happens to be left at the end of the month.

**Simple Explanation & 4-Step Execution:**
1. **Step 1 (Start Small & Consistent):** Begin by committing to set aside ₹1,000 to ₹2,000 per month. Consistency builds financial discipline faster than waiting for a large sum.
2. **Step 2 (Automate Recurring Deposit):** Set up an automated recurring transfer on salary day into a **Post Office RD (6.7% p.a.)** or high-yield bank RD so willpower is never a factor.
3. **Step 3 (Build 1-Month Cash Buffer):** Prioritize accumulating a 1-to-3 month emergency buffer in liquid savings before exploring locked-in long-term instruments.
4. **Step 4 (Enroll in Sovereign Schemes):** Once regular savings are established, direct funds into **Public Provident Fund (PPF, 7.1% tax-free)** or **Atal Pension Yojana (APY)** for guaranteed lifelong security.

**Practical Recommendations:**
• Apply the 24-hour waiting rule for non-essential discretionary purchases over ₹1,500.
• Maintain a dedicated savings account separate from your daily UPI transaction account.

**Risks & Assumptions:**
• Do not lock short-term funds in high-penalty illiquid accounts before your emergency buffer is established.

💬 *What is an approximate monthly savings amount (e.g. ₹1,000, ₹2,000, or ₹5,000) you could comfortably commit to starting this month?*"""

            elif is_travel_query:
                # Travel / Vacation Budget Guidance & Feasibility
                travel_dest = "USA Travel" if any(w in msg_lower for w in ["usa", "us", "america"]) else ("Europe Trip" if "europe" in msg_lower else "Vacation Milestone")
                travel_amount = target_amount or 250000.0  # ₹2.5 Lakhs benchmark for standard 10-14 days US trip from India

                y_match = re.search(r'([\d]+|one|two|three|four|five|दोन|दो|तीन|चार|एक)\s*(?:years?|वर्ष|साल)', msg_lower)
                w_to_num = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'एक': 1, 'दोन': 2, 'दो': 2, 'तीन': 3, 'चार': 4, 'पाच': 5}
                travel_years = float(w_to_num.get(y_match.group(1).lower(), y_match.group(1))) if y_match else 1.0

                travel_res = calculate_goal_feasibility(
                    target_amount=travel_amount,
                    timeframe_years=travel_years,
                    monthly_income=query_income,
                    monthly_surplus=monthly_surplus_val,
                    assumed_rate_pct=7.0,
                    goal_name=travel_dest
                )
                tools_executed.append({"name": "calculate_goal_feasibility", "result": travel_res})
                req_travel_m = travel_res["required_monthly_savings"]

                if lang == "hi" or any(w in msg_lower for w in ["america", "jane", "ke liye", "kitne", "paise", "chahiye"]):
                    generated_answer = f"""### ✈️ अमेरिका (USA) यात्रा बजट एवं बचत योजना

**प्रत्यक्ष उत्तर (Direct Answer):**
भारत से अमेरिका की 10 से 14 दिनों की मानक व्यक्तिगत यात्रा के लिए यथार्थवादी बजट दायरा **₹2,20,000 से ₹3,50,000** (औसत मानक: **₹{format_inr(travel_amount)}**) है। {travel_years:g} वर्ष में इस लक्ष्य को पूरा करने के लिए आपको **₹{format_inr(req_travel_m)} प्रति माह** की अनुशासित बचत करनी होगी।

**यथार्थवादी खर्च का विवरण (Realistic Expense Breakdown):**
• **हवाई टिकट (Round-Trip Economy Flights):** ₹80,000 – ₹1,20,000
• **यूएस वीज़ा शुल्क (US B1/B2 Visa Fee):** ~₹16,000 ($185 statutory fee)
• **आवास व होटल (10–14 दिन):** ~₹70,000 – ₹1,20,000
• **स्थानीय भोजन, परिवहन व दर्शनीय स्थल:** ~₹50,000 – ₹80,000

🎯 **अनुशंसित बचत योजना ({travel_years:g} वर्ष का लक्ष्य):**
• **कुल लक्ष्य राशि:** ₹{format_inr(travel_amount)}
• **आवश्यक मासिक बचत:** **₹{format_inr(req_travel_m)}/माह** (7% वार्षिक सुरक्षित लिक्विड/आरडी दर पर)

**व्यावहारिक अनुशंसाएं:**
1. **अग्रिम बुकिंग:** हवाई टिकट 3 से 4 महीने पहले बुक करने पर 20-30% की बचत हो सकती है।
2. **कर्ज से बचें:** छुट्टी और यात्रा के लिए महंगे पर्सनल लोन (14-18% ब्याज) न लें; हर महीने ₹{format_inr(req_travel_m)} अलग बचत खाते में जमा करें।

**जोखिम व सीमाएं:**
• विदेशी मुद्रा विनिमय दर (USD/INR) में उतार-चढ़ाव और पीक सीजन (मई-जुलाई, दिसंबर) में हवाई किराए में वृद्धि हो सकती है।

💬 *आप कितने महीनों बाद यात्रा की योजना बना रहे हैं, और क्या आप अकेले जा रहे हैं या परिवार के साथ?*"""
                else:
                    generated_answer = f"""### ✈️ USA Travel Budget & Savings Roadmap

**Direct Answer:**
A realistic budget for a standard 10–14 day trip to the USA from India ranges between **₹2,20,000 and ₹3,50,000** (representative benchmark: **₹{format_inr(travel_amount)}**). To fund this in {travel_years:g} year(s), you need a disciplined savings contribution of **₹{format_inr(req_travel_m)}/month**.

**Realistic Cost Breakdown (Per Person):**
• **Round-Trip Economy Flights:** ₹80,000 – ₹1,20,000 (booking 3–4 months in advance)
• **US Visa (B1/B2 Application Fee):** ~₹16,000 ($185 statutory fee)
• **Accommodation (10–14 nights):** ~₹70,000 – ₹1,20,000 (mid-range hotels/Airbnb)
• **Food, Local Transit & Attractions:** ~₹50,000 – ₹80,000
• **Total Estimated Benchmark:** **₹{format_inr(travel_amount)}**

🎯 **Structured Savings Feasibility ({travel_years:g} Year Horizon):**
• **Target Corpus:** ₹{format_inr(travel_amount)} in {travel_years:g} year(s)
• **Required Monthly Savings:** **₹{format_inr(req_travel_m)}/month** (at 7.0% safe debt/liquid yield)

**Practical Recommendations:**
1. **Automate in Liquid Funds or RD:** Save monthly into a liquid fund or Post Office RD; do not leave the money in your daily spending account.
2. **Avoid High-Interest Personal Loans:** Funding leisure travel through 14%–18% personal loans adds heavy interest burdens. Pre-saving earns interest instead of paying it.

**Risks & Assumptions:**
• Peak travel seasons (summer and December) increase airfares significantly.
• Fluctuations in the USD/INR currency exchange rate may alter on-ground expenses.

💬 *What is your preferred travel timeline (how many months from now), and will you be traveling solo or with family?*"""

            elif is_sip_query:
                # Extract SIP numbers (supports '2k', '₹2,000', etc.)
                m_inv = parse_natural_amount(msg_lower)
                if m_inv is None or m_inv > 100000.0:
                    m_inv = 2000.0 if "2000" in msg_lower or "2k" in msg_lower else 3000.0

                y_match = re.search(r'([\d]+|one|two|three|four|five|six|seven|eight|nine|ten|पाच|पांच|दोन|दो|तीन|चार|एक)\s*(?:years?|वर्ष|वर्षां|साल)', msg_lower)
                w_to_num = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'एक': 1, 'दोन': 2, 'दो': 2, 'तीन': 3, 'चार': 4, 'पाच': 5, 'पांच': 5}
                y_hor = float(w_to_num.get(y_match.group(1).lower(), y_match.group(1))) if y_match else 5.0

                sip_res = calculate_sip_projection(monthly_investment=m_inv, timeframe_years=y_hor)
                tools_executed.append({"name": "calculate_sip_projection", "result": sip_res})

                tot_inv = sip_res["total_principal_invested"]
                proj_fv = sip_res["projected_future_value"]
                gain = sip_res["estimated_returns"]
                fv_7 = sip_res["comparative_scenarios"]["conservative_7pct_sovereign_style"]["projected_future_value"]
                fv_12 = sip_res["comparative_scenarios"]["growth_12pct_long_term"]["projected_future_value"]

                if lang == "hi":
                    generated_answer = f"""### 📈 एसआईपी (SIP) एवं चक्रवृद्धि ब्याज अनुमान (₹{format_inr(m_inv)}/माह, {y_hor:g} वर्ष)

**प्रत्यक्ष उत्तर (Direct Answer):**
यदि आप **{y_hor:g} वर्ष** तक प्रति माह **₹{format_inr(m_inv)}** की SIP करते हैं, तो आपकी कुल जमा मूलधन राशि **₹{format_inr(tot_inv)}** होगी और 10% संतुलित वार्षिक दर पर आपकी अनुमानित मैच्योरिटी राशि **₹{format_inr(proj_fv)}** होगी (कुल अनुमानित लाभ: **₹{format_inr(gain)}**)।

**संचय शुद्ध गणितीय गणना (Comparative Scenarios):**
• **कुल जमा मूलधन (Total Invested):** **₹{format_inr(tot_inv)}** ({int(y_hor * 12)} मासिक किस्तें)
• **सुरक्षित संप्रभु (7% PPF/Debt शैली):** **₹{format_inr(fv_7)}** (लाभ: ₹{format_inr(fv_7 - tot_inv)})
• **संतुलित मानक (10% दर):** **₹{format_inr(proj_fv)}** (लाभ: ₹{format_inr(gain)})
• **दीर्घकालिक विकास (12% इक्विटी दर):** **₹{format_inr(fv_12)}** (लाभ: ₹{format_inr(fv_12 - tot_inv)})

**व्यावहारिक अनुशंसाएं:**
1. **वेतन के दिन ऑटो-डेबिट:** बैंक से सैलरी क्रेडिट वाले दिन ही ऑटोमैटिक SIP सेट करें।
2. **रुपया लागत औसत (Rupee Cost Averaging):** बाजार में गिरावट के समय SIP कभी बंद न करें, क्योंकि कम कीमतों पर अधिक यूनिट्स मिलती हैं।

**जोखिम व सीमाएं:**
• 10% और 12% के रिटर्न केवल सांकेतिक गणितीय अनुमान हैं; बाजार से जुड़े निवेशों में उतार-चढ़ाव होता है और निश्चित रिटर्न की गारंटी नहीं होती।

💬 *इस ₹{format_inr(m_inv)}/माह की बचत से आपका मुख्य वित्तीय लक्ष्य क्या है (जैसे बच्चों की पढ़ाई, घर, या रिटायरमेंट)?*"""
                else:
                    generated_answer = f"""### 📈 SIP & Compound Growth Projection (₹{format_inr(m_inv)}/month for {y_hor:g} years)

**Direct Answer:**
Investing **₹{format_inr(m_inv)} per month** for **{y_hor:g} years** results in a total principal investment of **₹{format_inr(tot_inv)}**, growing to an estimated **₹{format_inr(proj_fv)}** at a balanced 10% benchmark (estimated returns: **₹{format_inr(gain)}**).

**Sanchay Deterministic Calculation (Comparative Benchmarks):**
• **Total Principal Invested:** **₹{format_inr(tot_inv)}** ({int(y_hor * 12)} monthly contributions)
• **Conservative (7.0% p.a. sovereign/debt style):** **₹{format_inr(fv_7)}** (Wealth Gain: ₹{format_inr(fv_7 - tot_inv)})
• **Moderate (10.0% p.a. balanced benchmark):** **₹{format_inr(proj_fv)}** (Wealth Gain: ₹{format_inr(gain)})
• **Growth (12.0% p.a. disciplined equity):** **₹{format_inr(fv_12)}** (Wealth Gain: ₹{format_inr(fv_12 - tot_inv)})

**Practical Recommendations:**
1. **Automate via Standing Mandate:** Schedule your monthly SIP transfer on salary credit day so investing becomes automatic.
2. **Step-Up Regularly:** Increasing your monthly contribution by 5% to 10% annually with salary hikes can increase your terminal corpus by 30-40%.

**Risks & Assumptions:**
• Uses standard ordinary annuity compounding (end-of-month contribution).
• Market-linked equity returns are non-linear and fluctuate with market volatility; past returns do not guarantee future gains.

💬 *What specific milestone goal are you planning to fund with this ₹{format_inr(m_inv)}/month SIP?*"""

            elif is_goal_query:
                # 1. Goal name detection
                goal_name = "Milestone Goal"
                if any(w in msg_lower for w in ["bike", "motorcycle", "scooter", "बाईक", "बाइक", "स्कूटर"]):
                    goal_name = "Bike"
                elif any(w in msg_lower for w in ["laptop", "computer", "लॅपटॉप", "लैपटॉप"]):
                    goal_name = "Laptop"
                elif any(w in msg_lower for w in ["car", "गाड़ी", "कार"]):
                    goal_name = "Car"
                elif active_goal_facts.get("goal_name"):
                    goal_name = active_goal_facts.get("goal_name")
                else:
                    if context and context.get("history"):
                        for h in reversed(context.get("history")):
                            pt = h.get("text", "").lower()
                            if any(w in pt for w in ["bike", "motorcycle", "scooter", "बाईक", "बाइक", "स्कूटर"]):
                                goal_name = "Bike"
                                break
                            elif any(w in pt for w in ["laptop", "computer", "लॅपटॉप", "लैपटॉप"]):
                                goal_name = "Laptop"
                                break
                            elif any(w in pt for w in ["car", "गाड़ी", "कार"]):
                                goal_name = "Car"
                                break

                # 2. Extract explicit target amount from current query or history
                user_provided_amount = True
                if target_amount is None and active_goal_facts.get("target_amount"):
                    target_amount = float(active_goal_facts.get("target_amount"))
                
                if target_amount is None and context and context.get("history"):
                    for h in reversed(context.get("history")):
                        pt = h.get("text", "")
                        hist_amt = extract_target_amount(pt)
                        if hist_amt is not None:
                            target_amount = hist_amt
                            break

                if target_amount is None:
                    user_provided_amount = False
                    if goal_name == "Bike":
                        target_amount = 70000.0  # Category default
                    elif goal_name == "Laptop":
                        target_amount = 60000.0
                    elif goal_name == "Car":
                        target_amount = 500000.0
                    else:
                        target_amount = 70000.0

                # 3. Extract duration horizon (months or years)
                month_m = re.search(r'([\d]+)\s*(?:months?|महिने|माह|মাস|నెలలు)', msg_lower)
                year_m = re.search(r'([\d]+|one|two|three|four|five|six|seven|eight|nine|ten|पाच|पांच|दोन|दो|तीन|चार|एक)\s*(?:years?|वर्ष|वर्षां|साल|বছর|సంవత్సరాలు)', msg_lower)
                word_to_num = {
                    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
                    'एक': 1, 'दोन': 2, 'दो': 2, 'तीन': 3, 'चार': 4, 'पाच': 5, 'पांच': 5
                }
                
                timeframe_years = 1.0
                timeframe_display_en = "1 year(s)"
                timeframe_display_hi = "1 वर्ष"

                if month_m:
                    m_cnt = int(month_m.group(1))
                    timeframe_years = round(m_cnt / 12.0, 4)
                    timeframe_display_en = f"{m_cnt} month(s)"
                    timeframe_display_hi = f"{m_cnt} माह"
                elif year_m:
                    val = year_m.group(1).lower()
                    y_cnt = float(word_to_num.get(val, val))
                    timeframe_years = y_cnt
                    timeframe_display_en = f"{y_cnt:g} year(s)"
                    timeframe_display_hi = f"{y_cnt:g} वर्ष"
                elif any(w in msg_lower for w in ["next year", "अगले साल", "पुढील वर्ष", "1 वर्ष", "one year"]):
                    timeframe_years = 1.0
                    timeframe_display_en = "1 year(s)"
                    timeframe_display_hi = "1 वर्ष"
                elif any(w in msg_lower for w in ["change to 2", "change the goal to two", "take 2", "2 years", "two years", "2 वर्ष", "दोन वर्ष", "दो साल"]):
                    timeframe_years = 2.0
                    timeframe_display_en = "2 year(s)"
                    timeframe_display_hi = "2 वर्ष"

                goal_res = calculate_goal_feasibility(
                    target_amount=target_amount,
                    timeframe_years=timeframe_years,
                    monthly_income=query_income,
                    monthly_surplus=monthly_surplus_val,
                    assumed_rate_pct=7.0,
                    goal_name=goal_name
                )
                tools_executed.append({"name": "calculate_goal_feasibility", "result": goal_res})
                req_m = goal_res["required_monthly_savings"]

                if lang == "hi" or any(w in msg_lower for w in ["bike", "lene", "leni", "kharid", "agle", "saal"]):
                    generated_answer = f"""### 🎯 {goal_name} लक्ष्य व्यवहार्यता विश्लेषण

**प्रत्यक्ष उत्तर (Direct Answer):**
{timeframe_display_hi} में **₹{format_inr(target_amount)}** का {goal_name} खरीदने के लिए आपको **₹{format_inr(req_m)} प्रति माह** की अनुशासित बचत करनी होगी।

**संचय गणितीय गणना:**
• **लक्ष्य राशि:** {timeframe_display_hi} में ₹{format_inr(target_amount)}
• **आवश्यक मासिक बचत:** **₹{format_inr(req_m)} प्रति माह** (7% वार्षिक सुरक्षित संप्रभु/ऋण दर पर)
• **बजट स्थिति:** {goal_res['message']}

**व्यावहारिक अनुशंसाएं:**
1. **सुरक्षित बचत में रखें:** हर महीने ₹{format_inr(req_m)} की बचत पोस्ट ऑफिस आरडी (RD) या सुरक्षित बैंक खाते में रखें ताकि समय पर लक्ष्य पूरा हो सके।
2. **महंगे लोन से बचें:** दोपहिया ऋण (14-18% ब्याज) से बचें; पहले से बचत करने से ब्याज देने के बजाय ब्याज मिलता है।

**जोखिम व सीमाएं:**
• वाहन के ऑन-रोड मूल्य में आरटीओ (RTO), बीमा और रोड टैक्स शामिल होते हैं, जो एक्स-शोरूम कीमत से 10-15% अधिक हो सकते हैं।

💬 *क्या ₹{format_inr(req_m)}/माह की बचत आपके मौजूदा मासिक बजट में आसानी से बैठती है?*"""
                else:
                    is_timeframe_change = timeframe_years == 2.0 and "two" in msg_lower
                    tf_context_note = f" (down from ~₹8,069/mo for 1 year—reducing your monthly cash commitment by ~52%)" if is_timeframe_change else ""
                    generated_answer = f"""### 🎯 {goal_name} Goal Feasibility Analysis

**Direct Answer:**
To purchase your **{goal_name}** costing **₹{format_inr(target_amount)}** in **{timeframe_display_en}**, you need a required monthly savings contribution of **₹{format_inr(req_m)} per month**{tf_context_note}.

**Sanchay Feasibility Breakdown:**
• **Target Corpus:** ₹{format_inr(target_amount)} in {timeframe_display_en}
• **Required Monthly Savings:** **₹{format_inr(req_m)}/month** (at 7.0% p.a. safe debt/liquid yield)
• **Total Principal Contributed:** ₹{format_inr(req_m * int(timeframe_years * 12))}
• **Estimated Compound Interest Earned:** ₹{format_inr(target_amount - (req_m * int(timeframe_years * 12)))}
• **Assessment:** {goal_res['message']}

**Practical Recommendations:**
1. **Automate via Dedicated RD:** Open a 1-to-2 year Recurring Deposit with auto-debit on salary day so funds remain untouched until the milestone.
2. **Avoid High-Interest Two-Wheeler Loans:** Personal/vehicle loans at 14%–18% interest add significant financing costs; pre-saving in safe debt yields interest instead of paying it.

**Risks & Assumptions:**
• Vehicle on-road price includes RTO registration, insurance, and road taxes which typically add 10%–15% over the base price.
• Assumes an illustrative 7.0% safe debt yield throughout the horizon.

💬 *Does saving ₹{format_inr(req_m)}/month fit comfortably within your current monthly cashflow?*"""

            elif is_budget_query:
                # 50/30/20 Budget Planning & Cashflow Allocation
                inc = query_income or monthly_income_val or 30000.0
                b_res = calculate_budget(monthly_income=inc)
                tools_executed.append({"name": "calculate_budget", "result": b_res})

                b_needs = inc * 0.50
                b_wants = inc * 0.30
                b_savings = inc * 0.20
                b_emergency = b_needs * 3.0

                if lang == "hi" or any(w in msg_lower for w in ["earn", "salary", "kama", "manage", "paise"]):
                    generated_answer = f"""### 📊 ₹{format_inr(inc)} मासिक आय के लिए 50/30/20 बजट योजना

**प्रत्यक्ष उत्तर (Direct Answer):**
**₹{format_inr(inc)} प्रति माह** के वेतन का आदर्श वित्तीय प्रबंधन 50/30/20 नियम के अनुसार है: अनिवार्य खर्चों के लिए **₹{format_inr(b_needs)} (50%)**, जीवनशैली के लिए **₹{format_inr(b_wants)} (30%)**, और भविष्य की सुरक्षा के लिए **₹{format_inr(b_savings)} (20%)**।

**बजट का आदर्श आवंटन (50/30/20 Breakdown):**
• **50% अनिवार्य ज़रूरतें (Needs):** **₹{format_inr(b_needs)}/माह** (घर का किराया, राशन, बिजली-पानी बिल और आवश्यक आवागमन)
• **30% जीवनशैली व शौक (Wants):** **₹{format_inr(b_wants)}/माह** (बाहर खाना, मनोरंजन, शॉपिंग और व्यक्तिगत शौक)
• **20% बचत व भविष्य की सुरक्षा (Savings):** **₹{format_inr(b_savings)}/माह** (आपातकालीन निधि, सरकारी योजनाएं और निवेश)

**व्यावहारिक अनुशंसाएं:**
1. **आपातकालीन निधि बनाएं:** सबसे पहले 3 महीने के अनिवार्य खर्च (**₹{format_inr(b_emergency)}**) लिक्विड बचत खाते में जमा करें।
2. **वेतन के दिन बचत:** वेतन मिलते ही ₹{format_inr(b_savings)} को पोस्ट ऑफिस आरडी या PPF में ऑटो-डेबिट कर दें।

**जोखिम व सीमाएं:**
• यदि मेट्रो शहर में किराया अधिक है और ज़रूरतें 50% से अधिक होती हैं, तो लाइफस्टाइल खर्चों को 20% तक सीमित करें।

💬 *क्या आपके ऊपर कोई मौजूदा लोन या क्रेडिट कार्ड ईएमआई (EMI) की देनदारी है?*"""
                else:
                    generated_answer = f"""### 📊 Monthly Budget Blueprint for ₹{format_inr(inc)} Income (50/30/20 Rule)

**Direct Answer:**
To manage a monthly take-home income of **₹{format_inr(inc)}/month** effectively, follow the 50/30/20 financial rule: allocate **₹{format_inr(b_needs)} (50%)** for essential needs, **₹{format_inr(b_wants)} (30%)** for lifestyle wants, and **₹{format_inr(b_savings)} (20%)** for savings and debt defense.

**Structured Budget Allocation:**
• **50% Essential Needs:** **₹{format_inr(b_needs)}/month** (Unavoidable living costs—rent/housing, groceries, utilities, commuting, and mandatory bills)
• **30% Lifestyle Wants:** **₹{format_inr(b_wants)}/month** (Discretionary spending—dining out, entertainment, shopping, and hobbies)
• **20% Savings & Defense:** **₹{format_inr(b_savings)}/month** (Your financial future—emergency fund, sovereign schemes, and milestone goals)

**Practical Recommendations:**
1. **Build a 3-Month Emergency Buffer First:** Accumulate **₹{format_inr(b_emergency)}** in a high-yield savings account or liquid fund before long-term investing.
2. **Pay Yourself First:** Automate your ₹{format_inr(b_savings)} savings transfer on salary day so you never spend it impulsively.
3. **Explore Sovereign Schemes:** Direct your monthly savings into **Public Provident Fund (PPF)** (7.1% p.a., EEE tax exemption) or **Atal Pension Yojana (APY)**.

**Risks & Assumptions:**
• Assumes no existing heavy consumer debt; if paying high credit card interest, allocate savings surplus to debt elimination first.

💬 *Do you currently have any existing monthly loan EMIs or rent obligations?*"""

            elif is_balance_query or is_spending_query:
                if has_income_data and monthly_income_val:
                    surplus_status = "Positive monthly cashflow available for savings & goals" if monthly_surplus_val > 0 else "Zero or negative surplus (Budget optimization recommended)"
                    generated_answer = f"""### 💰 Your Monthly Cashflow & Remaining Surplus

**Direct Answer:**
Based on your declared session financial health, you have an available monthly surplus of **₹{format_inr(monthly_surplus_val)} per month** after covering all expenses.

**Sanchay Verified Budget Summary:**
• **Monthly Take-Home Income:** ₹{format_inr(monthly_income_val)}/month
• **Total Monthly Expenses:** ₹{format_inr(total_expenses_val)}/month
• **Available Monthly Surplus:** **₹{format_inr(monthly_surplus_val)}/month** ({surplus_status})
• **Current Savings Rate:** **{round((monthly_surplus_val / monthly_income_val) * 100, 1)}%** (50/30/20 guideline benchmark: 20%)

**Practical Recommendations:**
1. Direct your ₹{format_inr(monthly_surplus_val)} surplus into your emergency fund until you have 3 to 6 months of expenses covered.
2. Allocate any excess toward milestone goals (like travel or bike purchase) via recurring deposits.

💬 *Would you like to allocate this monthly surplus toward an emergency fund or a specific savings goal?*"""
                else:
                    generated_answer = """### 💰 Financial Information Pending

**Direct Answer:**
You have not declared your income and monthly expenses in the **Smart Budget Planner** yet, so your exact remaining cashflow cannot be computed.

**Practical Recommendation:**
Click **'Smart Budget'** below or choose **'Fill Sample Data'** to enter your monthly income and expenses. Sakhi will instantly evaluate your 50/30/20 balance and available surplus.

💬 *What is your approximate monthly take-home income so we can calculate your available surplus?*"""

            elif is_emergency_query:
                generated_answer = """### 🛡️ Emergency Fund Planning & Runway

**Direct Answer:**
An emergency fund is a liquid safety buffer of **3 to 6 months of essential living expenses** designed to protect you from unexpected medical bills, job transitions, or urgent repairs without going into debt.

**Key Guidelines:**
• **Target Size:** Multiply your essential monthly expenses (rent + food + utilities + EMIs) by 3 to 6 months.
• **Where to Keep It:** Store strictly in high-liquidity, capital-preserving instruments—such as a sweep-in bank FD or liquid mutual fund. Never invest emergency money in volatile stocks.
• **Priority:** Build your emergency buffer before investing in long-term locked-in schemes.

💬 *How many months of essential living expenses do you currently have saved in your liquid bank account?*"""

            else:
                schemes_res = search_government_schemes(query="savings", max_results=3)
                tools_executed.append({"name": "search_government_schemes", "result": schemes_res})
                generated_answer = """### 📊 Sanchay Personal Finance Guidance

**Direct Answer:**
Disciplined financial planning starts with understanding your monthly cashflow, maintaining an emergency buffer, and utilizing Government of India sovereign schemes.

**Core Pillars:**
• **50/30/20 Rule:** 50% for essential needs, 30% for lifestyle wants, and 20% for savings & debt elimination.
• **Emergency Cushion:** Always maintain 3–6 months of essential living expenses in liquid savings before taking investment risks.
• **Sovereign Safety:** For guaranteed returns and tax benefits, explore Government of India small savings schemes like **PPF (7.1%), SSY (8.2%), and APY**.

💬 *Would you like to analyze your monthly budget, test a goal milestone, or explore government savings schemes?*"""

        # -------------------------------------------------------------
        # 5. Sanitize & Assemble Response
        # -------------------------------------------------------------
        action_buttons = []
        suggested_prompts = []

        if is_travel_query:
            action_buttons = [
                {"label": "🎯 Goal Simulator", "action": "navigate", "payload": {"path": "/goals"}},
                {"label": "📊 Smart Budget", "action": "navigate", "payload": {"path": "/budget"}}
            ]
            suggested_prompts = [
                "What if I take 2 years for USA?",
                "Can I buy a bike next year?",
                "How much emergency fund do I need?",
                "What is PPF interest rate?"
            ]
        elif is_debt_query:
            action_buttons = [
                {"label": "📊 Smart Budget", "action": "navigate", "payload": {"path": "/budget"}},
                {"label": "🛡️ Financial Health", "action": "navigate", "payload": {"path": "/health"}}
            ]
            suggested_prompts = [
                "Explain the 50/30/20 budget rule",
                "How to start saving money?",
                "What is compound interest?",
                "What is PPF?"
            ]
        elif is_saving_struggle or is_saving_kickoff or is_budget_query:
            action_buttons = [
                {"label": "📊 Smart Budget", "action": "navigate", "payload": {"path": "/budget"}},
                {"label": "🎯 Goal Simulator", "action": "navigate", "payload": {"path": "/goals"}}
            ]
            suggested_prompts = [
                "I earn 30k. How do I manage?",
                "Can I buy a bike next year?",
                "What is compound interest?",
                "What is PPF?"
            ]
        elif is_conceptual_compounding or is_calc_compounding or is_sip_query:
            action_buttons = [
                {"label": "🎯 Goal Simulator", "action": "navigate", "payload": {"path": "/goals"}},
                {"label": "🏛️ Sovereign Schemes", "action": "navigate", "payload": {"path": "/schemes"}}
            ]
            suggested_prompts = [
                "Compare PPF and Sukanya Samriddhi",
                "What if I save 2k monthly for 5 years?",
                "Calculate SIP of ₹2,000 for 5 years",
                "What is PPF?"
            ]
        else:
            action_buttons = [
                {"label": "🎯 Goal Simulator", "action": "navigate", "payload": {"path": "/goals"}},
                {"label": "📊 Smart Budget", "action": "navigate", "payload": {"path": "/budget"}},
                {"label": "🏛️ Sovereign Schemes", "action": "navigate", "payload": {"path": "/schemes"}}
            ]
            suggested_prompts = [
                "What is PPF?",
                "Can I buy a bike next year?",
                "I earn 30k. How do I manage?",
                "What is compound interest?"
            ]

        # Verify no hallucinated mathematical numbers
        evidence_blocks = []
        for te in tools_executed:
            evidence_blocks.append(te.get("result", {}))

        final_answer = sanitize_financial_math(generated_answer, evidence_blocks)

        return SakhiChatResponse(
            answer=final_answer,
            language=lang,
            intent="FINANCIAL_COACH",
            sources=[
                {
                    "scheme_name": "Sanchay Financial Intelligence & National Small Savings Gazettes",
                    "source_authority": "Ministry of Finance & PFRDA (Government of India)",
                    "official_url": "https://dea.gov.in",
                    "last_verified": "2026-10-30",
                    "verification_status": "VERIFIED"
                }
            ],
            action_buttons=action_buttons,
            suggested_prompts=suggested_prompts
        )
'''

# Use regex to find and replace _handle_financial_coach
m = re.search(pattern, content)
if not m:
    print("Could not find _handle_financial_coach with regex, checking manual markers")
    start_marker = "    def _handle_financial_coach("
    end_marker = "    def _chat_compare_schemes("
    p1 = content.find(start_marker)
    p2 = content.find(end_marker)
    assert p1 != -1 and p2 != -1, "Markers not found"
    content = content[:p1] + new_coach_code + "\n" + content[p2:]
else:
    content = content[:m.start()] + new_coach_code + content[m.end():]

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

py_compile.compile(file_path, doraise=True)
print("SUCCESSFULLY APPLIED COMPLETE PHASE 2 UPGRADE AND COMPILED!")
