import re

path = 'SANCHAY/backend/app/services/gemini_adapter.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update system_instruction Rule 3
old_rule_3 = """3. For goal questions (e.g. "Can I buy a bike next year?", "What if I change the goal to two years?"), call calculate_goal_feasibility(). For a bike, if the user did NOT specify a target price, use the standard commuter bike benchmark of ₹70,000 (which requires ₹5,649/mo). If the user specified an explicit target amount (e.g. ₹1,00,000 or one lakh), ALWAYS use their explicit amount."""

new_rule_3 = """3. For milestone goal questions (such as saving for a bike, laptop, car, or other goal):
   - If the user specifies an explicit target amount (e.g. ₹1,00,000 or one lakh), ALWAYS use their explicit amount—NEVER replace an explicit user-provided target amount with any default.
   - If the user says they want to save for a bike or other goal but does NOT specify its price or target amount, DO NOT assume ₹70,000 or any arbitrary amount. Instead, warmly ask the user for their target budget or estimated price of the bike.
   - If the timeframe is missing, also ask how long the user has (in months or years) to reach the goal.
   - When asking for missing price or timeframe, ALWAYS match the user's detected language and writing script (Hinglish in Roman script, Hindi in Devanagari script, English in English, Marathi in Marathi, Bengali in Bengali, Telugu in Telugu).
   - Only call calculate_goal_feasibility() when both target amount and timeframe are known (from the current query or conversation history)."""

if old_rule_3 in content:
    content = content.replace(old_rule_3, new_rule_3)
    print("Updated system_instruction Rule 3 successfully!")
else:
    print("WARNING: Could not find old_rule_3")

# 2. Update is_goal_query deterministic handling
old_goal_block = """                # 2. Extract explicit target amount from current query or history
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
                month_m = re.search(r'([\\d]+)\\s*(?:months?|महिने|माह|মাস|నెలలు)', msg_lower)
                year_m = re.search(r'([\\d]+|one|two|three|four|five|six|seven|eight|nine|ten|पाच|पांच|दोन|दो|तीन|चार|एक)\\s*(?:years?|वर्ष|वर्षां|साल|বছর|సంవత్సరాలు)', msg_lower)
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
                req_m = goal_res["required_monthly_savings"]"""

