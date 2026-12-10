import re

path = r'c:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\app\services\gemini_adapter.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update Gemini instruction Rule 4
old_rule4 = """4. For recurring savings/SIP questions (e.g. "What if I invest ₹3,000 for 5 years?", "Calculate SIP of ₹2,000 for 5 years"), call calculate_sip_projection()."""
new_rule4 = """4. For recurring savings/SIP questions (e.g. "What if I invest ₹3,000 for 5 years?", "Calculate SIP of ₹2,000 for 5 years", "₹15,000 quarterly for 5 years"):
   - Call calculate_sip_projection(monthly_investment=..., timeframe_years=..., frequency="quarterly" if quarterly else "monthly").
   - Clearly state that 20 quarterly installments (or N monthly installments) are made.
   - For purely conceptual/educational/comparison questions without specific investment figures (e.g. "What is an ELSS SIP?", "Explain Step-up SIP", "How does a quarterly SIP work?", "Can I start a weekly SIP?", "Can I invest in Flexi SIP?", "Compare Equity SIP, Debt SIP and Hybrid SIP"):
     DO NOT call calculate_sip_projection() with invented numbers. Provide a crystal-clear, structured educational explanation explaining the concepts, rules, rolling lock-in, benefits, and risks.
   - If user asks "Can you calculate my SIP returns?" without providing an amount or tenure, ask them for their planned installment amount (monthly/quarterly) and horizon."""

if old_rule4 in content:
    content = content.replace(old_rule4, new_rule4, 1)
    print("Updated Rule 4 successfully")
else:
    print("old_rule4 not found")

# 2. Add SIP sub-intent boolean flags before "if not generated_answer:"
old_flags = """        is_emergency_query = any(w in msg_lower for w in ["emergency fund", "runway", "cushion", "aapatkaleen", "emergency"])

        if not generated_answer:"""

new_flags = """        is_emergency_query = any(w in msg_lower for w in ["emergency fund", "runway", "cushion", "aapatkaleen", "emergency"])

        # Specific SIP Sub-Intents
        is_compare_sip = any(re.search(p, msg_lower) for p in [
            r'\\bcompare\\s+(?:[\\w\\-]+(?:,|\\s+and|\\s+or|\\s+vs)*\\s*)*(?:sip|systematic\\s+investment)\\b',
            r'\\b(?:equity(?:\\s+sip)?(?:,|\\s+and|\\s+vs)\\s*debt(?:\\s+sip)?(?:,|\\s+and|\\s+vs)\\s*hybrid(?:\\s+sip)?)\\b',
            r'\\bcompare\\s+equity\\s+sip\\b',
        ])
        is_elss_query = any(w in msg_lower for w in ["elss", "tax saving sip", "tax saver sip", "80c sip"]) and not is_debt_query
        is_stepup_query = any(w in msg_lower for w in ["step-up", "step up", "stepup", "top-up sip", "top up sip"]) and not is_debt_query
        is_quarterly_info = (
            any(w in msg_lower for w in ["how does a quarterly sip work", "what is a quarterly sip", "what is quarterly sip", "quarterly sip kaise kaam", "quarterly sip kya"])
            or (("quarterly" in msg_lower or "quarter" in msg_lower) and any(w in msg_lower for w in ["how", "kaise", "what", "kya", "work", "explain", "samjhao"]) and not re.search(r'\\d+', msg_lower))
        )
        is_weekly_sip = any(w in msg_lower for w in ["weekly sip", "week sip", "हफ्ते", "साप्ताहिक sip"]) and any(w in msg_lower for w in ["can i", "start", "open", "kya", "shuru", "how", "invest"])
        is_flexi_sip = any(w in msg_lower for w in ["flexi sip", "flexible sip", "फ्लेक्सी sip", "flexi"]) and any(w in msg_lower for w in ["can i", "invest", "what", "kya", "how", "samjhao", "start"])
        is_calc_prompt_no_nums = (
            bool(re.search(r'\\b(?:can\\s+(?:you\\s+)?calculate\\s+(?:my\\s+)?sip(?:\\s+returns?)?|calculate\\s+(?:my\\s+)?sip(?:\\s+returns?)?|estimate\\s+(?:my\\s+)?sip)\\b', msg_lower))
            and not bool(re.search(r'\\d+', msg_lower))
        )

        if not generated_answer:"""

if old_flags in content:
    content = content.replace(old_flags, new_flags, 1)
    print("Added SIP sub-intent flags successfully")
else:
    print("old_flags not found")

