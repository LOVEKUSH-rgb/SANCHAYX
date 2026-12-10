"""
scratch/update_coach_implementation.py
Replaces _handle_financial_coach in backend/app/services/gemini_adapter.py
with the Gemini Native Function-Calling tool execution loop and deterministic tool-grounded fallback.
"""

import sys
import re
from pathlib import Path

adapter_path = Path("backend/app/services/gemini_adapter.py")
content = adapter_path.read_text(encoding="utf-8")

# Find the start and end of _handle_financial_coach
start_marker = "    def _handle_financial_coach("
end_marker = "    def generate_grounded_response("

start_pos = content.find(start_marker)
end_pos = content.find(end_marker)

assert start_pos != -1, "start_marker not found"
assert end_pos != -1, "end_marker not found"

new_code = '''    def _handle_financial_coach(
        self,
        message: str,
        language: str = "en",
        context: Optional[Dict[str, Any]] = None,
        user_name: Optional[str] = None
    ) -> SakhiChatResponse:
        """
        AI Personal Finance Coach & Gemini Native Tool-Calling Assistant.
        Executes deterministic financial calculations and scheme lookups via registered Python tools.
        Grounds all calculations in Sanchay's deterministic math engines.
        """
        context = context or {}
        lang = detect_user_language(message, fallback_lang=language)
        msg_lower = message.lower().strip()

        # -------------------------------------------------------------
        # 1. Dynamically bind request context to get_user_financial_context tool
        # -------------------------------------------------------------
        def bound_get_user_financial_context() -> Dict[str, Any]:
            """Retrieves the user's declared financial health, budget, active goal, and profile from the current session."""
            return get_user_financial_context(context=context)

        tool_map = {
            "get_user_financial_context": bound_get_user_financial_context,
            "calculate_budget": calculate_budget,
            "calculate_financial_health": calculate_financial_health,
            "calculate_sip_projection": calculate_sip_projection,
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

        # -------------------------------------------------------------
        # 2. System Instruction for Gemini
        # -------------------------------------------------------------
        lang_map = {
            "en": "English",
            "hi": "Hindi (हिंदी in Devanagari script)",
            "mr": "Marathi (मराठी)",
            "bn": "Bengali (বাংলা)",
            "te": "Telugu (తెలుగు)"
        }
        target_lang = lang_map.get(lang, "English")

        system_instruction = f"""You are Sakhi, an intelligent, empathetic, and specialized personal finance companion for Sanchay (India).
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
"""

        # -------------------------------------------------------------
        # 3. Attempt Native Gemini Function Calling
        # -------------------------------------------------------------
        tools_executed = []
        generated_answer = None
        client = self.get_client()

        if client and self.api_key:
            try:
                import google.generativeai as genai
                model_name = getattr(client, "model_name", "gemini-1.5-flash")
                if not model_name or "gemini" not in str(model_name):
                    model_name = "gemini-1.5-flash"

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
                generated_answer = None

        # -------------------------------------------------------------
        # 4. Deterministic Tool-Grounded Fallback Engine
        # -------------------------------------------------------------
        if not generated_answer:
            # Topic 1: Milestone Goal & Affordability (e.g. Bike, Laptop, Car, Affordability)
            is_goal_query = any(w in msg_lower for w in ["bike", "laptop", "car", "scooter", "motorcycle", "phone", "mobile", "afford", "kharid", "buy", "purchase", "target", "milestone", "take 2 years", "take 3 years", "extend"])
            
            # Topic 2: SIP & Compounding ("invest ₹3,000 for 5 years", "what is an sip", "compounding")
            is_sip_query = any(w in msg_lower for w in ["sip", "invest", "compounding", "compound interest", "chakravriddhi", "rupee cost"])
            
            # Topic 3: Remaining Balance / Money Left / Surplus
            is_balance_query = any(w in msg_lower for w in ["money do i have left", "money left", "balance", "surplus", "how much is left", "kitne paise bache", "bachat"])
            
            # Topic 4: Spending Analysis / Overspending
            is_spending_query = any(w in msg_lower for w in ["spending too much", "overspending", "spending more", "where am i spending", "kharch", "50/30/20", "budget rule"])
            
            # Topic 5: Emergency Fund
            is_emergency_query = any(w in msg_lower for w in ["emergency fund", "runway", "cushion", "aapatkaleen", "emergency"])

            if is_goal_query and not (is_sip_query and not any(w in msg_lower for w in ["bike", "laptop", "car", "afford", "buy"])):
                # Extract goal parameters
                goal_name = "Milestone Goal"
                target_amount = 70000.0
                if any(w in msg_lower for w in ["bike", "motorcycle", "scooter", "बाईक", "बाइक"]):
                    goal_name = "Bike"
                    target_amount = 70000.0
                elif any(w in msg_lower for w in ["laptop", "computer", "लॅपटॉप", "लैपटॉप"]):
                    goal_name = "Laptop"
                    target_amount = 60000.0
                elif "car" in msg_lower:
                    goal_name = "Car"
                    target_amount = 500000.0
                elif active_goal_facts.get("goal_name"):
                    goal_name = active_goal_facts.get("goal_name")
                    target_amount = float(active_goal_facts.get("target_amount") or 70000.0)
                else:
                    # Check conversation history for previous goal
                    if context.get("history"):
                        for h in reversed(context.get("history")):
                            pt = h.get("text", "").lower()
                            if "bike" in pt:
                                goal_name = "Bike"
                                target_amount = 70000.0
                                break
                            elif "laptop" in pt:
                                goal_name = "Laptop"
                                target_amount = 60000.0
                                break

                # Extract years horizon
                timeframe_years = 1.0
                if any(w in msg_lower for w in ["2 years", "two years", "take 2"]):
                    timeframe_years = 2.0
                elif any(w in msg_lower for w in ["3 years", "three years", "take 3"]):
                    timeframe_years = 3.0
                elif any(w in msg_lower for w in ["5 years", "five years", "take 5"]):
                    timeframe_years = 5.0
                elif any(w in msg_lower for w in ["6 months", "half year"]):
                    timeframe_years = 0.5

                # Extract income from query if mentioned
                inc_match = re.search(r'(?:earn|salary|income|kama(?:ta|ti)?)\s*(?:of|is|hai)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+)', msg_lower)
                query_income = float(inc_match.group(1).replace(',', '')) if inc_match else monthly_income_val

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
                surplus_display = f"₹{monthly_surplus_val:,.0f}/mo" if monthly_surplus_val is not None else "Undeclared"
                
                if lang == "hi":
                    generated_answer = f"""### 🎯 {goal_name} लक्ष्य व्यवहार्यता विश्लेषण

**परिणाम:** {"✅ लक्ष्य साध्य है (Achievable)!" if goal_res['is_feasible'] else "⚠️ अतिरिक्त बचत आवश्यक (Shortfall)"}
• **लक्ष्य राशि:** {timeframe_years:g} वर्ष में ₹{target_amount:,.0f}
• **आवश्यक मासिक बचत:** **₹{req_m:,.0f} प्रति माह** (7% वार्षिक संप्रभु/ऋण दर पर)
• **मासिक बजट मूल्यांकन:** {goal_res['message']}
• **सुरक्षित सलाह:** हर महीने ₹{req_m:,.0f} की अनुशासित बचत पोस्ट ऑफिस आरडी (RD) या सुरक्षित बैंक खाते में रखें ताकि बिना किसी महंगे कर्ज के आपका लक्ष्य पूरा हो सके!"""
                elif lang == "mr":
                    generated_answer = f"""### 🎯 {goal_name} उद्दिष्ट व्यवहार्यता विश्लेषण

**निकाल:** {"✅ उद्दिष्ट साध्य आहे (Achievable)!" if goal_res['is_feasible'] else "⚠️ अतिरिक्त बचत आवश्यक"}
• **उद्दिष्ट रक्कम:** {timeframe_years:g} वर्षात ₹{target_amount:,.0f}
• **आवश्यक मासिक बचत:** **₹{req_m:,.0f}/महिना** (७% अंदाजित दराने)
• **मूल्यांकन:** {goal_res['message']}"""
                elif lang == "bn":
                    generated_answer = f"""### 🎯 {goal_name} লক্ষ্য সম্ভাব্যতা বিশ্লেষণ

**ফলাফল:** {"✅ লক্ষ্য অর্জনযোগ্য (Achievable)!" if goal_res['is_feasible'] else "⚠️ অতিরিক্ত সঞ্চয় প্রয়োজন"}
• **লক্ষ্য পরিমাণ:** {timeframe_years:g} বছরে ₹{target_amount:,.0f}
• **প্রয়োজনীয় মাসিক সঞ্চয়:** **₹{req_m:,.0f}/মাস** (৭% আনুমানিক সুদের হারে)
• **মূল্যায়ন:** {goal_res['message']}"""
                elif lang == "te":
                    generated_answer = f"""### 🎯 {goal_name} లక్ష్య సాధ్యత విశ్లేషణ

**ఫలితం:** {"✅ లక్ష్యం సాధించవచ్చు (Achievable)!" if goal_res['is_feasible'] else "⚠️ అదనపు పొదుపు అవసరం"}
• **లక్ష్య మొత్తం:** {timeframe_years:g} సంవత్సరంలో ₹{target_amount:,.0f}
• **అవసరమైన నెలవారీ పొదుపు:** **₹{req_m:,.0f}/నెల** (7% అంచనా రేటుతో)
• **విశ్లేషణ:** {goal_res['message']}"""
                else:
                    generated_answer = f"""### 🎯 {goal_name} Goal Feasibility Analysis

**Verdict:** {"✅ Goal is Achievable!" if goal_res['is_feasible'] else "⚠️ Additional Savings Needed"}
• **Target Corpus:** ₹{target_amount:,.0f} in {timeframe_years:g} year(s)
• **Required Monthly Savings:** **₹{req_m:,.0f}/month** (at illustrative 7.0% p.a. sovereign/debt yield)
• **Budget Assessment:** {goal_res['message']}
• **Prudent Financial Guidance:** Maintain this disciplined monthly contribution in a secure yield option (like Post Office RD or liquid buffer) to fund your milestone without expensive personal loans!"""

            elif is_sip_query and ("invest" in msg_lower or "sip" in msg_lower or "compounding" in msg_lower):
                # Extract SIP numbers
                m_match = re.search(r'(?:₹|rs\.?|inr)?\s*([\d,]+)\s*(?:per|\/)?\s*(?:month|mo|pm)?', msg_lower)
                y_match = re.search(r'([\d]+|one|two|three|four|five|six|seven|eight|nine|ten)\s*years?', msg_lower)
                word_to_num = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10}
                m_inv = float(m_match.group(1).replace(',', '')) if m_match else 3000.0
                y_hor = 5.0
                if y_match:
                    val = y_match.group(1).lower()
                    y_hor = float(word_to_num.get(val, val))

                sip_res = calculate_sip_projection(monthly_investment=m_inv, timeframe_years=y_hor)
                tools_executed.append({"name": "calculate_sip_projection", "result": sip_res})

                tot_inv = sip_res["total_principal_invested"]
                proj_fv = sip_res["projected_future_value"]
                gain = sip_res["estimated_returns"]
                fv_7 = sip_res["comparative_scenarios"]["conservative_7pct_sovereign_style"]["projected_future_value"]
                fv_12 = sip_res["comparative_scenarios"]["growth_12pct_long_term"]["projected_future_value"]

                if lang == "hi":
                    generated_answer = f"""### 📈 एसआईपी (SIP) एवं चक्रवृद्धि ब्याज अनुमान (₹{m_inv:,.0f}/माह, {y_hor:g} वर्ष)

**संचय शुद्ध गणितीय गणना (Ordinary Annuity):**
• **मासिक निवेश:** ₹{m_inv:,.0f} प्रति माह
• **समय सीमा:** {y_hor:g} वर्ष ({int(y_hor * 12)} महीने)
• **कुल जमा मूलधन:** **₹{tot_inv:,.0f}**
• **अनुमानित कुल राशि (10% संतुलित दर पर):** **₹{proj_fv:,.0f}**
• **अनुमानित चक्रवृद्धि लाभ:** **₹{gain:,.0f}**

**तुलनात्मक परिदृश्य (Comparative Benchmarks):**
• **सुरक्षित (7% संप्रभु/PPF शैली):** **₹{fv_7:,.0f}** (लाभ: ₹{fv_7 - tot_inv:,.0f})
• **संतुलित (10% दर):** **₹{proj_fv:,.0f}** (लाभ: ₹{gain:,.0f})
• **दीर्घकालिक विकास (12% दर):** **₹{fv_12:,.0f}** (लाभ: ₹{fv_12 - tot_inv:,.0f})

*नोट: यह गणना साधारण वार्षिकी (महीने के अंत में जमा) के चक्रवृद्धि सूत्र पर आधारित है। बाजार से जुड़े रिटर्न सांकेतिक हैं और निश्चित नहीं होते।*"""
                else:
                    generated_answer = f"""### 📈 SIP & Compound Growth Projection (₹{m_inv:,.0f}/month for {y_hor:g} years)

**Sanchay Deterministic Calculation (Ordinary Annuity):**
• **Monthly Investment:** ₹{m_inv:,.0f}/month
• **Time Horizon:** {y_hor:g} years ({int(y_hor * 12)} monthly contributions)
• **Total Principal Invested:** **₹{tot_inv:,.0f}**
• **Projected Future Value (at 10% balanced benchmark):** **₹{proj_fv:,.0f}**
• **Estimated Compound Returns:** **₹{gain:,.0f}**

**Comparative Benchmark Scenarios:**
• **Conservative (7% p.a. sovereign style, e.g. PPF/Debt):** **₹{fv_7:,.0f}** (Gain: ₹{fv_7 - tot_inv:,.0f})
• **Moderate (10% p.a. balanced):** **₹{proj_fv:,.0f}** (Gain: ₹{gain:,.0f})
• **Growth (12% p.a. disciplined equity):** **₹{fv_12:,.0f}** (Gain: ₹{fv_12 - tot_inv:,.0f})

*Note: Calculations use standard ordinary annuity compounding (end-of-month timing). Market-linked returns are illustrative and fluctuate with market cycles.*"""

            elif is_balance_query or is_spending_query:
                if has_income_data:
                    surplus_status = "Positive monthly cashflow available for savings & goals" if monthly_surplus_val > 0 else "Zero or negative surplus (Budget optimization recommended)"
                    if lang == "hi":
                        generated_answer = f"""### 💰 आपका मासिक कैशफ्लो एवं शेष बचत सरप्लस

**संचय बजट रिपोर्ट:**
• **मासिक आय:** ₹{monthly_income_val:,.0f}/माह
• **कुल मासिक खर्च:** ₹{total_expenses_val:,.0f}/माह
• **उपलब्ध मासिक सरप्लस (बचत क्षमता):** **₹{monthly_surplus_val:,.0f}/माह** ({surplus_status})
• **बचत दर (Savings Rate):** **{round((monthly_surplus_val / monthly_income_val) * 100, 1)}%** (50/30/20 नियम के अनुसार 20% अनुशंसित)

👉 आप अपने मासिक सरप्लस में से आपातकालीन निधि और लक्ष्यों (जैसे लैपटॉप/बाइक) के लिए अनुशासित निवेश कर सकते हैं!"""
                    else:
                        generated_answer = f"""### 💰 Your Monthly Cashflow & Remaining Surplus

**Sanchay Verified Budget Summary:**
• **Monthly Take-Home Income:** ₹{monthly_income_val:,.0f}/month
• **Total Monthly Expenses:** ₹{total_expenses_val:,.0f}/month
• **Available Monthly Surplus:** **₹{monthly_surplus_val:,.0f}/month** ({surplus_status})
• **Current Savings Rate:** **{round((monthly_surplus_val / monthly_income_val) * 100, 1)}%** (50/30/20 guideline benchmark: 20%)

👉 This surplus can be safely allocated towards your emergency fund runway and milestone goals!"""
                else:
                    if lang == "hi":
                        generated_answer = """### 💰 आपके बजट की जानकारी प्रतीक्षित है

आपने अभी तक **Smart Budget Planner** में अपनी आय एवं खर्च दर्ज नहीं किए हैं।

👉 अपनी सटीक मासिक बचत राशि (Surplus) और खर्चों का विश्लेषण देखने के लिए नीचे **'Smart Budget'** पर क्लिक करें या **'Fill Sample Data'** चुनें!"""
                    else:
                        generated_answer = """### 💰 Financial Information Pending

You have not declared your income and monthly expenses in the **Smart Budget Planner** yet.

👉 To calculate your exact remaining surplus and budget breakdown, click **'Smart Budget'** below or choose **'Fill Sample Data'**!"""

            else:
                # Default financial education & scheme guidance
                schemes_res = search_government_schemes(query="savings", max_results=3)
                tools_executed.append({"name": "search_government_schemes", "result": schemes_res})
                generated_answer = """### 📊 Sanchay Personal Finance Guidance

Disciplined financial planning starts with understanding your cashflow:
• **50/30/20 Rule:** 50% for essential needs, 30% for lifestyle wants, and 20% for savings & investments.
• **Emergency Cushion:** Always maintain 3–6 months of essential living expenses in liquid savings before long-term investments.
• **Sovereign Safety:** For guaranteed returns and tax benefits, explore Government of India small savings schemes like **PPF, SSY, and SCSS**.

👉 Use the **Smart Budget Planner** or **Goal Feasibility Simulator** to customize your personal plan!"""

        # -------------------------------------------------------------
        # 5. Sanitize & Assemble Response
        # -------------------------------------------------------------
        # Gather evidence numbers from tools executed for guardrail check
        evidence_numbers = []
        if has_income_data:
            evidence_numbers.extend([monthly_income_val, monthly_surplus_val, total_expenses_val])
        for te in tools_executed:
            res = te.get("result", {})
            for k in ["required_monthly_savings", "projected_future_value", "total_principal_invested", "target_amount", "estimated_returns"]:
                if res.get(k) is not None:
                    evidence_numbers.append(float(res[k]))

        sanitized_answer, guardrail_applied = self.sanitize_numerical_guardrails(
            generated_answer,
            [{"raw_user_numbers": evidence_numbers}] if evidence_numbers else []
        )

        # Action buttons based on tools and query context
        action_buttons = [
            SakhiActionButton(label="Smart Budget", action="navigate", payload={"path": "/financial-health"}),
            SakhiActionButton(label="Goal Simulator", action="navigate", payload={"path": "/goal"}),
            SakhiActionButton(label="Explore Schemes", action="navigate", payload={"path": "/explore"})
        ]

        suggested_prompts = [
            "Can I buy a bike next year?",
            "What happens if I invest ₹3,000 for 5 years?",
            "How much money do I have left?",
            "Explain compound interest"
        ]

        sources = [
            SourceCitation(
                scheme_id="rbi_financial_education",
                scheme_name="Reserve Bank of India — National Strategy for Financial Inclusion",
                authority="Reserve Bank of India",
                source_authority="Reserve Bank of India",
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

content = content[:start_pos] + new_code + "\n\n" + content[end_pos:]
adapter_path.write_text(content, encoding="utf-8")
print("Successfully replaced _handle_financial_coach.")