new_goal_block = """                # 2. Extract explicit target amount from current query or history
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

                # 3. Extract duration horizon (months or years) without assuming default
                timeframe_years = None
                timeframe_display_en = ""
                timeframe_display_hi = ""

                month_m = re.search(r'([\\d]+)\\s*(?:months?|महिने|माह|মাস|నెలలు|mahine|mahino)', msg_lower)
                year_m = re.search(r'([\\d]+|one|two|three|four|five|six|seven|eight|nine|ten|पाच|पांच|दोन|दो|तीन|चार|एक)\\s*(?:years?|वर्ष|वर्षां|साल|বছর|సంవత్సరాలు|saal)', msg_lower)
                word_to_num = {
                    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
                    'एक': 1, 'दोन': 2, 'दो': 2, 'तीन': 3, 'चार': 4, 'पाच': 5, 'पांच': 5
                }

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
                elif any(w in msg_lower for w in ["next year", "अगले साल", "पुढील वर्ष", "1 वर्ष", "one year", "agle saal", "1 saal"]):
                    timeframe_years = 1.0
                    timeframe_display_en = "1 year(s)"
                    timeframe_display_hi = "1 वर्ष"
                elif any(w in msg_lower for w in ["change to 2", "change the goal to two", "take 2", "2 years", "two years", "2 वर्ष", "दोन वर्ष", "दो साल", "2 saal", "do saal"]):
                    timeframe_years = 2.0
                    timeframe_display_en = "2 year(s)"
                    timeframe_display_hi = "2 वर्ष"
                elif active_goal_facts.get("horizon_years"):
                    timeframe_years = float(active_goal_facts.get("horizon_years"))
                    timeframe_display_en = f"{timeframe_years:g} year(s)"
                    timeframe_display_hi = f"{timeframe_years:g} वर्ष"
                elif context and context.get("history"):
                    for h in reversed(context.get("history")):
                        pt = h.get("text", "").lower()
                        if any(w in pt for w in ["next year", "अगले साल", "one year", "1 year", "agle saal"]):
                            timeframe_years = 1.0
                            timeframe_display_en = "1 year(s)"
                            timeframe_display_hi = "1 वर्ष"
                            break
                        elif any(w in pt for w in ["two years", "2 years", "दो साल", "2 वर्ष", "2 saal"]):
                            timeframe_years = 2.0
                            timeframe_display_en = "2 year(s)"
                            timeframe_display_hi = "2 वर्ष"
                            break

                # 4. Clarification check: If target price or timeframe is missing, ask the user!
                if target_amount is None:
                    # Target price is missing - DO NOT assume ₹70,000 or any arbitrary amount!
                    if timeframe_years is None:
                        # Both target price and timeframe are missing
                        if lang == "hinglish":
                            generated_answer = f\"\"\"### 🎯 {goal_name} Savings Plan

{goal_name} ke liye saving shuru karna ek bohot accha goal hai! Aap kis budget ya price ki {goal_name.lower()} lene ki soch rahe hain (aapka target amount kitna hai), aur aap ise kitne samay (mahine ya saal) mein kharidna chahte hain?\"\"\"
                        elif lang == "hi":
                            generated_answer = f\"\"\"### 🎯 {goal_name} बचत योजना

{goal_name} के लिए बचत शुरू करना एक बहुत ही बढ़िया लक्ष्य है! सटीक बचत योजना बनाने के लिए, आप किस बजट या अनुमानित कीमत की {goal_name.lower()} खरीदना चाहते हैं (आपका टारगेट अमाउंट कितना है), और आपका लक्ष्य इसे कितने समय (महीने या साल) में खरीदने का है?\"\"\"
                        elif lang == "mr":
                            generated_answer = f\"\"\"### 🎯 {goal_name} बचत नियोजन

{goal_name} साठी बचत करणे हे एक उत्तम उद्दिष्ट आहे! अचूक नियोजन करण्यासाठी, आपले अंदाजे बजेट (किंमत) किती आहे आणि किती कालावधीत आपल्याला ही खरेदी करायची आहे?\"\"\"
                        elif lang == "bn":
                            generated_answer = f\"\"\"### 🎯 {goal_name} সঞ্চয় পরিকল্পনা

{goal_name}-এর জন্য সঞ্চয় শুরু করা একটি দারুণ লক্ষ্য! সঠিক পরিকল্পনা তৈরি করতে, এর আনুমানিক বাজেট (টার্গেট মূল্য) কত এবং কত সময়ের মধ্যে আপনি এটি কিনতে চান?\"\"\"
                        elif lang == "te":
                            generated_answer = f\"\"\"### 🎯 {goal_name} పొదుపు ప్రణాళిక

{goal_name} కోసం పొదుపు చేయడం చాలా మంచి లక్ష్యం! ఖచ్చితమైన ప్రణాళిక కోసం, మీ అంచనా బడ్జెట్ ఎంత మరియు ఎంత కాలంలో దీనిని కొనుగోలు చేయాలనుకుంటున్నారు?\"\"\"
                        else:
                            generated_answer = f\"\"\"### 🎯 {goal_name} Savings Plan

Saving for a {goal_name.lower()} is a fantastic goal! To calculate your exact monthly savings contribution, what is your estimated budget or target price for the {goal_name.lower()}, and in what timeframe (months or years) do you plan to buy it?\"\"\"
                    else:
                        # Timeframe is known (e.g. next year), but price is missing
                        if lang == "hinglish":
                            generated_answer = f\"\"\"### 🎯 {goal_name} Savings Plan ({timeframe_display_en})

{timeframe_display_en} mein {goal_name.lower()} lene ka goal bohot accha hai! Aapke liye exact monthly savings calculate karne ke liye, aap kis price ya budget ki {goal_name.lower()} lene ki soch rahe hain (aapka target amount kitna hai)?\"\"\"
                        elif lang == "hi":
                            generated_answer = f\"\"\"### 🎯 {goal_name} बचत योजना ({timeframe_display_hi})

{timeframe_display_hi} में {goal_name.lower()} खरीदने का लक्ष्य बहुत ही बढ़िया है! सटीक मासिक बचत की गणना करने के लिए, आप किस बजट या अनुमानित कीमत की {goal_name.lower()} खरीदना चाहते हैं (आपका टारगेट अमाउंट कितना है)?\"\"\"
                        elif lang == "mr":
                            generated_answer = f\"\"\"### 🎯 {goal_name} बचत नियोजन ({timeframe_display_hi})

{timeframe_display_hi} मध्ये {goal_name.lower()} खरेदी करण्याचे उद्दिष्ट उत्तम आहे! अचूक मासिक बचत काढण्यासाठी आपले अंदाजे बजेट (किंमत) किती आहे?\"\"\"
                        elif lang == "bn":
                            generated_answer = f\"\"\"### 🎯 {goal_name} সঞ্চয় পরিকল্পনা

{timeframe_display_en}-এ {goal_name.lower()} কেনার জন্য সঠিক मासिक সঞ্চয় হিসাব করতে, আপনার আনুমানিক বাজেট বা টার্গেট মূল্য কত?\"\"\"
                        elif lang == "te":
                            generated_answer = f\"\"\"### 🎯 {goal_name} పొదుపు ప్రణాళిక

{timeframe_display_en} లో {goal_name.lower()} కొనుగోలు చేయడానికి ఖచ్చితమైన నెలవారీ పొదుపును లెక్కించడానికి, మీ అంచనా బడ్జెట్ ఎంత?\"\"\"
                        else:
                            generated_answer = f\"\"\"### 🎯 {goal_name} Savings Plan ({timeframe_display_en})

Planning to buy a {goal_name.lower()} in {timeframe_display_en} is a great goal! To calculate your exact required monthly savings, what is your estimated budget or target price for the {goal_name.lower()}?\"\"\"

                elif timeframe_years is None:
                    # Target price is known, but timeframe is missing
                    if lang == "hinglish":
                        generated_answer = f\"\"\"### 🎯 {goal_name} Savings Plan (₹{format_inr(target_amount)})

₹{format_inr(target_amount)} ki {goal_name.lower()} ke liye exact monthly savings calculate karne ke liye, aapka target timeframe kitna hai (aap ise kitne mahine ya saal mein kharidna chahte hain)?\"\"\"
                    elif lang == "hi":
                        generated_answer = f\"\"\"### 🎯 {goal_name} बचत योजना (₹{format_inr(target_amount)})

₹{format_inr(target_amount)} की {goal_name.lower()} के लिए सटीक मासिक बचत निकालने के लिए, आपका लक्ष्य इसे कितने समय (महीने या साल) में खरीदने का है?\"\"\"
                    elif lang == "mr":
                        generated_answer = f\"\"\"### 🎯 {goal_name} बचत नियोजन (₹{format_inr(target_amount)})

₹{format_inr(target_amount)} च्या {goal_name.lower()} साठी मासिक बचत काढण्यासाठी, आपला कालावधी (महिने किंवा वर्ष) किती आहे?\"\"\"
                    elif lang == "bn":
                        generated_answer = f\"\"\"### 🎯 {goal_name} সঞ্চয় পরিকল্পনা (₹{format_inr(target_amount)})

₹{format_inr(target_amount)}-এর {goal_name.lower()} কেনার জন্য সঠিক মাসিক সঞ্চয় হিসাব করতে, আপনার সময়সীমা কত (কত মাস বা বছর)?\"\"\"
                    elif lang == "te":
                        generated_answer = f\"\"\"### 🎯 {goal_name} పొదుపు ప్రణాళిక (₹{format_inr(target_amount)})

₹{format_inr(target_amount)} విలువైన {goal_name.lower()} కోసం ఖచ్చితమైన నెలవారీ పొదుపు లెక్కించడానికి, మీరు ఎంత కాలంలో (నెలలు లేదా సంవత్సరాలు) కొనుగోలు చేయాలనుకుంటున్నారు?\"\"\"
                    else:
                        generated_answer = f\"\"\"### 🎯 {goal_name} Savings Plan (₹{format_inr(target_amount)})

To calculate your required monthly savings for a ₹{format_inr(target_amount)} {goal_name.lower()}, what is your target timeframe (how many months or years do you have to achieve this goal)?\"\"\"

                else:
                    # Both target_amount and timeframe_years are known!
                    # Execute deterministic calculate_goal_feasibility using EXACT user amount!
                    goal_res = calculate_goal_feasibility(
                        target_amount=target_amount,
                        timeframe_years=timeframe_years,
                        monthly_income=query_income,
                        monthly_surplus=monthly_surplus_val,
                        assumed_rate_pct=7.0,
                        goal_name=goal_name
                    )
                    tools_executed.append({"name": "calculate_goal_feasibility", "result": goal_res})
                    req_m = goal_res["required_monthly_savings"]"""

if old_goal_block in content:
    content = content.replace(old_goal_block, new_goal_block)
    print("Updated is_goal_query deterministic handling successfully!")
else:
    print("WARNING: Could not find old_goal_block")

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Saved gemini_adapter.py successfully!")