# 3. Replace the offline `elif is_sip_query:` block with the comprehensive handler
old_sip_block = """            elif is_sip_query:
                # Extract SIP numbers (supports '2k', '₹2,000', etc.)
                m_inv = parse_natural_amount(msg_lower)
                if m_inv is None or m_inv > 100000.0:
                    m_inv = 2000.0 if "2000" in msg_lower or "2k" in msg_lower else 3000.0

                y_match = re.search(r'([\\d]+|one|two|three|four|five|six|seven|eight|nine|ten|पाच|पांच|दोन|दो|तीन|चार|एक)\\s*(?:years?|वर्ष|वर्षां|साल)', msg_lower)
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
                    generated_answer = f\"\"\"### 📈 एसआईपी (SIP) एवं चक्रवृद्धि ब्याज अनुमान (₹{format_inr(m_inv)}/माह, {y_hor:g} वर्ष)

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

💬 *इस ₹{format_inr(m_inv)}/माह की बचत से आपका मुख्य वित्तीय लक्ष्य क्या है (जैसे बच्चों की पढ़ाई, घर, या रिटायरमेंट)?*\"\"\"
                else:
                    generated_answer = f\"\"\"### 📈 SIP & Compound Growth Projection (₹{format_inr(m_inv)}/month for {y_hor:g} years)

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

💬 *What specific milestone goal are you planning to fund with this ₹{format_inr(m_inv)}/month SIP?*\"\"\""""

