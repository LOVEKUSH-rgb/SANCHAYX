import os

ADAPTER_PATH = os.path.join(os.path.dirname(__file__), "..", "backend", "app", "services", "gemini_adapter.py")
ADAPTER_PATH = os.path.abspath(ADAPTER_PATH)

with open(ADAPTER_PATH, "r", encoding="utf-8") as f:
    code = f.read()

handler_code = '''    def _handle_financial_coach(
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

        # -------------------------------------------------------------
        # 3. Assemble Grounded Evidence Block
        # -------------------------------------------------------------
        evidence_block = {
            "coach_mode": "EDUCATIONAL_FINANCIAL_COACH",
            "detected_topic": topic,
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
                        "hi": (
                            f"### 📊 आपका 50/30/20 बजट विश्लेषण\n\n"
                            f"**संचय स्मार्ट बजट रिपोर्ट:**\n"
                            f"• **मासिक आय:** {monthly_income_str}\n"
                            f"• **अनिवार्य ज़रूरतें (Needs):** {essential_str}\n"
                            f"• **जीवनशैली व शौक (Wants):** {lifestyle_str}\n"
                            f"• **मासिक ऋण / EMI:** {emi_str}\n"
                            f"• **उपलब्ध मासिक बचत सरप्लस:** {surplus_str}\n\n"
                            f"**50/30/20 संदर्भ नियम:**\n"
                            f"• **50% ज़रूरतें:** रोटी, कपड़ा, मकान, उपयोगिताएं और ऋण\n"
                            f"• **30% शौक:** मनोरंजन, बाहर खाना, व्यक्तिगत जीवनशैली\n"
                            f"• **20% बचत व लक्ष्य:** आपातकालीन निधि और भविष्य के निवेश\n\n"
                            f"👉 अपने मासिक सरप्लस को बढ़ाने के लिए जीवनशैली खर्चों पर नज़र रखें!"
                        ),
                        "en": (
                            f"### 📊 Your 50/30/20 Budget Breakdown\n\n"
                            f"**Sanchay Verified Budget Summary:**\n"
                            f"• **Monthly Income:** {monthly_income_str}\n"
                            f"• **Essential Needs:** {essential_str}\n"
                            f"• **Lifestyle Spending:** {lifestyle_str}\n"
                            f"• **Monthly Debt / EMI:** {emi_str}\n"
                            f"• **Available Monthly Surplus:** {surplus_str}\n\n"
                            f"**The 50/30/20 Reference Rule:**\n"
                            f"• **50% Needs:** Rent, groceries, bills, essential utilities, and EMIs.\n"
                            f"• **30% Wants:** Dining out, entertainment, shopping, and hobbies.\n"
                            f"• **20% Savings & Goals:** Emergency fund, retirement, and milestone investments.\n\n"
                            f"👉 Use the Budget Planner tab to adjust and optimize your monthly allocation!"
                        )
                    }.get(lang, None)
                if not generated_answer:
                    generated_answer = {
                        "hi": (
                            "### 📊 50/30/20 बजट नियम क्या है?\n\n"
                            "50/30/20 नियम वित्तीय अनुशासन की एक सरल और प्रभावी विधि है:\n\n"
                            "• **50% अनिवार्य ज़रूरतें (Needs):** किराया, राशन, बिजली-पानी बिल और आवश्यक EMI।\n"
                            "• **30% जीवनशैली व शौक (Wants):** बाहर खाना, फिल्में, शॉपिंग और व्यक्तिगत मनोरंजन।\n"
                            "• **20% बचत व लक्ष्य (Savings & Goals):** आपातकालीन निधि (Emergency Fund), भविष्य के लक्ष्य और सुरक्षित योजनाएं।\n\n"
                            "⚠️ *आपने अभी बजट प्लानर में अपनी आय दर्ज नहीं की है। सटीक विश्लेषण के लिए नीचे 'Budget Planner' खोलें।* "
                        ),
                        "mr": (
                            "### 📊 ५०/३०/२० बजेट नियम काय आहे?\n\n"
                            "हा आर्थिक नियोजनाचा एक सोपा आणि प्रभावी नियम आहे:\n\n"
                            "• **५०% गरजा (Needs):** घरभाडे, किराणा, वीज बिल आणि आवश्यक कर्जाचे हप्ते (EMI).\n"
                            "• **३०% इच्छा (Wants):** फिरणे, बाहेर जेवणे, मनोरंजन आणि वैयक्तिक छंद.\n"
                            "• **२०% बचत (Savings):** आपत्कालीन निधी आणि सुरक्षित सरकारी योजनांमधील गुंतवणूक.\n\n"
                            "👉 बजेट प्लॅनरमध्ये आपली मासिक आवक नोंदवून स्वतःचे बजेट तपासा!"
                        ),
                        "bn": (
                            "### 📊 ৫০/৩০/২০ বাজেট নিয়ম কী?\n\n"
                            "এটি মাসিক আর্থিক শৃঙ্খলার জন্য একটি প্রমাণিত পদ্ধতি:\n\n"
                            "• **৫০% মৌলিক চাহিদা (Needs):** বাসস্থান, খাদ্য, বিল এবং ঋণের কিস্তি (EMI)।\n"
                            "• **৩০% ব্যক্তিগত পছন্দ (Wants):** বিনোদন, খাওয়া-দাওয়া ও কেনাকাটা।\n"
                            "• **২০% সঞ্চয় ও লক্ষ্য (Savings):** জরুরি তহবিল এবং দীর্ঘমেয়াদী বিনিয়োগ।\n\n"
                            "👉 আপনার সঠিক বরাদ্দ দেখতে বাজেট প্ল্যানার ব্যবহার করুন!"
                        ),
                        "te": (
                            "### 📊 50/30/20 బడ్జెట్ నియమం ఏమిటి?\n\n"
                            "ఇది నెలవారీ ఆదాయాన్ని సరైన రీతిలో పంపిణీ చేసే సులభమైన పద్ధతి:\n\n"
                            "• **50% అవసరాలు (Needs):** ఆహారం, అద్దె, బిల్లులు మరియు EMIలు.\n"
                            "• **30% కోరికలు (Wants):** వినోదం, షాపింగ్ మరియు వ్యక్తిగత ఖర్చులు.\n"
                            "• **20% పొదుపు (Savings):** అత్యవసర నిధి మరియు దీర్ఘకాలిక పెట్టుబడులు.\n\n"
                            "👉 ఖచ్చితమైన విశ్లేషణ కోసం బడ్జెట్ ప్లానర్‌ను ఉపయోగించండి!"
                        ),
                        "en": (
                            "### 📊 What is the 50/30/20 Budgeting Rule?\n\n"
                            "The 50/30/20 rule is an intuitive benchmark to allocate your take-home pay:\n\n"
                            "• **50% for Needs:** Essential expenses you cannot live without—housing/rent, groceries, utilities, and EMIs.\n"
                            "• **30% for Wants:** Discretionary lifestyle spending—dining out, entertainment, shopping, and hobbies.\n"
                            "• **20% for Savings & Goals:** Emergency cushion, retirement schemes, and goal milestone funds.\n\n"
                            "⚠️ *You have not entered your monthly budget in Sanchay yet. Click 'Budget Planner' below to see your customized breakdown!*"
                        )
                    }.get(lang, "The 50/30/20 rule allocates 50% to Needs, 30% to Wants, and 20% to Savings.")

            elif topic == "EMERGENCY_FUND":
                generated_answer = {
                    "hi": (
                        "### 🛡️ आपातकालीन निधि (Emergency Fund) क्यों ज़रूरी है?\n\n"
                        "आपातकालीन निधि आपके वित्तीय जीवन का सुरक्षा कवच है:\n\n"
                        "• **नियम:** कम से कम **3 से 6 महीने के अनिवार्य खर्चों** के बराबर राशि अलग रखनी चाहिए।\n"
                        "• **उद्देश्य:** अचानक नौकरी छूटने, चिकित्सा आपातकाल या अप्रत्याशित संकट के समय कर्ज से बचाना।\n"
                        "• **कहाँ रखें:** इसे 15 साल की लॉक-इन योजनाओं में नहीं, बल्कि बचत खाते या स्वीप-इन फिक्स्ड डिपॉजिट में रखें ताकि आवश्यकता पड़ने पर तुरंत निकाला जा सके।\n\n"
                        f"{'• **आपकी आपातकालीन स्थिति:** ' + runway_str if has_income_data else '👉 अपनी आपातकालीन क्षमता जानने के लिए बजट प्लानर में बचत राशि दर्ज करें।'}"
                    ),
                    "en": (
                        "### 🛡️ Why You Need an Emergency Fund First\n\n"
                        "An emergency cushion is the bedrock of all personal finance before you start investing:\n\n"
                        "• **The Golden Benchmark:** Keep **3 to 6 months of essential living expenses** safely parked.\n"
                        "• **Where to Park It:** Keep it in high-liquidity instruments (savings account or sweep-in fixed deposits)—never lock it in long-term 15-year schemes or volatile stocks.\n"
                        "• **Why It Matters:** It ensures an unexpected medical bill or temporary income disruption doesn't force you into high-interest debt or distress withdrawals.\n\n"
                        f"{'• **Your Current Cushion:** ' + runway_str if has_income_data else '👉 Check the Budget Planner to calculate your exact essential expense runway!'}"
                    )
                }.get(lang, "An emergency fund should cover 3 to 6 months of essential living expenses in high-liquidity instruments.")

            elif topic == "COMPOUNDING":
                generated_answer = {
                    "hi": (
                        "### 📈 चक्रवृद्धि ब्याज (Compounding) की ताकत\n\n"
                        "अल्बर्ट आइंस्टीन ने चक्रवृद्धि ब्याज को 'विश्व का आठवां अजूबा' कहा था:\n\n"
                        "• **साधारण बनाम चक्रवृद्धि:** साधारण ब्याज केवल मूलधन पर मिलता है, जबकि चक्रवृद्धि में आपको 'ब्याज पर भी ब्याज' मिलता है।\n"
                        "• **समय सबसे बड़ा गुणक:** 20 की उम्र में हर महीने ₹2,000 बचाना 35 की उम्र में ₹5,000 बचाने से कहीं अधिक संपत्ति बनाता है।\n"
                        "• **महंगाई से सुरक्षा:** चक्रवृद्धि रिटर्न आपके पैसे की क्रय शक्ति को महंगाई (Inflation) से सुरक्षित रखता है।\n\n"
                        "👉 PPF (7.1%) और सुकन्या समृद्धि (8.2%) जैसी सरकारी योजनाएं वार्षिक चक्रवृद्धि लाभ देती हैं!"
                    ),
                    "en": (
                        "### 📈 The Power of Compound Interest & Time\n\n"
                        "Compounding is the process where returns earn their own returns over time:\n\n"
                        "• **Interest on Interest:** Unlike simple interest which only earns on your initial deposit, compounding reinvests your gains so your money snowballs.\n"
                        "• **Time is the Multiplier:** The formula `FV = P(1+r)^n + M * (((1+r)^n - 1)/r)` proves that starting 5 years earlier has a larger impact than doubling your contribution later.\n"
                        "• **Beating Inflation:** Without compounding, cash parked under a mattress loses purchasing power every year due to inflation.\n\n"
                        "👉 Sovereign schemes like PPF (7.1% p.a.) and SSY (8.2% p.a.) offer sovereign guaranteed compounding!"
                    )
                }.get(lang, "Compounding earns returns on both principal and accumulated gains. Starting early maximizes exponential wealth creation.")

            elif topic == "GOAL_MILESTONE":
                if has_goal_plan:
                    generated_answer = {
                        "hi": (
                            f"### 🎯 आपके लक्ष्य की प्रगति ({goal_name})\n\n"
                            f"• **लक्ष्य राशि:** {target_amount_str}\n"
                            f"• **समय सीमा:** {horizon_years_str}\n"
                            f"• **प्रारंभिक बचत:** {initial_amt_str}\n"
                            f"• **प्रस्तावित मासिक योगदान:** {proposed_contr_str}\n"
                            f"• **आवश्यक मासिक योगदान:** {required_contr_str}\n"
                            f"• **अनुमानित परिपक्वता राशि:** {future_val_str}\n"
                            f"• **लक्ष्य स्थिति:** {feasibility_status_str}\n"
                            f"• **मासिक कमी (Shortfall):** {shortfall_str}\n\n"
                            f"👉 समय सीमा बढ़ाने या मासिक योगदान थोड़ा बढ़ाकर आप आसानी से इस लक्ष्य को पूरा कर सकते हैं!"
                        ),
                        "en": (
                            f"### 🎯 Goal Feasibility Review ({goal_name})\n\n"
                            f"**Pre-Computed Milestone Summary:**\n"
                            f"• **Target Amount:** {target_amount_str}\n"
                            f"• **Time Horizon:** {horizon_years_str}\n"
                            f"• **Initial Savings:** {initial_amt_str}\n"
                            f"• **Proposed Contribution:** {proposed_contr_str}\n"
                            f"• **Required Monthly Contribution:** {required_contr_str}\n"
                            f"• **Projected Future Value:** {future_val_str}\n"
                            f"• **Feasibility Status:** {feasibility_status_str}\n"
                            f"• **Monthly Shortfall:** {shortfall_str}\n\n"
                            f"👉 Adjust your investment horizon or monthly savings in the Goal Simulator to optimize your plan!"
                        )
                    }.get(lang, None)
                if not generated_answer:
                    generated_answer = {
                        "hi": (
                            "### 🎯 वित्तीय लक्ष्य (जैसे लैपटॉप या बाइक) कैसे पूरा करें?\n\n"
                            "लक्ष्य-आधारित बचत से बड़ी खरीदारी बिना किसी भारी कर्ज के संभव है:\n\n"
                            "1. **सटीक लक्ष्य राशि तय करें:** जैसे 1 साल बाद ₹60,000 का लैपटॉप।\n"
                            "2. **मासिक विभाजन:** ₹60,000 ÷ 12 महीने = ₹5,000 प्रति माह।\n"
                            "3. **अनुशासित बचत:** अपने मासिक सरप्लस में से सबसे पहले इस योगदान को अलग रखें।\n\n"
                            "⚠️ *आपने अभी गोल सिमुलेटर में लक्ष्य राशि सिमुलेट नहीं की है। नीचे 'Goal Feasibility' पर क्लिक करके अपना लक्ष्य सिमुलेट करें!*"
                        ),
                        "en": (
                            "### 🎯 How to Save for a Milestone Goal (Laptop, Bike, Gadget)\n\n"
                            "Goal-based saving helps you buy what you want without falling into high-interest debt traps:\n\n"
                            "1. **Define Target & Horizon:** e.g., A ₹60,000 laptop in 12 months, or a ₹1,20,000 bike in 2 years.\n"
                            "2. **Break into Monthly Contributions:** Required Monthly = Target ÷ Horizon (adjusted for compound interest).\n"
                            "3. **Check Cashflow Affordability:** Ensure your required contribution fits comfortably inside your available monthly surplus.\n\n"
                            "⚠️ *You have not simulated this milestone in Sanchay yet. Click 'Goal Feasibility' below to simulate exact timelines and monthly contributions!*"
                        )
                    }.get(lang, "Divide your target corpus by your investment horizon to find the required monthly contribution.")

            else:  # SIP_AND_INVESTING
                generated_answer = {
                    "hi": (
                        "### 💡 SIP (सिस्टमैटिक इन्वेस्टमेंट प्लान) क्या है?\n\n"
                        "SIP हर महीने अनुशासित तरीके से बचत और निवेश करने का एक सरल तरीका है:\n\n"
                        "• **यह कैसे काम करता है:** आप हर महीने एक तय तारीख पर एक निश्चित राशि (उदा. ₹1,000 या ₹5,000) निवेश करते हैं।\n"
                        "• **रुपये की लागत का औसतीकरण (Rupee-Cost Averaging):** जब बाज़ार गिरता है तो आपको अधिक यूनिट्स मिलती हैं, और जब चढ़ता है तो कम—जिससे आपका औसत खरीद मूल्य संतुलित रहता है। बाज़ार का समय आंकने की ज़रूरत नहीं होती।\n"
                        "• **SIP बनाम एकमुश्त (Lump-Sum):** एकमुश्त में पूरा पैसा एक ही दिन निवेश होता है जिसमें जोखिम अधिक होता है। नए निवेशकों और नौकरीपेशा के लिए SIP सबसे सुरक्षित और अनुशासित तरीका है।\n"
                        "• **सरकारी गारंटीकृत बचत:** PPF और सुकन्या समृद्धि में भी आप हर महीने मासिक जमा कर सकते हैं, जो 100% सरकारी गारंटी के साथ काम करता है।\n\n"
                        "👉 निवेश हमेशा आपातकालीन निधि (Emergency Fund) सुरक्षित करने के बाद ही शुरू करें!"
                    ),
                    "mr": (
                        "### 💡 SIP (सिस्टिमॅटिक इन्व्हेस्टमेंट प्लॅन) काय आहे?\n\n"
                        "SIP म्हणजे दरमहा शिस्तबद्ध पद्धतीने छोटी रक्कम गुंतवण्याची पद्धत:\n\n"
                        "• **हे कसे कार्य करते:** दरमहा एका निश्चित तारखेला ठराविक रक्कम (उदा. ₹१,००० किंवा ₹५,०००) जमा केली जाते.\n"
                        "• **रुपी कॉस्ट ॲव्हरेजिंग:** मार्केट खाली असताना जास्त युनिट्स आणि वर असताना कमी युनिट्स मिळतात, ज्यामुळे सरासरी किंमत संतुलित राहते.\n"
                        "• **SIP वि. एकरकमी (Lump-Sum):** एकरकमी गुंतवणुकीत जोखीम जास्त असते. नवशिक्यांसाठी दरमहा SIP करणे अधिक सुरक्षित आहे.\n"
                        "• **सरकारी पर्याय:** PPF आणि सुकन्या समृद्धीमध्येही दरमहा पैसे जमा करता येतात."
                    ),
                    "bn": (
                        "### 💡 SIP (সিস্টেমেটিক ইনভেস্টমেন্ট প্ল্যান) কী?\n\n"
                        "SIP হলো নিয়মিত ও শৃঙ্খলিতভাবে সঞ্চয় করার সবচেয়ে জনপ্রিয় পদ্ধতি:\n\n"
                        "• **কীভাবে কাজ করে:** প্রতি মাসে একটি নির্দিষ্ট তারিখে নির্দিষ্ট পরিমাণ অর্থ বিনিয়োগ করা হয়।\n"
                        "• **রুপি-কস্ট অ্যাভারেজিং:** বাজারের ওঠানামাকে কাজে লাগিয়ে গড় ক্রয়মূল্য নিয়ন্ত্রণে রাখে।\n"
                        "• **SIP বনাম এককালীন (Lump-Sum):** প্রথমবার বিনিয়োগকারীদের জন্য এককালীন ঝুঁকি এড়িয়ে মাসে মাসে SIP করা সেরা উপায়।\n"
                        "• **সরকারি বিকল্প:** PPF ও SSY-তেও প্রতি মাসে টাকা জমার সুবিধা রয়েছে।"
                    ),
                    "te": (
                        "### 💡 SIP (సిస్టమాటిక్ ఇన్వెస్ట్‌మెంట్ ప్లాన్) అంటే ఏమిటి?\n\n"
                        "SIP అనేది ప్రతి నెలా క్రమశిక్షణతో కూడిన పొదుపు విధానం:\n\n"
                        "• **ఇది ఎలా పనిచేస్తుంది:** ప్రతి నెలా ఒక నిర్దిష్ట తేదీన స్థిరమైన మొత్తాన్ని (ఉదా. ₹1,000 లేదా ₹5,000) పొదుపు చేస్తారు.\n"
                        "• **రూపీ కాస్ట్ యావరేజింగ్:** మార్కెట్ హెచ్చుతగ్గుల వల్ల కలిగే నష్టాన్ని తగ్గించి సగటు వ్యయాన్ని నియంత్రిస్తుంది.\n"
                        "• **SIP vs ఒకేసారి పెట్టుబడి (Lump-sum):** కొత్తగా పొదుపు చేసేవారికి ఒకేసారి కాకుండా నెలవారీ SIP చేయడం అత్యంత సురక్షితం.\n"
                        "• **ప్రభుత్వ పథకాలు:** PPF మరియు సుకన్య సమృద్ధి పథకాల్లో కూడా నెలవారీ పొదుపు చేయవచ్చు."
                    ),
                    "en": (
                        "### 💡 What is an SIP (Systematic Investment Plan)?\n\n"
                        "An SIP is a disciplined approach to building long-term wealth without stressing over market timing:\n\n"
                        "• **How It Works:** You invest a fixed sum on a set date each month (e.g. ₹1,000 or ₹5,000 on the 5th of every month).\n"
                        "• **Rupee-Cost Averaging:** When markets dip, your fixed contribution buys more units; when markets rise, it buys fewer. This naturally averages out your acquisition cost over time.\n"
                        "• **SIP vs Lump-Sum:** A lump-sum commits all capital on a single day (carrying the risk of entering at a market peak). An SIP spreads investments across economic cycles, making it ideal for first-time investors with monthly salaries.\n"
                        "• **Sovereign Alternatives:** Government small savings schemes like PPF and SSY also accept monthly contributions, offering sovereign guaranteed compound interest without market volatility.\n\n"
                        "👉 Always secure your 3 to 6-month Emergency Fund before committing surplus to investments!"
                    )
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

'''

anchor = "    def generate_grounded_response(self, message: str, language: str = \"en\", context: Optional[Dict[str, Any]] = None) -> SakhiChatResponse:"

if anchor in code and "def _handle_financial_coach" not in code:
    code = code.replace(anchor, handler_code + "\n" + anchor)
    with open(ADAPTER_PATH, "w", encoding="utf-8") as f:
        f.write(code)
    print("Successfully appended _handle_financial_coach to GeminiSakhiAdapter!")
else:
    print("Notice: _handle_financial_coach already present or anchor not found")
