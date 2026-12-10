with open("backend/app/services/gemini_adapter.py", "r", encoding="utf-8") as f:
    text = f.read()

target = """                else:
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
                    req_m = goal_res["required_monthly_savings"]

                if lang == "hinglish":
                    is_timeframe_change = timeframe_years == 2.0 and ("two" in msg_lower or "2" in msg_lower)
                    tf_context_note = " (1 saal ke ₹8,069/mo se kam — monthly burden lagbhag 52% ghat jata hai)" if is_timeframe_change else ""
                    generated_answer = f\"\"\"### 🎯 {goal_name} Goal Feasibility Analysis

**Direct Answer:**
Bilkul! {timeframe_display_en} mein **₹{format_inr(target_amount)}** ki {goal_name} lene ke liye aapko **₹{format_inr(req_m)} per month** save karna hoga (7% safe annual yield par){tf_context_note}.

**Sanchay Feasibility Calculation:**
• **Target Corpus:** {timeframe_display_en} mein ₹{format_inr(target_amount)}
• **Required Monthly Savings:** **₹{format_inr(req_m)}/month**
• **Budget Assessment:** {goal_res['message']}

**Practical Recommendations:**
1. **Dedicated RD:** Salary aate hi ₹{format_inr(req_m)} ek dedicated 1-2 saal ki Recurring Deposit (RD) mein auto-debit kar dein.
2. **High-Interest Loan se bachein:** 14-18% ke expensive two-wheeler loan ke bajaye advance saving karne se interest dene ke bajaye interest milta hai.

💬 *Kya ₹{format_inr(req_m)}/month save karna aapke monthly cashflow mein easily fit hota hai?*\"\"\"
                elif lang == "hi":
                    generated_answer = f\"\"\"### 🎯 {goal_name} लक्ष्य व्यवहार्यता विश्लेषण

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

💬 *क्या ₹{format_inr(req_m)}/माह की बचत आपके मौजूदा मासिक बजट में आसानी से बैठती है?*\"\"\"
                else:
                    is_timeframe_change = timeframe_years == 2.0 and ("two" in msg_lower or "2" in msg_lower)
                    tf_context_note = f" (down from ~₹8,069/mo for 1 year—reducing your monthly cash commitment by ~52%)" if is_timeframe_change else ""
                    generated_answer = f\"\"\"### 🎯 {goal_name} Goal Feasibility Analysis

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

💬 *Does saving ₹{format_inr(req_m)}/month fit comfortably within your current monthly cashflow?*\"\"\""""

replacement = """                else:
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
                    req_m = goal_res["required_monthly_savings"]

                    if lang == "hinglish":
                        is_timeframe_change = timeframe_years == 2.0 and ("two" in msg_lower or "2" in msg_lower)
                        tf_context_note = " (1 saal ke ₹8,069/mo se kam — monthly burden lagbhag 52% ghat jata hai)" if is_timeframe_change else ""
                        generated_answer = f\"\"\"### 🎯 {goal_name} Goal Feasibility Analysis

**Direct Answer:**
Bilkul! {timeframe_display_en} mein **₹{format_inr(target_amount)}** ki {goal_name} lene ke liye aapko **₹{format_inr(req_m)} per month** save karna hoga (7% safe annual yield par){tf_context_note}.

**Sanchay Feasibility Calculation:**
• **Target Corpus:** {timeframe_display_en} mein ₹{format_inr(target_amount)}
• **Required Monthly Savings:** **₹{format_inr(req_m)}/month**
• **Budget Assessment:** {goal_res['message']}

**Practical Recommendations:**
1. **Dedicated RD:** Salary aate hi ₹{format_inr(req_m)} ek dedicated 1-2 saal ki Recurring Deposit (RD) mein auto-debit kar dein.
2. **High-Interest Loan se bachein:** 14-18% ke expensive two-wheeler loan ke bajaye advance saving karne se interest dene ke bajaye interest milta hai.

💬 *Kya ₹{format_inr(req_m)}/month save karna aapke monthly cashflow mein easily fit hota hai?*\"\"\"
                    elif lang == "hi":
                        generated_answer = f\"\"\"### 🎯 {goal_name} लक्ष्य व्यवहार्यता विश्लेषण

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

💬 *क्या ₹{format_inr(req_m)}/माह की बचत आपके मौजूदा मासिक बजट में आसानी से बैठती है?*\"\"\"
                    else:
                        is_timeframe_change = timeframe_years == 2.0 and ("two" in msg_lower or "2" in msg_lower)
                        tf_context_note = f" (down from ~₹8,069/mo for 1 year—reducing your monthly cash commitment by ~52%)" if is_timeframe_change else ""
                        generated_answer = f\"\"\"### 🎯 {goal_name} Goal Feasibility Analysis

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

💬 *Does saving ₹{format_inr(req_m)}/month fit comfortably within your current monthly cashflow?*\"\"\""""

if target in text:
    text = text.replace(target, replacement, 1)
    with open("backend/app/services/gemini_adapter.py", "w", encoding="utf-8") as f:
        f.write(text)
    print("Indentation fixed successfully!")
else:
    # Try normalized newlines
    text_norm = text.replace("\r\n", "\n")
    if target in text_norm:
        text_norm = text_norm.replace(target, replacement, 1)
        with open("backend/app/services/gemini_adapter.py", "w", encoding="utf-8") as f:
            f.write(text_norm)
        print("Indentation fixed with normalized newlines!")
    else:
        print("Target block not found for indentation fix")