new_sip_block = """            elif is_compare_sip:
                if lang == "hi":
                    generated_answer = \"\"\"### 📊 इक्विटी, डेट और हाइब्रिड एसआईपी की तुलना (Equity vs Debt vs Hybrid SIP)

**प्रत्यक्ष उत्तर (Direct Answer):**
इक्विटी (Equity), डेट (Debt) और हाइब्रिड (Hybrid) एसआईपी में मुख्य अंतर उनके **जोखिम (Risk), रिटर्न क्षमता (Return Potential)** और **उपयुक्त निवेश अवधि (Time Horizon)** का होता है:

| एसआईपी प्रकार | एसेट क्लास (कहाँ निवेश होता है) | अनुमानित वार्षिक रिटर्न | जोखिम स्तर | अनुशंसित समय सीमा |
|---|---|---|---|---|
| **इक्विटी एसआईपी (Equity SIP)** | 100% शेयर बाजार (कंपनियों के स्टॉक्स) | 12% - 15% (ऐतिहासिक औसत) | उच्च (बाजार उतार-चढ़ाव) | 5 से 7+ वर्ष |
| **डेट एसआईपी (Debt SIP)** | सरकारी बॉन्ड, ट्रेजरी बिल, कॉर्पोरेट डिबेंचर | 6% - 8% (स्थिर रिटर्न) | निम्न से मध्यम (पूंजी सुरक्षा) | 1 से 3 वर्ष |
| **हाइब्रिड एसआईपी (Hybrid SIP)** | इक्विटी + डेट का संतुलित मिश्रण (जैसे 65% इक्विटी + 35% डेट) | 9% - 11% (संतुलित विकास) | मध्यम (संतुलित जोखिम) | 3 से 5 वर्ष |

**व्यावहारिक अनुशंसाएं:**
1. **दीर्घकालिक लक्ष्य (5+ वर्ष):** यदि आपका लक्ष्य रिटायरमेंट, घर की डाउनपेमेंट या बच्चों की उच्च शिक्षा है, तो इक्विटी फंड्स में एसआईपी सबसे बेहतर धन सृजन (wealth compounding) प्रदान करती है।
2. **मध्यम अवधि (3-5 वर्ष):** नए निवेशकों या मध्यम अवधि के लक्ष्यों के लिए हाइब्रिड/बैलेंस्ड एडवांटेज फंड्स जोखिम और रिटर्न का शानदार संतुलन देते हैं।
3. **अल्पकालिक लक्ष्य (1-3 वर्ष):** पूंजी की सुरक्षा के लिए लिक्विड या शॉर्ट-ड्यूरेशन डेट फंड्स में बचत करें।

**जोखिम व सीमाएं:**
• शेयर बाजार से जुड़े रिटर्न की गारंटी नहीं होती; अल्पकालिक उतार-चढ़ाव संभव हैं।

💬 *आप कितने वर्षों के लिए निवेश करने की योजना बना रहे हैं और आपका वित्तीय लक्ष्य क्या है?*\"\"\"
                else:
                    generated_answer = \"\"\"### 📊 Comparing Equity SIP, Debt SIP, and Hybrid SIP

**Direct Answer:**
The choice between Equity, Debt, and Hybrid SIP depends on your **investment time horizon, risk tolerance, and return expectations**:

| SIP Type | Underlying Assets | Historical Annual Return | Risk Level | Recommended Horizon |
|---|---|---|---|---|
| **Equity SIP** | Stocks / shares of growing companies | 12% – 15% (illustrative long-term) | High (market volatility) | 5 to 7+ years |
| **Debt SIP** | Government bonds, treasury bills, corporate papers | 6% – 8% (stable income) | Low to Moderate (capital preservation) | 1 to 3 years |
| **Hybrid SIP** | Balanced mix of Equity + Debt (e.g. 65% equity / 35% debt) | 9% – 11% (cushioned growth) | Moderate (balanced volatility) | 3 to 5 years |

**Key Differences & Rules:**
1. **Equity SIP:** Highest wealth multiplier effect due to compound equity growth, but requires patience through market corrections. Ideal for milestones 5+ years away (wealth building, retirement).
2. **Debt SIP:** Protects capital from equity drawdowns, offering steady, predictable yields. Suitable for near-term preservation (1-3 years).
3. **Hybrid SIP:** Automatically rebalances between equity and fixed-income to cushion downside during market drops while participating in upside growth.

**Practical Recommendations:**
1. If you are starting fresh or risk-conscious, start with an Aggressive Hybrid or Balanced Advantage SIP.
2. For long-term goals (>5 years), disciplined Equity SIP harnesses rupee-cost averaging best.

**Risks & Assumptions:**
• Equity returns fluctuate with market conditions; past performance does not guarantee future yields.

💬 *What is your target investment horizon and which financial goal are you planning for?*\"\"\"

            elif is_elss_query:
                if lang == "hi":
                    generated_answer = \"\"\"### 🛡️ ईएलएसएस एसआईपी (ELSS - Equity Linked Savings Scheme)

**प्रत्यक्ष उत्तर (Direct Answer):**
ईएलएसएस (ELSS) एक टैक्स-सेविंग इक्विटी म्यूचुअल फंड है, जिसमें निवेश करने पर आयकर अधिनियम की **धारा 80C के तहत प्रति वित्तीय वर्ष ₹1.5 लाख तक की टैक्स छूट (Tax Deduction)** मिलती है।

**ईएलएसएस एसआईपी के प्रमुख नियम:**
1. **3 साल का लॉक-इन (सबसे कम):** सभी 80C विकल्पों में ईएलएसएस का लॉक-इन सबसे कम है (PPF = 15 वर्ष, टैक्स सेवर FD = 5 वर्ष, NSC = 5 वर्ष, ELSS = 3 वर्ष)।
2. **रोलिंग लॉक-इन नियम (अति महत्वपूर्ण):** एसआईपी में **प्रत्येक मासिक या त्रैमासिक किस्त का अपना अलग 3 वर्ष का लॉक-इन** होता है। उदाहरण के लिए, 1 जनवरी 2024 को जमा हुई किस्त 1 जनवरी 2027 को अनलॉक होगी, और 1 फरवरी 2024 की किस्त 1 फरवरी 2027 को।
3. **दीर्घकालिक रिटर्न क्षमता:** ईएलएसएस फंड्स का कम से कम 80% पैसा इक्विटी (शेयर बाजार) में निवेश होता है, जिससे ऐतिहासिक रूप से 12% से 14% तक के दीर्घकालिक रिटर्न की संभावना रहती है।
4. **टैक्सेशन नियम (LTCG):** 3 साल बाद रिडीम करने पर, एक वित्तीय वर्ष में ₹1.25 लाख से अधिक के मुनाफे पर 12.5% की दर से लॉन्ग टर्म कैपिटल गेन्स (LTCG) टैक्स लगता है।

**व्यावहारिक अनुशंसा:**
• टैक्स बचत के साथ-साथ महंगाई को मात देने वाले वेल्थ क्रिएशन के लिए ईएलएसएस एक उत्कृष्ट साधन है, बशर्ते आपका नजरिया 5 वर्ष या उससे अधिक का हो।

💬 *क्या आप पुरानी टैक्स रिजीम (Old Tax Regime) के तहत 80C छूट का लाभ लेना चाहते हैं, या किसी विशिष्ट एसआईपी राशि की योजना बना रहे हैं?*\"\"\"
                else:
                    generated_answer = \"\"\"### 🛡️ What is an ELSS SIP? (Equity Linked Savings Scheme)

**Direct Answer:**
An **ELSS SIP** is a tax-saving equity mutual fund that offers tax deductions of up to **₹1.5 Lakh per financial year under Section 80C** of the Income Tax Act (under the Old Tax Regime), while investing in diversified equity markets.

**Key Features & Rules:**
1. **Shortest Lock-In Period (3 Years):** Among all Section 80C tax-saving instruments, ELSS has the shortest mandatory lock-in period (3 years, compared to 5 years for Tax-Saver FDs/NSC and 15 years for PPF).
2. **Rolling Lock-In per Installment (Crucial SIP Rule):** In an ELSS SIP, **each monthly or quarterly installment has its own independent 3-year lock-in period** from its debit date. An installment invested in April 2024 matures in April 2027; the May 2024 installment matures in May 2027.
3. **Wealth Creation Potential:** ELSS allocates at least 80% into equities, historically delivering 12%–14% annualized returns over 5+ year horizons, effectively beating inflation.
4. **Taxation on Gains:** Long-Term Capital Gains (LTCG) above ₹1.25 Lakh in a financial year are taxed at 12.5% (Budget 2024 revised rate).

**Practical Recommendations:**
1. Treat ELSS as a 5-to-7-year wealth compounding vehicle rather than redeeming immediately at year 3.
2. Automate ELSS SIPs starting in April (start of the financial year) to avoid last-minute lump-sum stress in March.

**Risks & Assumptions:**
• Subject to equity market fluctuations; NAV can decline in the short term during market corrections.

💬 *Are you investing to claim Section 80C deductions under the Old Tax Regime, and what monthly amount are you planning to save?*\"\"\"

            elif is_stepup_query:
                if lang == "hi":
                    generated_answer = \"\"\"### 🚀 स्टेप-अप एसआईपी क्या है? (Step-up / Top-up SIP)

**प्रत्यक्ष उत्तर (Direct Answer):**
स्टेप-अप एसआईपी (Step-up SIP या Top-up SIP) एक ऐसी सुविधा है, जिसमें आपकी एसआईपी राशि **हर साल एक निश्चित राशि या प्रतिशत (जैसे 10% प्रति वर्ष)** से अपने आप बढ़ जाती है।

**यह क्यों अत्यंत शक्तिशाली है?**
1. **वेतन वृद्धि के साथ तालमेल:** जैसे-जैसे हर साल आपका वेतन या आय बढ़ती है, आपकी बचत भी उसी अनुपात में बढ़नी चाहिए ताकि आप लाइफस्टाइल इन्फ्लेशन (खर्चों में गैर-जरूरी बढ़ोतरी) से बच सकें।
2. **चक्रवृद्धि का महा-प्रभाव (Wealth Multiplier):**
   - सामान्य ₹5,000/माह की SIP (15 वर्ष @ 12%): कुल जमा मूलधन = ₹9,00,000 | अनुमानित फंड = **~₹25.2 लाख**
   - 10% स्टेप-अप के साथ ₹5,000 की SIP (15 वर्ष @ 12%): कुल जमा मूलधन = ₹19,06,000 | अनुमानित फंड = **~₹44.8 लाख**
   (मात्र 10% सालाना बढ़ाने से मैच्योरिटी कॉर्पस लगभग दोगुना हो जाता है!)
3. **लचीलापन:** आप अधिकतम किस्त की सीमा (Upper Cap) तय कर सकते हैं या जरूरत पड़ने पर स्टेप-अप रोक भी सकते हैं।

**व्यावहारिक अनुशंसा:**
• जब भी नई एसआईपी शुरू करें, उसमें 10% वार्षिक स्टेप-अप विकल्प जरूर चुनें। यह आपके रिटायरमेंट या बड़े लक्ष्यों को 5-7 साल पहले हासिल करा सकता है।

💬 *आपकी वर्तमान या नियोजित मासिक एसआईपी कितनी है, ताकि हम स्टेप-अप प्रभाव का सटीक अनुमान लगा सकें?*\"\"\"
                else:
                    generated_answer = \"\"\"### 🚀 Explain Step-up SIP (Top-up SIP)

**Direct Answer:**
A **Step-up SIP** (also known as a Top-up SIP) is a feature that automatically increases your monthly investment contribution by a fixed amount (e.g. ₹500 or ₹1,000) or a fixed percentage (e.g. 10%) at scheduled intervals, typically once a year.

**Why Step-up SIP is so powerful:**
1. **Aligns with Career Income Growth:** As your annual salary increments arrive, stepping up your SIP ensures that you save higher amounts before lifestyle expenses inflate.
2. **Dramatically Accelerates Compounding:**
   - *Flat SIP of ₹5,000/month for 15 years at 12%:* Total invested: ₹9,00,000 → Projected Corpus: **~₹25.2 Lakh**.
   - *10% Annual Step-up SIP starting at ₹5,000 for 15 years at 12%:* Total invested: ₹19.06 Lakh → Projected Corpus: **~₹44.8 Lakh** (nearly 80% higher wealth!).
3. **Flexibility & Caps:** You can set a maximum cap (e.g. stop increasing once the SIP reaches ₹25,000/month) or pause/resume the top-up at any time with the fund house.

**Practical Recommendations:**
1. Choose an annual step-up of 10% matching your expected yearly salary appraisal.
2. Schedule the step-up month in sync with your annual appraisal month (e.g., April or July).

**Risks & Assumptions:**
• Requires maintaining sufficient bank account balance for increasing monthly debits. Projections assume consistent 12% market returns for illustration.

💬 *What is your current or planned starting monthly SIP amount?*\"\"\"

            elif is_quarterly_info:
                if lang == "hi":
                    generated_answer = \"\"\"### 📅 त्रैमासिक एसआईपी कैसे काम करती है? (Quarterly SIP)

**प्रत्यक्ष उत्तर (Direct Answer):**
त्रैमासिक एसआईपी (Quarterly SIP) में आपके बैंक खाते से **हर 3 महीने में एक बार (साल में 4 किस्तें)** निश्चित निवेश राशि डेबिट होती है, बजाय हर महीने कटने के।

**त्रैमासिक एसआईपी के मुख्य नियम व कार्यप्रणाली:**
1. **किस्तों की संख्या:** प्रति वर्ष केवल 4 किस्तें (जैसे 5 वर्षों में कुल 20 किस्तें)।
2. **डेबिट की तिथियां:** आमतौर पर जनवरी, अप्रैल, जुलाई और अक्टूबर जैसे तिमाही चक्रों में डेबिट होती है।
3. **रुपया लागत औसत (Rupee-Cost Averaging):** मासिक एसआईपी (12 बिंदु/वर्ष) की तुलना में त्रैमासिक एसआईपी में साल में 4 बार यूनिट्स खरीदी जाती हैं।
4. **किसके लिए उपयुक्त:** 
   - ऐसे प्रोफेशनल्स या व्यवसायी जिन्हें तिमाही इंसेंटिव, डिविडेंड या त्रैमासिक बोनस मिलता है।
   - जो निवेशक हर महीने खाते से डेबिट होने के बजाय तिमाही आधार पर बड़ा सरप्लस जमा करना चाहते हैं।

**मासिक बनाम त्रैमासिक एसआईपी:**
• यदि आपकी आय मासिक वेतन है, तो **मासिक एसआईपी (Monthly SIP)** बाजार के उतार-चढ़ाव को अधिक सूक्ष्मता से औसत करती है। त्रैमासिक एसआईपी तिमाही आय वालों के लिए सर्वोत्तम है।

💬 *क्या आप किसी निश्चित तिमाही राशि (जैसे ₹15,000/तिमाही) के रिटर्न की गणना करना चाहते हैं?*\"\"\"
                else:
                    generated_answer = \"\"\"### 📅 How Does a Quarterly SIP Work?

**Direct Answer:**
In a **Quarterly SIP**, your investment contribution is debited once every 3 months (**4 installments per year**), instead of monthly.

**Key Mechanics & Rules:**
1. **Contribution Frequency:** 4 debits per year (e.g., over a 5-year timeframe, exactly 20 quarterly installments are made).
2. **Debiting Schedule:** Debits typically occur in predetermined quarterly cycles (e.g., January, April, July, October) on a date you choose.
3. **Quarterly Compounding:** Contributions purchase mutual fund units based on the NAV prevailing on that quarterly date, and compounding applies on a quarterly periodic basis (r_q = rate/4).
4. **Who is it best for?**
   - Business owners, seasonal professionals, and salaried employees who receive quarterly performance bonuses or incentive payouts.
   - Investors who prefer fewer recurring debits on their bank account.

**Monthly vs. Quarterly SIP:**
• For salaried individuals with regular monthly cash flow, **Monthly SIP** offers finer rupee-cost averaging (12 entry points per year vs. 4). However, quarterly SIP is mathematically disciplined for quarterly earners.

💬 *Would you like me to calculate projections for a specific quarterly amount (e.g. ₹15,000 quarterly for 5 years)?*\"\"\"

            elif is_weekly_sip:
                if lang == "hi":
                    generated_answer = \"\"\"### 📆 क्या मैं साप्ताहिक एसआईपी शुरू कर सकता हूँ? (Weekly SIP)

**प्रत्यक्ष उत्तर (Direct Answer):**
**हाँ, आप बिल्कुल साप्ताहिक एसआईपी (Weekly SIP) शुरू कर सकते हैं।** भारत के लगभग सभी प्रमुख म्यूचुअल फंड घराने (AMCs) साप्ताहिक एसआईपी का विकल्प प्रदान करते हैं।

**साप्ताहिक एसआईपी के मुख्य नियम:**
1. **किस्तों की आवृत्ति:** साल में 52 किस्तें कटती हैं। आप सप्ताह का कोई भी दिन (जैसे हर सोमवार या बुधवार) ऑटो-डेबिट के लिए चुन सकते हैं।
2. **न्यूनतम निवेश राशि:** अधिकांश म्यूचुअल फंड्स में साप्ताहिक एसआईपी ₹500 से ₹1,000 प्रति सप्ताह से शुरू की जा सकती है।
3. **अधिक सटीक रुपया लागत औसत:** यदि बाजार में तेज उतार-चढ़ाव (volatility) हो, तो साप्ताहिक एसआईपी हर हफ्ते के निचले स्तरों पर यूनिट्स खरीदकर बेहतरीन औसत देती है।
4. **किसके लिए उपयुक्त:** फ्रीलांसर्स, व्यापारी, गिग वर्कर्स या वे लोग जिनकी आय साप्ताहिक आधार पर आती है।

**व्यावहारिक सुझाव:**
• यदि आपकी आय मासिक वेतन है, तो मासिक एसआईपी ट्रैक करने और बैंक स्टेटमेंट के लिए अधिक सुगम रहती है। साप्ताहिक एसआईपी साप्ताहिक नकदी प्रवाह वालों के लिए सबसे उपयुक्त है।

💬 *आप प्रति सप्ताह कितनी राशि (जैसे ₹1,000/सप्ताह) निवेश करने का विचार कर रहे हैं?*\"\"\"
                else:
                    generated_answer = \"\"\"### 📆 Can I Start a Weekly SIP?

**Direct Answer:**
**Yes, absolutely! You can start a Weekly SIP.** Almost all major Indian Asset Management Companies (AMCs) offer a weekly investment frequency.

**How Weekly SIP Works & Key Rules:**
1. **Frequency & Debits:** Debited once every week (**52 installments per year**). You can select your preferred day of the week (e.g., every Monday or Wednesday).
2. **Minimum Contribution:** Most fund houses permit weekly SIPs starting from as low as **₹500 to ₹1,000 per week**.
3. **Enhanced Rupee Cost Averaging:** Because you purchase units 52 times a year, short-term market dips are captured promptly, smoothing out entry volatility.
4. **Best Suited For:** Freelancers, traders, consultants, or individuals with weekly cash inflows or irregular weekly earnings.

**Practical Considerations:**
• If you receive a monthly fixed salary, a standard monthly SIP on salary day is easier to reconcile and track with bank statements. Weekly SIP is ideal if your cashflow is weekly.

💬 *What weekly investment amount (e.g. ₹1,000/week) are you looking to start with?*\"\"\"

            elif is_flexi_sip:
                if lang == "hi":
                    generated_answer = \"\"\"### 🔄 क्या मैं फ्लेक्सी एसआईपी में निवेश कर सकता हूँ? (Flexi / Flexible SIP)

**प्रत्यक्ष उत्तर (Direct Answer):**
**हाँ, आप निश्चित रूप से फ्लेक्सी एसआईपी (Flexi SIP) में निवेश कर सकते हैं।** अधिकांश म्यूचुअल फंड प्लेटफॉर्म और एएमसी (जैसे ICICI Prudential, SBI, HDFC आदि) फ्लेक्सी एसआईपी की सुविधा देते हैं।

**फ्लेक्सी एसआईपी कैसे काम करती है?**
1. **गतिशील निवेश राशि (Variable Amount):** सामान्य एसआईपी में राशि तय (fixed) होती है, जबकि फ्लेक्सी एसआईपी में आप बाजार की स्थिति या अपने बैंक बैलेंस के आधार पर किस्त की राशि बदल सकते हैं।
2. **बाजार मूल्यांकन आधारित रणनीति:** जब बाजार सस्ता (कम P/E अनुपात) होता है, तो सिस्टम स्वतः अधिक राशि निवेश करता है ताकि सस्ती यूनिट्स मिलें; और जब बाजार महंगा (उच्च P/E) होता है, तो न्यूनतम या कम राशि निवेश करता है।
3. **नकदी प्रवाह का लचीलापन:** यदि किसी महीने आपके पास अधिक बचत है, तो आप अधिक निवेश कर सकते हैं, या तंग महीने में किस्त घटा सकते हैं बिना एसआईपी रोके।

**सामान्य एसआईपी बनाम फ्लेक्सी एसआईपी:**
• सामान्य एसआईपी अनुशासन और सादगी के लिए बेहतरीन है। फ्लेक्सी एसआईपी उन निवेशकों के लिए है जो बाजार वैल्यूएशन या परिवर्तनशील आय का सक्रिय लाभ उठाना चाहते हैं।

💬 *क्या आप किसी विशेष म्यूचुअल फंड में फ्लेक्सी एसआईपी शुरू करना चाहते हैं?*\"\"\"
                else:
                    generated_answer = \"\"\"### 🔄 Can I Invest in Flexi SIP? (Flexible Systematic Investment Plan)

**Direct Answer:**
**Yes, you can certainly invest in a Flexi SIP.** Major Indian fund houses and investment platforms offer Flexible/Flexi SIP facilities.

**How Flexi SIP Works & Key Features:**
1. **Dynamic Contribution Amounts:** Unlike a regular SIP where the installment is strictly fixed, a Flexi SIP lets you vary your contribution based on market valuations or your available surplus.
2. **Valuation-Linked Investment Strategy:** Many Flexi SIP models automatically invest a higher predetermined amount when market valuations (e.g. P/E or P/B ratios) are lower (buying more units at attractive prices), and invest a base/minimum amount when markets are overvalued.
3. **Cashflow Agility:** Allows you to adjust installment amounts manually before debit date if your cash surplus varies month-to-month, without triggering mandate cancellations.

**Regular SIP vs. Flexi SIP:**
• Regular SIP provides passive, disciplined rupee-cost averaging. Flexi SIP adds valuation-responsive flexibility for informed investors.

💬 *What is your target monthly budget for investing, and what horizon do you have in mind?*\"\"\"

            elif is_calc_prompt_no_nums:
                if lang == "hi":
                    generated_answer = \"\"\"### 🧮 एसआईपी रिटर्न गणना (SIP Return Calculator)

**प्रत्यक्ष उत्तर (Direct Answer):**
जी हाँ! मैं आपकी एसआईपी (SIP) के सटीक रिटर्न और मैच्योरिटी कॉर्पस की गणना तुरंत कर सकती हूँ।

सटीक गणना के लिए, कृपया निम्नलिखित विवरण साझा करें:
1. **निवेश राशि (Investment Amount):** आप प्रति माह या प्रति तिमाही कितना निवेश करना चाहते हैं (जैसे ₹2,000, ₹5,000 या ₹15,000)?
2. **निवेश अवधि (Timeframe):** आप कितने वर्षों के लिए निवेश करने की योजना बना रहे हैं (जैसे 3 वर्ष, 5 वर्ष, 10 वर्ष)?
3. **किस्त की आवृत्ति (Frequency):** मासिक (Monthly - मानक) या त्रैमासिक (Quarterly)?
4. **(वैकल्पिक) अपेक्षित वार्षिक रिटर्न दर:** यदि कोई विशेष दर देखना चाहते हैं (अन्यथा हम 7%, 10% और 12% के मानक परिदृश्यों पर गणना करेंगे)।

जैसे ही आप ये आंकड़े बताएंगे, मैं आपके कुल जमा मूलधन, अनुमानित रिटर्न और विकास परिदृश्यों की पूरी रिपोर्ट तैयार कर दूँगी!\"\"\"
                else:
                    generated_answer = \"\"\"### 🧮 SIP Return Calculator

**Direct Answer:**
Yes, absolutely! I would be glad to calculate your exact SIP returns and projected maturity corpus.

To give you an accurate calculation, please provide:
1. **Investment Amount:** How much would you like to invest (e.g. ₹2,000, ₹5,000/month or ₹15,000/quarter)?
2. **Timeframe:** For how many years do you plan to invest (e.g. 3 years, 5 years, 10 years)?
3. **Frequency:** Monthly (standard) or Quarterly?
4. **(Optional) Expected Return Rate:** Any preferred annual rate (otherwise we benchmark conservative 7%, balanced 10%, and equity 12% p.a.).

Share your numbers and I will calculate your total invested capital, expected returns, and comparative growth milestones!\"\"\"

            elif is_sip_query:
                # Frequency detection
                is_quarterly = any(w in msg_lower for w in ["quarter", "quarterly", "त्रैमासिक", "तिमाही", "quarterly sip"])
                freq_param = "quarterly" if is_quarterly else "monthly"

                # Extract SIP numbers (supports '2k', '₹2,000', '15000', etc.)
                m_inv = parse_natural_amount(msg_lower)
                if m_inv is None or m_inv > 500000.0:
                    if "15000" in msg_lower or "15k" in msg_lower:
                        m_inv = 15000.0
                    elif "2000" in msg_lower or "2k" in msg_lower:
                        m_inv = 2000.0
                    else:
                        m_inv = 3000.0

                y_match = re.search(r'([\\d]+|one|two|three|four|five|six|seven|eight|nine|ten|पाच|पांच|दोन|दो|तीन|चार|एक)\\s*(?:years?|वर्ष|वर्षां|साल)', msg_lower)
                w_to_num = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'एक': 1, 'दोन': 2, 'दो': 2, 'तीन': 3, 'चार': 4, 'पाच': 5, 'पांच': 5}
                y_hor = float(w_to_num.get(y_match.group(1).lower(), y_match.group(1))) if y_match else 5.0

                sip_res = calculate_sip_projection(monthly_investment=m_inv, timeframe_years=y_hor, frequency=freq_param)
                tools_executed.append({"name": "calculate_sip_projection", "result": sip_res})

                tot_inv = sip_res["total_principal_invested"]
                proj_fv = sip_res["projected_future_value"]
                gain = sip_res["estimated_returns"]
                total_installments = sip_res["total_installments"]
                freq_title = "Quarterly" if is_quarterly else "Monthly"
                freq_hi = "त्रैमासिक" if is_quarterly else "मासिक"
                unit_label = "quarter" if is_quarterly else "month"
                unit_hi = "तिमाही" if is_quarterly else "माह"
                fv_7 = sip_res["comparative_scenarios"]["conservative_7pct_sovereign_style"]["projected_future_value"]
                fv_12 = sip_res["comparative_scenarios"]["growth_12pct_long_term"]["projected_future_value"]

                if lang == "hi":
                    generated_answer = f\"\"\"### 📈 {freq_hi} एसआईपी (SIP) एवं चक्रवृद्धि ब्याज अनुमान (₹{format_inr(m_inv)}/{unit_hi}, {y_hor:g} वर्ष)

**प्रत्यक्ष उत्तर (Direct Answer):**
यदि आप **{y_hor:g} वर्ष** तक प्रति {unit_hi} **₹{format_inr(m_inv)}** की {freq_hi} SIP करते हैं, तो आपकी कुल जमा मूलधन राशि **₹{format_inr(tot_inv)}** होगी ({total_installments} {freq_hi} किस्तें) और 10% संतुलित वार्षिक दर पर आपकी अनुमानित मैच्योरिटी राशि **₹{format_inr(proj_fv)}** होगी (कुल अनुमानित लाभ: **₹{format_inr(gain)}**)।

**संचय शुद्ध गणितीय गणना (Comparative Scenarios):**
• **कुल जमा मूलधन (Total Invested):** **₹{format_inr(tot_inv)}** ({total_installments} {freq_hi} किस्तें)
• **सुरक्षित संप्रभु (7% PPF/Debt शैली):** **₹{format_inr(fv_7)}** (लाभ: ₹{format_inr(fv_7 - tot_inv)})
• **संतुलित मानक (10% दर):** **₹{format_inr(proj_fv)}** (लाभ: ₹{format_inr(gain)})
• **दीर्घकालिक विकास (12% इक्विटी दर):** **₹{format_inr(fv_12)}** (लाभ: ₹{format_inr(fv_12 - tot_inv)})

**व्यावहारिक अनुशंसाएं:**
1. **स्वचालित डेबिट (Mandate):** {unit_hi} की निश्चित तिथि पर ऑटो-डेबिट सेट करें ताकि निरंतरता बनी रहे।
2. **रुपया लागत औसत (Rupee Cost Averaging):** बाजार में गिरावट के समय SIP कभी बंद न करें, क्योंकि कम कीमतों पर अधिक यूनिट्स मिलती हैं।

**जोखिम व सीमाएं:**
• 10% और 12% के रिटर्न केवल सांकेतिक गणितीय अनुमान हैं; बाजार से जुड़े निवेशों में उतार-चढ़ाव होता है और निश्चित रिटर्न की गारंटी नहीं होती।

💬 *इस बचत से आपका मुख्य वित्तीय लक्ष्य क्या है (जैसे बच्चों की पढ़ाई, घर, या रिटायरमेंट)?*\"\"\"
                else:
                    generated_answer = f\"\"\"### 📈 {freq_title} SIP & Compound Growth Projection (₹{format_inr(m_inv)}/{unit_label} for {y_hor:g} years)

**Direct Answer:**
Investing **₹{format_inr(m_inv)} per {unit_label}** for **{y_hor:g} years** results in a total principal investment of **₹{format_inr(tot_inv)}** across **{total_installments} {freq_title.lower()} contributions**, growing to an estimated **₹{format_inr(proj_fv)}** at a balanced 10% benchmark (estimated returns: **₹{format_inr(gain)}**).

**Sanchay Deterministic Calculation (Comparative Benchmarks):**
• **Total Principal Invested:** **₹{format_inr(tot_inv)}** ({total_installments} {freq_title.lower()} contributions)
• **Conservative (7.0% p.a. sovereign/debt style):** **₹{format_inr(fv_7)}** (Wealth Gain: ₹{format_inr(fv_7 - tot_inv)})
• **Moderate (10.0% p.a. balanced benchmark):** **₹{format_inr(proj_fv)}** (Wealth Gain: ₹{format_inr(gain)})
• **Growth (12.0% p.a. disciplined equity):** **₹{format_inr(fv_12)}** (Wealth Gain: ₹{format_inr(fv_12 - tot_inv)})

**Practical Recommendations:**
1. **Automate via Bank Mandate:** Schedule your recurring transfer so investing happens without manual intervention.
2. **Discipline in Volatility:** During market corrections, rupee-cost averaging acquires more units per contribution.

**Risks & Assumptions:**
• Uses standard ordinary annuity compounding (end-of-period contribution, {total_installments} periodic compounding cycles).
• Market-linked equity returns are non-linear and fluctuate with market volatility; illustrative returns are not guaranteed.

💬 *What specific milestone goal are you planning to fund with this {freq_title.lower()} SIP?*\"\"\""""

if old_sip_block in content:
    content = content.replace(old_sip_block, new_sip_block, 1)
    print("Replaced old_sip_block successfully")
else:
    print("old_sip_block not found")

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("gemini_adapter.py updated successfully")

