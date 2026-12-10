    def _handle_financial_coach(
        self,
        message: str,
        language: str = "en",
        context: Optional[Dict[str, Any]] = None,
        user_name: Optional[str] = None
    ) -> SakhiChatResponse:
        """
        AI Financial Coach for First-Time Investors.
        Explains 50/30/20 budgeting, cashflow surplus, emergency funds, compounding,
        SIP vs lump-sum, and milestone savings (e.g. laptop, bike) in simple language.
        Strictly grounded in Sanchay pre-computed figures without recalculating formulas.
        """
        context = context or {}
        lang = language or "en"
        msg_lower = message.lower().strip()
        
        fin_health = context.get("financial_health") if isinstance(context.get("financial_health"), dict) else None
        goal_plan = context.get("goal_plan") if isinstance(context.get("goal_plan"), dict) else None

        # -------------------------------------------------------------
        # 1. Distinguish Missing Context from Genuine Zero Values
        # -------------------------------------------------------------
        has_income_data = False
        if fin_health and fin_health.get("monthly_income") is not None:
            inc = float(fin_health.get("monthly_income") or 0.0)
            if inc > 0:
                monthly_income_str = f"₹{inc:,.0f}/month"
                has_income_data = True
            else:
                monthly_income_str = "₹0 (Confirmed zero income)"
                has_income_data = True
        else:
            monthly_income_str = "Not yet entered in Budget Planner (Undeclared / Unknown)"

        essential_val = float(fin_health.get("essential_expenses", 0.0) or 0.0) if fin_health else 0.0
        essential_str = f"₹{essential_val:,.0f}/month" if has_income_data else "Not specified"

        lifestyle_val = float(fin_health.get("lifestyle_expenses", 0.0) or 0.0) if fin_health else 0.0
        lifestyle_str = f"₹{lifestyle_val:,.0f}/month" if has_income_data else "Not specified"

        if has_income_data:
            emi_val = float(fin_health.get("monthly_emi", 0.0) or 0.0)
            emi_str = "₹0/month (Confirmed: Zero active EMI debt)" if emi_val == 0 else f"₹{emi_val:,.0f}/month"

            surplus_val = float(fin_health.get("monthly_surplus", 0.0) or 0.0)
            is_surplus_pos = fin_health.get("is_surplus_positive", surplus_val > 0)
            surplus_status = "Positive monthly surplus available for savings & goals" if is_surplus_pos else "Zero or negative surplus (Budget optimization required)"
            surplus_str = f"₹{surplus_val:,.0f}/month ({surplus_status})"

            liquid_val = fin_health.get("liquid_savings")
            if liquid_val is not None:
                liquid_float = float(liquid_val or 0.0)
                if liquid_float == 0:
                    runway_str = "0.0 months (Confirmed: ₹0 liquid savings declared)"
                else:
                    runway_months = float(fin_health.get("emergency_runway_months", 0.0) or 0.0)
                    runway_str = f"{runway_months:.1f} months of essential living expenses (from ₹{liquid_float:,.0f} liquid savings)"
            else:
                runway_str = "Unknown (Liquid savings not declared - never assume zero or vulnerable without data)"

            health_score_val = fin_health.get("health_score", 0)
            score_grade_val = fin_health.get("score_grade", "UNSPECIFIED")
            health_score_str = f"{health_score_val} / 100 ({score_grade_val})"

            bb = fin_health.get("budget_breakdown")
            if isinstance(bb, dict):
                breakdown_str = f"Needs: {bb.get('needs_percentage', 0)}% (Guideline: 50%), Wants: {bb.get('wants_percentage', 0)}% (Guideline: 30%), Savings: {bb.get('savings_percentage', 0)}% (Guideline: 20%)"
            else:
                breakdown_str = "Breakdown pending"
        else:
            emi_str = "Not specified"
            surplus_str = "Unknown (Income not declared)"
            runway_str = "Unknown (Liquid savings not declared - never assume zero without user data)"
            health_score_str = "Not calculated yet (Requires budget inputs in Budget Planner)"
            breakdown_str = "Not calculated yet"

        # Goal Plan Context
        has_goal_plan = False
        if goal_plan and isinstance(goal_plan, dict) and float(goal_plan.get("target_amount") or 0.0) > 0:
            has_goal_plan = True
            goal_name = goal_plan.get("goal_name", "Financial Milestone")
            target_amt_val = float(goal_plan.get("target_amount", 0.0))
            target_amount_str = f"₹{target_amt_val:,.0f}"
            horizon_years_str = f"{goal_plan.get('horizon_years', 0)} years"
            initial_amt_str = f"₹{float(goal_plan.get('initial_amount', 0.0)):,.0f}"
            proposed_contr_str = f"₹{float(goal_plan.get('proposed_monthly_contribution', 0.0)):,.0f}/month"
            required_contr_val = float(goal_plan.get("required_monthly_contribution", 0.0))
            required_contr_str = f"₹{required_contr_val:,.0f}/month (Pre-computed mathematically by Sanchay engine)"
            future_val_str = f"₹{float(goal_plan.get('projected_future_value', 0.0)):,.0f}"
            feasibility_status_str = str(goal_plan.get("feasibility_status", "UNKNOWN"))
            shortfall_val = goal_plan.get("monthly_shortfall")
            shortfall_str = f"₹{float(shortfall_val):,.0f}/month" if shortfall_val and float(shortfall_val) > 0 else "None (Target achievable with proposed contribution)"
            rem_surplus_val = goal_plan.get("surplus_remaining")
            surplus_rem_str = f"₹{float(rem_surplus_val):,.0f}/month remaining" if rem_surplus_val is not None else "Unknown"
            goal_notes_str = "Target feasibility pre-computed by Sanchay engine"
        else:
            has_goal_plan = False
            goal_name = context.get("goal_name", context.get("goal")) or "Milestone Goal"
            target_amount_str = None
            horizon_years_str = None
            initial_amt_str = None
            proposed_contr_str = None
            required_contr_str = None
            future_val_str = None
            feasibility_status_str = None
            shortfall_str = None
            surplus_rem_str = None
            goal_notes_str = f"User selected goal category '{goal_name}', but has not simulated target corpus in Goal Simulator yet." if context.get("goal") else "No milestone goal selected or simulated yet."

        # -------------------------------------------------------------
        # 2. Topic Classification
        # -------------------------------------------------------------
        if re.search(r'50[\s\/\-_]*30[\s\/\-_]*20|budget|बजट|बजेट|surplus|सरप्लस|salary', msg_lower):
            topic = "BUDGET_50_30_20"
        elif re.search(r'emergency|runway|cushion|आपातकालीन|इमरजेंसी|आपत्कालीन', msg_lower):
            topic = "EMERGENCY_FUND"
        elif re.search(r'compounding|compound|chakravriddhi|चक्रवृद्धि|चक्रवाढ|inflation|महंगाई|महागाई', msg_lower):
            topic = "COMPOUNDING"
        elif re.search(r'laptop|bike|car|scooter|phone|milestone|target|feasibility|shortfall|लक्ष्य|लॅपटॉप|बाईक', msg_lower):
            topic = "GOAL_MILESTONE"
        else:
            topic = "SIP_AND_INVESTING"

        # Collect raw numeric facts so code-level numeric guardrails do not strip pre-computed numbers
        raw_numeric_facts = []
        if has_income_data:
            raw_numeric_facts.extend([inc, essential_val, lifestyle_val, emi_val, surplus_val])
            if liquid_val is not None:
                raw_numeric_facts.append(float(liquid_val))
                raw_numeric_facts.append(float(fin_health.get("emergency_runway_months", 0.0) or 0.0))
            if health_score_val:
                raw_numeric_facts.append(float(health_score_val))
        if has_goal_plan:
            raw_numeric_facts.extend([
                target_amt_val,
                float(goal_plan.get('horizon_years', 0)),
                float(goal_plan.get('initial_amount', 0.0)),
                float(goal_plan.get('proposed_monthly_contribution', 0.0)),
                required_contr_val,
                float(goal_plan.get('projected_future_value', 0.0))
            ])
            if shortfall_val:
                raw_numeric_facts.append(float(shortfall_val))
            if rem_surplus_val:
                raw_numeric_facts.append(float(rem_surplus_val))

        # -------------------------------------------------------------
        # 3. Assemble Grounded Evidence Block
        # -------------------------------------------------------------
        evidence_block = {
            "coach_mode": "EDUCATIONAL_FINANCIAL_COACH",
            "detected_topic": topic,
            "raw_user_numbers": [int(n) if n == int(n) else round(n, 2) for n in raw_numeric_facts],
            "user_budget_facts": {
                "has_budget_data": has_income_data,
                "monthly_income": monthly_income_str,
                "essential_expenses": essential_str,
                "lifestyle_expenses": lifestyle_str,
                "monthly_emi": emi_str,
                "monthly_surplus": surplus_str,
                "emergency_runway": runway_str,
                "health_score": health_score_str,
                "budget_breakdown_50_30_20": breakdown_str
            },
            "user_goal_facts": {
                "has_goal_simulation": has_goal_plan,
                "goal_name": goal_name,
                "target_amount": target_amount_str,
                "time_horizon": horizon_years_str,
                "initial_savings": initial_amt_str,
                "proposed_monthly_contribution": proposed_contr_str,
                "required_monthly_contribution": required_contr_str,
                "projected_future_value": future_val_str,
                "feasibility_status": feasibility_status_str,
                "monthly_shortfall": shortfall_str,
                "remaining_surplus": surplus_rem_str,
                "notes": goal_notes_str
            },
            "verified_educational_concepts": {
                "SIP_Systematic_Investment_Plan": "A disciplined method of investing a fixed sum periodically (monthly) to build wealth through compound growth and rupee-cost averaging without timing the market.",
                "SIP_vs_Lump_Sum": "Lump sum invests all funds on a single day with entry-point timing risk. SIP spreads investments over multiple months, averaging out market volatility.",
                "Power_of_Compounding": "Earning returns on both principal and past accumulated returns over time. Time horizon is the most powerful multiplier (Formula: FV = P(1+r)^n + M * (((1+r)^n - 1)/r)).",
                "Emergency_Fund_Rule": "A high-liquidity safety cushion of 3 to 6 months of essential living expenses that must be secured before committing surplus to long-term lock-ins.",
                "50_30_20_Rule": "A reference budgeting guideline: up to 50% of income for essential Needs, up to 30% for Lifestyle Wants, and at least 20% for Savings, debt repayment, and future goals.",
                "Market_Linked_vs_Sovereign": "Market-linked instruments fluctuate with market conditions and are never guaranteed. Government schemes (PPF, SSY, SCSS) offer statutory sovereign guarantees."
            }
        }

        # -------------------------------------------------------------
        # 4. Attempt Gemini Grounded Generation with Strict Rules
        # -------------------------------------------------------------
        generated_answer = None
        client = self.get_client()
        if client:
            try:
                evidence_json_str = json.dumps(evidence_block, ensure_ascii=False, indent=2)
                lang_map = {
                    "hi": "natural Hindi in Devanagari script (with common financial terms like SIP, Budget, EMI in brackets)",
                    "mr": "natural Marathi in Devanagari script",
                    "bn": "natural Bengali in Bengali script",
                    "te": "natural Telugu in Telugu script",
                    "en": "English"
                }
                user_name_instruction = f"Address the user warmly as '{user_name}'." if user_name else "Be warm and welcoming."

                coach_prompt = f"""You are SAKHI, Sanchay's AI Financial Coach and Verified Savings Guide for first-time Indian investors.
{user_name_instruction}
Your mission is to empower the user with financial clarity, teaching core concepts in warm, encouraging, plain language.

USER PRE-COMPUTED FACTS & VERIFIED EDUCATIONAL EVIDENCE:
{evidence_json_str}

USER QUESTION: "{message}"

HARD RULES (NON-NEGOTIABLE):
1. STRICT GROUNDING IN PRE-COMPUTED FACTS:
   - All financial math, surplus, emergency runway, and goal feasibility have ALREADY been deterministically calculated by Sanchay's financial engine.
   - NEVER calculate, recalculate, or invent mathematical figures. Quote the supplied numbers verbatim (e.g. income, surplus, required monthly contribution, projected corpus).
2. MISSING VALUES:
   - If user financial data (income, expenses, or goal simulation) is marked "Not yet entered" or null, state clearly that they haven't set up their budget or goal yet.
   - Do NOT invent numbers or assume default values. Direct them to the Budget Planner or Goal Simulator.
3. EDUCATIONAL BOUNDARIES & NO REGULATED ADVICE:
   - Teach financial concepts (SIP, 50/30/20, emergency fund, compounding) simply and neutrally.
   - Do NOT recommend specific stock tickers, equity shares, crypto, or specific mutual fund schemes.
   - Clarify that market-linked returns are illustrative and fluctuate with the market, whereas government schemes (PPF, SSY, etc.) offer statutory sovereign guarantees.
   - Sanchay provides transparent financial education, not regulated personal investment advice.
4. TONE & APPROACH:
   - Warm, supportive, jargon-free, encouraging financial discipline for students and first-job professionals.
5. LANGUAGE & FORMAT:
   - Respond in {lang_map.get(lang, 'English')}.
   - Use clean Markdown with clear section headings (###) and bullet points.
"""
                gen_res = client.generate_content(
                    coach_prompt,
                    generation_config={"temperature": 0.2, "max_output_tokens": 800},
                    request_options={"timeout": 6.0}
                )
                if gen_res and gen_res.text:
                    generated_answer = gen_res.text.strip()
            except Exception as e:
                print(f"Notice: Gemini financial coach generation notice: {e}")
                generated_answer = None

        # -------------------------------------------------------------
        # 5. Deterministic Fallback if Gemini Unavailable or Offline
        # -------------------------------------------------------------
        if not generated_answer:
            if topic == "BUDGET_50_30_20":
                if has_income_data:
                    generated_answer = {
                        "hi": f"""### 📊 आपका 50/30/20 बजट विश्लेषण

**संचय स्मार्ट बजट रिपोर्ट:**
• **मासिक आय:** {monthly_income_str}
• **अनिवार्य ज़रूरतें (Needs):** {essential_str}
• **जीवनशैली व शौक (Wants):** {lifestyle_str}
• **मासिक ऋण / EMI:** {emi_str}
• **उपलब्ध मासिक बचत सरप्लस:** {surplus_str}

**50/30/20 संदर्भ नियम:**
• **50% ज़रूरतें:** रोटी, कपड़ा, मकान, उपयोगिताएं और ऋण
• **30% शौक:** मनोरंजन, बाहर खाना, व्यक्तिगत जीवनशैली
• **20% बचत व लक्ष्य:** आपातकालीन निधि और भविष्य के निवेश

👉 अपने मासिक सरप्लस को बढ़ाने के लिए जीवनशैली खर्चों पर नज़र रखें!""",
                        "en": f"""### 📊 Your 50/30/20 Budget Breakdown

**Sanchay Verified Budget Summary:**
• **Monthly Income:** {monthly_income_str}
• **Essential Needs:** {essential_str}
• **Lifestyle Spending:** {lifestyle_str}
• **Monthly Debt / EMI:** {emi_str}
• **Available Monthly Surplus:** {surplus_str}

**The 50/30/20 Reference Rule:**
• **50% Needs:** Rent, groceries, bills, essential utilities, and EMIs.
• **30% Wants:** Dining out, entertainment, shopping, and hobbies.
• **20% Savings & Goals:** Emergency fund, retirement, and milestone investments.

👉 Use the Budget Planner tab to adjust and optimize your monthly allocation!"""
                    }.get(lang, None)
                if not generated_answer:
                    generated_answer = {
                        "hi": """### 📊 50/30/20 बजट नियम क्या है?

50/30/20 नियम वित्तीय अनुशासन की एक सरल और प्रभावी विधि है:

• **50% अनिवार्य ज़रूरतें (Needs):** किराया, राशन, बिजली-पानी बिल और आवश्यक EMI।
• **30% जीवनशैली व शौक (Wants):** बाहर खाना, फिल्में, शॉपिंग और व्यक्तिगत मनोरंजन।
• **20% बचत व लक्ष्य (Savings & Goals):** आपातकालीन निधि (Emergency Fund), भविष्य के लक्ष्य और सुरक्षित योजनाएं।

⚠️ *आपने अभी बजट प्लानर में अपनी आय दर्ज नहीं की है। सटीक विश्लेषण के लिए नीचे 'Budget Planner' खोलें।*""",
                        "mr": """### 📊 ५०/३०/२० बजेट नियम काय आहे?

हा आर्थिक नियोजनाचा एक सोपा आणि प्रभावी नियम आहे:

• **५०% गरजा (Needs):** घरभाडे, किराणा, वीज बिल आणि आवश्यक कर्जाचे हप्ते (EMI).
• **३०% इच्छा (Wants):** फिरणे, बाहेर जेवणे, मनोरंजन आणि वैयक्तिक छंद.
• **२०% बचत (Savings):** आपत्कालीन निधी आणि सुरक्षित सरकारी योजनांमधील गुंतवणूक.

👉 बजेट प्लॅनरमध्ये आपली मासिक आवक नोंदवून स्वतःचे बजेट तपासा!""",
                        "bn": """### 📊 ৫০/৩০/২০ বাজেট নিয়ম কী?

এটি মাসিক আর্থিক শৃঙ্খলার জন্য একটি প্রমাণিত পদ্ধতি:

• **৫০% মৌলিক চাহিদা (Needs):** বাসস্থান, খাদ্য, বিল এবং ঋণের কিস্তি (EMI)।
• **৩০% ব্যক্তিগত পছন্দ (Wants):** বিনোদন, খাওয়া-দাওয়া ও কেনাকাটা।
• **২০% সঞ্চয় ও লক্ষ্য (Savings):** জরুরি তহবিল এবং দীর্ঘমেয়াদী বিনিয়োগ।

👉 আপনার সঠিক বরাদ্দ দেখতে বাজেট প্ল্যানার ব্যবহার করুন!""",
                        "te": """### 📊 50/30/20 బడ్జెట్ నియమం ఏమిటి?

ఇది నెలవారీ ఆదాయాన్ని సరైన రీతిలో పంపిణీ చేసే సులభమైన పద్ధతి:

• **50% అవసరాలు (Needs):** ఆహారం, అద్దె, బిల్లులు మరియు EMIలు.
• **30% కోరికలు (Wants):** వినోదం, షాపింగ్ మరియు వ్యక్తిగత ఖర్చులు.
• **20% పొదుపు (Savings):** అత్యవసర నిధి మరియు దీర్ఘకాలిక పెట్టుబడులు.

👉 ఖచ్చితమైన విశ్లేషణ కోసం బడ్జెట్ ప్లానర్‌ను ఉపయోగించండి!""",
                        "en": """### 📊 What is the 50/30/20 Budgeting Rule?

The 50/30/20 rule is an intuitive benchmark to allocate your take-home pay:

• **50% for Needs:** Essential expenses you cannot live without—housing/rent, groceries, utilities, and EMIs.
• **30% for Wants:** Discretionary lifestyle spending—dining out, entertainment, shopping, and hobbies.
• **20% for Savings & Goals:** Emergency cushion, retirement schemes, and goal milestone funds.

⚠️ *You have not entered your monthly budget in Sanchay yet. Click 'Budget Planner' below to see your customized breakdown!*"""
                    }.get(lang, "The 50/30/20 rule allocates 50% to Needs, 30% to Wants, and 20% to Savings.")

            elif topic == "EMERGENCY_FUND":
                emergency_health_suffix = f"\n\n• **आपकी आपातकालीन स्थिति:** {runway_str}" if has_income_data else "\n\n👉 अपनी आपातकालीन क्षमता जानने के लिए बजट प्लानर में बचत राशि दर्ज करें।"
                emergency_en_suffix = f"\n\n• **Your Current Runway:** {runway_str}" if has_income_data else "\n\n👉 Enter your liquid savings in Budget Planner to check your exact cushion."
                generated_answer = {
                    "hi": f"""### 🛡️ आपातकालीन निधि (Emergency Fund) क्यों ज़रूरी है?

आपातकालीन निधि आपके वित्तीय जीवन का सुरक्षा कवच है:

• **नियम:** कम से कम **3 से 6 महीने के अनिवार्य खर्चों** के बराबर राशि अलग रखनी चाहिए।
• **उद्देश्य:** अचानक नौकरी छूटने, चिकित्सा आपातकाल या अप्रत्याशित संकट के समय कर्ज से बचाना।
• **कहाँ रखें:** इसे 15 साल की लॉक-इन योजनाओं में नहीं, बल्कि बचत खाते या स्वीप-इन फिक्स्ड डिपॉजिट में रखें ताकि आवश्यकता पड़ने पर तुरंत निकाला जा सके।{emergency_health_suffix}""",
                    "mr": """### 🛡️ आपत्कालीन निधी (Emergency Fund) का आवश्यक आहे?

• **नियम:** कमीत कमी ३ ते ६ महिन्यांच्या अनिवार्य खर्चांइतकी रक्कम सुरक्षित ठेवावी.
• **उद्देश:** अचानक उद्भवणारे संकट किंवा नोकरीतील बदलाच्या वेळी कर्जापासून स्वतःचे रक्षण करणे.
• **कुठे ठेवावा:** बचत खाते किंवा लिक्विड पर्यायांमध्ये ठेवावा, जेणेकरून संकटसमयी लगेच वापरता येईल.""",
                    "bn": """### 🛡️ জরুরি তহবিল (Emergency Fund) কেন জরুরি?

• **নিয়ম:** কমপক্ষে ৩ থেকে ৬ মাসের মৌলিক জীবনযাত্রার খরচের সমান অর্থ আলাদা রাখুন।
• **উদ্দেশ্য:** অপ্রত্যাশিত জরুরি পরিস্থিতিতে ঋণগ্রস্ত হওয়া এড়ানো।
• **কোথায় রাখবেন:** সহজেই তোলা যায় এমন সঞ্চয়ী ব্যাংক অ্যাকাউন্টে রাখুন।""",
                    "te": """### 🛡️ అత్యవసర నిధి (Emergency Fund) ఎందుకు అవసరం?

• **సూత్రం:** కనీసం 3 నుండి 6 నెలల అత్యవసర ఖర్చులకు సమానమైన మొత్తాన్ని భద్రపరచండి.
• **లక్ష్యం:** ఊహించని ఖర్చులు లేదా ఉద్యోగ మార్పుల సమయంలో అప్పుల పాలు కాకుండా రక్షించడం.
• **ఎక్కడ ఉంచాలి:** వెంటనే విత్‌డ్రా చేసుకోగలిగే సేవింగ్స్ ఖాతాలో ఉంచండి.""",
                    "en": f"""### 🛡️ Why You Need an Emergency Fund First

An emergency cushion is the bedrock of all sound financial plans:

• **The Benchmark:** Maintain at least **3 to 6 months of essential living expenses** in an easily accessible form.
• **The Purpose:** Shields you against sudden job interruptions, medical crises, or unplanned repairs without taking high-interest loans.
• **Where to Park It:** Keep it in liquid instruments (savings account or sweep-in FD), never in long-term locked instruments.{emergency_en_suffix}"""
                }.get(lang, "An emergency fund protects you with 3 to 6 months of essential expenses in liquid savings.")

            elif topic == "COMPOUNDING":
                generated_answer = {
                    "hi": """### 📈 चक्रवृद्धि ब्याज (Power of Compounding)

अल्बर्ट आइंस्टीन ने चक्रवृद्धि ब्याज को 'विश्व का आठवां अजूबा' कहा था:

• **सरल ब्याज vs चक्रवृद्धि ब्याज:** साधारण ब्याज में केवल मूलधन पर ब्याज मिलता है। चक्रवृद्धि ब्याज में ब्याज पर भी ब्याज मिलता है!
• **समय सबसे बड़ी शक्ति है:** 20 की उम्र में ₹2,000 प्रति माह शुरू करना 30 की उम्र में ₹5,000 शुरू करने से कहीं अधिक संपदा बना सकता है।
• **मुद्रास्फीति (Inflation) से सुरक्षा:** लंबी अवधि में केवल चक्रवृद्धि विकास ही महंगाई की मार से आपके पैसे की क्रय शक्ति को सुरक्षित रख सकता है।

👉 अपने लक्ष्यों के लिए सही समय क्षितिज (Horizon) चुनने के लिए Goal Simulator का उपयोग करें!""",
                    "mr": """### 📈 चक्रवाढ व्याजाची ताकद (Power of Compounding)

• **नियम:** व्याजावर व्याज मिळणे म्हणजे चक्रवाढ व्याज.
• **वेळ हाच खरा मित्र:** जितक्या लवकर तुम्ही बचत सुरू कराल, तितका अधिक परतावा दीर्घकाळात मिळतो.
• **महागाईपासून संरक्षण:** महागाईचा मुकाबला करण्यासाठी चक्रवाढ परतावा देणाऱ्या योजना अत्यंत उपयुक्त ठरतात.""",
                    "bn": """### 📈 চক্রবৃদ্ধির শক্তি (Power of Compounding)

• **নিয়ম:** মূলধনের সাথে অর্জিত সুদের ওপরও সুদ পাওয়াকে চক্রবৃদ্ধি বলে।
• **সময় সবচেয়ে গুরুত্বপূর্ণ:** যত কম বয়সে বিনিয়োগ শুরু করবেন, দীর্ঘমেয়াদে তত বেশি সম্পদ তৈরি হবে।
• **মুদ্রাস্ফীতি প্রতিরোধ:** সময়ের সাথে সাথে টাকার মান ধরে রাখতে চক্রবৃদ্ধি অত্যন্ত কার্যকরী।""",
                    "te": """### 📈 చక్రవడ్డీ శక్తి (Power of Compounding)

• **సూత్రం:** అసలుతో పాటు వచ్చిన వడ్డీపై కూడా వడ్డీ సంపాదించడమే చక్రవడ్డీ.
• **సమయం ముఖ్యం:** మీరు ఎంత త్వరగా ప్రారంభించి ఎక్కువ కాలం కొనసాగిస్తే, సంపద అంత వేగంగా పెరుగుతుంది.
• **ద్రవ్యోల్బణం నుండి రక్షణ:** భవిష్యత్ ఖర్చుల నుండి డబ్బు విలువ తగ్గకుండా చక్రవడ్డీ కాపాడుతుంది.""",
                    "en": """### 📈 The Power of Compounding & Time

Compounding is the mathematical engine of long-term wealth creation:

• **Interest on Interest:** Unlike simple interest where you only earn on principal, compounding pays returns on your accumulated returns.
• **Time Horizon is King:** Starting a ₹2,000 monthly contribution at age 22 often yields more wealth than starting ₹5,000 at age 32, due to the exponential growth curve.
• **Beating Inflation:** Over 5 to 15 years, compounding protects your hard-earned savings from losing purchasing power to inflation.

👉 See compounding at work in the Goal Feasibility Simulator!"""
                }.get(lang, "Compounding earns returns on past returns over time, multiplying your savings exponentially.")

            elif topic == "GOAL_MILESTONE":
                if has_goal_plan:
                    status_badge = "✅ लक्ष्य साध्य है (Achievable)" if "ACHIEVABLE" in feasibility_status_str else "⚠️ अतिरिक्त बचत आवश्यक (Shortfall)"
                    generated_answer = {
                        "hi": f"""### 🎯 आपके लक्ष्य की व्यवहार्यता विश्लेषण: {goal_name}

**संचय लक्ष्य विश्लेषण रिपोर्ट:**
• **लक्ष्य राशि:** {target_amount_str}
• **समय सीमा:** {horizon_years_str}
• **आरंभिक बचत:** {initial_amt_str}
• **प्रस्तावित मासिक योगदान:** {proposed_contr_str}
• **गणितीय आवश्यक मासिक योगदान:** {required_contr_str}
• **अनुमानित भविष्य मूल्य (Corpus):** {future_val_str}
• **स्थिति:** {status_badge}
• **मासिक अंतर (Shortfall):** {shortfall_str}
• **शेष मासिक सरप्लस:** {surplus_rem_str}

👉 यदि मासिक अंतर है, तो समय सीमा बढ़ाएं या जीवनशैली खर्चों को घटाकर मासिक योगदान में वृद्धि करें!""",
                        "en": f"""### 🎯 Goal Feasibility Analysis: {goal_name}

**Sanchay Pre-Computed Simulation:**
• **Target Corpus:** {target_amount_str}
• **Time Horizon:** {horizon_years_str}
• **Initial Savings:** {initial_amt_str}
• **Proposed Monthly Contribution:** {proposed_contr_str}
• **Mathematically Required Contribution:** {required_contr_str}
• **Projected Future Value:** {future_val_str}
• **Feasibility Status:** {feasibility_status_str}
• **Monthly Shortfall:** {shortfall_str}
• **Remaining Monthly Surplus:** {surplus_rem_str}

👉 Adjust your horizon or contribution in the Goal Simulator to optimize your plan!"""
                    }.get(lang, None)
                if not generated_answer:
                    generated_answer = {
                        "hi": f"""### 🎯 {goal_name} के लिए बचत कैसे करें?

किसी भी बड़े वित्तीय लक्ष्य (लैपटॉप, बाइक, वाहन) को हासिल करने का 4-चरणीय वैज्ञानिक तरीका:

1. **स्पष्ट लक्ष्य और समय सीमा तय करें:** आपको कितने रुपये चाहिए और कितने समय (महीने/साल) में?
2. **मासिक बचत राशि निकालें:** लक्ष्य राशि को महीनों में विभाजित करें।
3. **बजट में सरप्लस जांचें:** क्या आपके बजट में यह मासिक बचत संभव है?
4. **अनुशासित बचत:** अपने मासिक सरप्लस से हर महीने एक निश्चित राशि अलग रखें।

👉 सटीक गणित और आवश्यक मासिक योगदान देखने के लिए नीचे **Goal Feasibility** खोलें!""",
                        "mr": f"""### 🎯 {goal_name} चे नियोजन कसे करावे?

१. निश्चित उद्दिष्ट आणि कालावधी ठरवा.
२. दरमहा किती रक्कम बाजूला काढणे आवश्यक आहे ते तपासा.
३. आपल्या मासिक सरप्लसशी ताळमेळ घाला.

👉 अचूक आकडेवारीसाठी खालील **Goal Feasibility** बटणावर क्लिक करा!""",
                        "bn": f"""### 🎯 {goal_name} এর জন্য কীভাবে সঞ্চয় করবেন?

১. নির্দিষ্ট লক্ষ্য ও সময়সীমা নির্ধারণ করুন।
২. প্রতি মাসে প্রয়োজনীয় সঞ্চয় হিসাব করুন।
৩. আপনার বাজেটের মাসিক উদ্বৃত্ত যাচাই করুন।

👉 বিস্তারিত সিমুলেশন দেখতে নিচে **Goal Feasibility** বাটনে ক্লিক করুন!""",
                        "te": f"""### 🎯 {goal_name} కోసం ఎలా పొదుపు చేయాలి?

1. ఖచ్చితమైన లక్ష్య మొత్తం మరియు సమయాన్ని నిర్ణయించండి.
2. ప్రతి నెలా అవసరమైన పొదుపు మొత్తాన్ని గుర్తించండి.
3. మీ నెలవారీ బడ్జెట్ మిగులుతో సరిచూసుకోండి.

👉 ఖచ్చితమైన విశ్లేషణ కోసం క్రింద ఉన్న **Goal Feasibility** పై క్లిక్ చేయండి!""",
                        "en": f"""### 🎯 How to Plan & Save for a {goal_name}

A structured 4-step framework for milestone goals like gadgets or vehicles:

1. **Define Target & Horizon:** Know exactly how much you need and in how many months or years.
2. **Calculate Required Monthly Contribution:** Sanchay's engine accounts for illustrative compound growth to tell you the exact monthly figure.
3. **Verify Budget Affordability:** Compare required contribution against your verified monthly surplus.
4. **Automate Savings:** Dedicate surplus before discretionary lifestyle spending.

👉 Open **Goal Feasibility** below to simulate your personalized timeline!"""
                    }.get(lang, f"Set a target amount and timeframe to simulate saving for your {goal_name}.")

            else:  # SIP_AND_INVESTING
                generated_answer = {
                    "hi": """### 💡 एसआईपी (SIP - Systematic Investment Plan) क्या है?

एसआईपी बाज़ार के उतार-चढ़ाव की चिंता किए बिना अनुशासित तरीके से संपत्ति बनाने की एक लोकप्रिय विधि है:

• **यह कैसे काम करता है:** आप हर महीने एक निश्चित तिथि पर एक निश्चित राशि (उदा. ₹1,000 या ₹3,000) निवेश करते हैं।
• **रुपया-लागत औसत (Rupee-Cost Averaging):** जब बाज़ार गिरता है, तो आपकी निर्धारित राशि में अधिक यूनिट्स मिलती हैं; जब बाज़ार चढ़ता है, तो कम यूनिट्स मिलती हैं। इससे समय के साथ खरीद लागत का औसत अनुकूल हो जाता है।
• **SIP बनाम एकमुश्त (Lump-Sum):** एकमुश्त में पूरा पैसा एक ही दिन लगाना पड़ता है, जिससे गलत समय पर प्रवेश का जोखिम होता है। एसआईपी हर महीने निवेश कर इस जोखिम को घटाता है।
• **सुरक्षित सरकारी विकल्प:** यदि आप बाज़ार जोखिम नहीं लेना चाहते, तो पीपीएफ (PPF) और सुकन्या समृद्धि (SSY) में भी मासिक जमा की सुविधा मिलती है जहाँ संप्रभु गारंटीकृत चक्रवृद्धि ब्याज मिलता है।

👉 किसी भी निवेश से पहले अपने 3 से 6 महीने के आपातकालीन फंड को हमेशा सुरक्षित रखें!""",
                    "mr": """### 💡 एसआयपी (SIP) म्हणजे काय?

• **पद्धत:** दरमहा एका ठराविक तारखेला ठराविक रक्कम (उदा. ₹५०० किंवा ₹२,०००) शिस्तबद्धपणे गुंतवणे.
• **रुपया-किंमत सरासरी (Rupee-Cost Averaging):** बाजारातील चढ-उतारांचा फायदा मिळतो.
• **सरकारी पर्याय:** बाजार जोखीम नको असल्यास पीपीएफ (PPF) सारख्या सरकारी योजनांमध्ये मासिक बचत करता येते.""",
                    "bn": """### 💡 এসআইপি (SIP) কী?

• **পদ্ধতি:** প্রতি মাসে একটি নির্দিষ্ট তারিখে নির্দিষ্ট পরিমাণ অর্থ নিয়মতান্ত্রিকভাবে বিনিয়োগ করা।
• **সুবিধা:** বাজার ওঠানামার ঝুঁকি কমায় এবং দীর্ঘমেয়াদে চক্রবৃদ্ধি বৃদ্ধির সুবিধা দেয়।
• **সরকারি বিকল্প:** ঝুঁকিহীন সঞ্চয়ের জন্য পিপিএফ (PPF) এর মতো সরকারি স্কিমেও মাসিক জমা করা যায়।""",
                    "te": """### 💡 SIP (సిస్టమాటిక్ ఇన్వెస్ట్‌మెంట్ ప్లాన్) అంటే ఏమిటి?

• **విధానం:** ప్రతి నెలా ఒక నిర్దిష్ట తేదీన స్థిరమైన మొత్తాన్ని క్రమం తప్పకుండా పెట్టుబడి పెట్టడం.
• **లాభం:** రూపాయి-ధర సగటు (Rupee-Cost Averaging) ద్వారా మార్కెట్ హెచ్చుతగ్గుల ప్రమాదాన్ని తగ్గిస్తుంది.
• **ప్రభుత్వ పథకాలు:** మార్కెట్ రిస్క్ లేని సురక్షిత పొదుపు కోసం PPF వంటి పథకాలను కూడా ఎంచుకోవచ్చు.""",
                    "en": """### 💡 What is an SIP (Systematic Investment Plan)?

An SIP is a disciplined approach to building long-term wealth without stressing over market timing:

• **How It Works:** You invest a fixed sum on a set date each month (e.g. ₹1,000 or ₹5,000 on the 5th of every month).
• **Rupee-Cost Averaging:** When markets dip, your fixed contribution buys more units; when markets rise, it buys fewer. This naturally averages out your acquisition cost over time.
• **SIP vs Lump-Sum:** A lump-sum commits all capital on a single day (carrying the risk of entering at a market peak). An SIP spreads investments across economic cycles, making it ideal for first-time investors with monthly salaries.
• **Sovereign Alternatives:** Government small savings schemes like PPF and SSY also accept monthly contributions, offering sovereign guaranteed compound interest without market volatility.

👉 Always secure your 3 to 6-month Emergency Fund before committing surplus to investments!"""
                }.get(lang, "An SIP is a disciplined method to invest a fixed amount monthly, benefiting from rupee-cost averaging and compounding.")

        # -------------------------------------------------------------
        # 6. Apply Code-Level Numeric Guardrail
        # -------------------------------------------------------------
        sanitized_answer, guardrail_applied = self.sanitize_numerical_guardrails(generated_answer, [evidence_block])

        # -------------------------------------------------------------
        # 7. Action Buttons & Prompts
        # -------------------------------------------------------------
        action_buttons = [
            SakhiActionButton(label="📊 Budget Planner", action="navigate", payload={"path": "/financial-health"}),
            SakhiActionButton(label="🎯 Goal Feasibility", action="navigate", payload={"path": "/goals"}),
            SakhiActionButton(label="🏛️ Find My Schemes", action="navigate", payload={"path": "/profile"})
        ]

        if topic == "BUDGET_50_30_20":
            suggested_prompts = [
                "What is an emergency fund?",
                "What schemes fit my budget?",
                "How does compounding work?",
                "Simulate Goal Feasibility"
            ]
        elif topic == "GOAL_MILESTONE":
            suggested_prompts = [
                "Can I achieve this with my surplus?",
                "How does compounding help my goal?",
                "What schemes fit my goal?",
                "Back to Budget Planner"
            ]
        elif topic == "EMERGENCY_FUND":
            suggested_prompts = [
                "Explain the 50/30/20 budget rule",
                "What is an SIP?",
                "Safe government savings schemes",
                "Find My Schemes"
            ]
        else:
            suggested_prompts = [
                "Explain SIP vs Lump-sum",
                "How does compounding work?",
                "What is an emergency fund?",
                "Simulate Goal Feasibility"
            ]

        sources = [
            SourceCitation(
                scheme_id="rbi_financial_literacy",
                scheme_name="Reserve Bank of India — Financial Education & Budgeting Guidelines",
                authority="Reserve Bank of India (RBI)",
                source_authority="Reserve Bank of India (RBI)",
                official_url="https://www.rbi.org.in",
                last_verified="2026-08-30"
            ),
            SourceCitation(
                scheme_id="dea_small_savings",
                scheme_name="Department of Economic Affairs — Sovereign Small Savings Guidelines",
                authority="Ministry of Finance",
                source_authority="Ministry of Finance",
                official_url="https://financialservices.gov.in",
                last_verified="2026-08-30"
            )
        ]

        return SakhiChatResponse(
            answer=sanitized_answer,
            intent="FINANCIAL_COACH",
            sources=sources,
            eligibility_result=None,
            guardrail_applied=guardrail_applied,
            language=lang,
            suggested_prompts=suggested_prompts,
            action_buttons=action_buttons,
            disclaimer="All budgeting frameworks and illustrative return simulations are transparent educational indicators designed to guide financial discipline; they do not constitute regulated investment advice or guarantee market returns."
        )
