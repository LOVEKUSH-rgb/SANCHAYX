        # -------------------------------------------------------------
        # 4. Deterministic Tool-Grounded Fallback Engine
        # -------------------------------------------------------------
        query_income = extract_income_amount(message)
        if query_income is None and context and context.get("history"):
            for h in reversed(context.get("history")):
                ht = h.get("text", "")
                h_inc = extract_income_amount(ht)
                if h_inc:
                    query_income = h_inc
                    break
        if query_income is None and monthly_income_val is not None:
            query_income = monthly_income_val

        target_amount = extract_target_amount(message)

        if not generated_answer:
            # Topic 0B: Numerical Compound Interest Calculation
            is_numerical_ci = (
                any(re.search(p, msg_lower, re.IGNORECASE) for p in [
                    r'calculate\s+(?:the\s+)?compound\s+interest',
                    r'compound\s+interest\s+on\s+(?:₹|rs\.?|inr)?\s*[\d,kK]+',
                    r'चक्रीवृद्धि\s*ब्याज\s*(?:निकाल|कितना|कैलकुलेट)',
                    r'चक्रवाढ\s*व्याज\s*(?:काढा|किती)'
                ]) or (
                    any(w in msg_lower for w in ["compound interest", "compounding", "चक्रवृद्धि", "चक्रवाढ", "চক্রবৃদ্ধি", "చక్రవడ్డీ"])
                    and any(w in msg_lower for w in [" on ", " par ", " at ", " @ ", "%", "rate", "दर", "साल", "वर्ष", "years"])
                    and not any(w in msg_lower for w in ["what is", "meaning", "concept", "explain", "kya hai", "kay aahe", "samjhao"])
                )
            )

            # Topic 0: Conceptual Compounding Inquiry (Zero-invented-number educational explanation)
            is_conceptual_compounding = any(re.search(p, msg_lower, re.IGNORECASE) for p in [
                r'(?:what\s+is|explain|concept\s+of|meaning\s+of|kya\s+hai|kay\s+aahe|क्या\s+है|काय\s+आहे|म्हणजे\s+काय|কী|কি|ఏమిటి)\s+(?:an?\s+)?(?:compounding|compound\s+interest|chakravriddhi|चक्रवृद्धि|चक्रवाढ|चक्रवृद्धि\s*ब्याज|चक्रवाढ\s*व्याज|চক্রবৃদ্ধি|చక్రవడ్డీ)',
                r'(?:compounding|compound\s+interest|chakravriddhi|चक्रवृद्धि\s*ब्याज|चक्रवाढ\s*व्याज|चक्रवृद्धि|चक्रवाढ|চক্রবৃদ্ধি(?:\s*সুদ)?|చక్రవడ్డీ)\s*(?:అంటే\s*)?(?:kya\s+hai|kay\s+aahe|क्या\s+है|काय\s+आहे|म्हणजे\s+काय|কী|কি|ఏమిటి|meaning|explain|samjhao|batao|सांगा|समझाओ|\?)',
                r'^(?:what\s+is\s+)?(?:compound\s+interest|compounding|चक्रवृद्धि\s*ब्याज|चक्रवाढ\s*व्याज|চক্রবৃদ্ধি(?:\s*সুদ)?|చక్రవడ్డీ)[\?\.\s]*$',
                r'how\s+(?:does\s+)?(?:compound\s+interest|compounding|interest\s+on\s+interest)\s+work',
                r'power\s+of\s+compounding',
                r'চক্রবৃদ্ধি',
                r'చక్రవడ్డీ'
            ]) and not is_numerical_ci and not any(w in msg_lower for w in ["invest", "sip", "per month", "/month", "/mo", "दरमहा", "प्रति माह", "गुंतव", "निवेश", "10%"])

            # Topic 1: International Travel & Vacation Budget (USA, America, Europe, etc.)
            is_travel_query = any(re.search(p, msg_lower, re.IGNORECASE) for p in [
                r'\b(?:go\s+to|trip\s+to|travel\s+to|visit)\s+(?:the\s+)?(?:usa|us|america|europe|uk|london|dubai|thailand|singapore|bali|japan|canada|australia|goa|manali|kashmir|kerala)\b',
                r'\b(?:usa|us|america|europe|uk|london|dubai|thailand|singapore|bali|japan|canada|australia|trip|travel|vacation|tour|holiday|विदेश|यात्रा|घूमने)\s*(?:ke\s+liye|sathi|jonno|kosam)?\s*(?:budget|kharcha|paisa|paise|kitne|cost|expenses?|खर्च|बजट|पैसे)\b',
                r'\b(?:how\s+much\s+(?:money|cash|budget)\s+(?:should|do)\s+i\s+(?:need|keep|save|have))\s+(?:for\s+)?(?:the\s+)?(?:usa|us|america|europe|trip|travel|vacation|tour)\b',
                r'\b(?:i\s+want\s+to\s+go\s+to|planning\s+(?:a\s+)?trip\s+to|planning\s+to\s+travel\s+to)\b',
                r'\b(?:america|usa)\s+jane\s+ke\s+liye\b',
                r'\b(?:kitne\s+paise\s+chahiye|kitna\s+kharcha|budget\s+kya\s+hoga)\b'
            ])

            # Topic 2: Milestone Goal & Affordability (e.g. Bike, Laptop, Car, Scooter, Affordability)
            is_goal_query = any(w in msg_lower for w in [
                "bike", "laptop", "car", "scooter", "motorcycle", "phone", "mobile", "afford", "kharid", "buy", "purchase", "target", "milestone", "take 2 years", "take 3 years", "extend",
                "बाइक", "बाईक", "स्कूटर", "लॅपटॉप", "लैपटॉप", "गाड़ी", "कार", "खरीद", "घेऊ", "घ्यायची", "किनते", "కొన", "लक्ष्य", "उद्दिष्ट"
            ]) and not is_travel_query

            # Topic 3: Budget Planning & Income Management (50/30/20 Rule)
            is_budget_query = (
                any(re.search(p, msg_lower, re.IGNORECASE) for p in [
                    r'\b(?:how\s+(?:do|can|should)\s+i\s+manage(?:\s+my\s+(?:money|salary|income))?|manage\s+my\s+(?:money|salary|income|finances?)|help\s+me\s+manage)\b',
                    r'\b(?:how\s+do\s+i\s+manage|how\s+to\s+manage|paise\s+kaise\s+manage\s+kare)\b',
                    r'\b(?:earn|salary|income|kama(?:ta|ti)?)\s*[\d,kK]+\b'
                ]) or (
                    query_income is not None and any(w in msg_lower for w in ["manage", "budget", "save", "surplus", "पगार", "वेतन", "बचत"])
                )
            )

            # Topic 4: SIP Numerical Simulation ("invest ₹3,000 for 5 years", "what if i save 2k monthly", "sip projection")
            is_sip_query = any(w in msg_lower for w in [
                "sip", "invest", "rupee cost", "एसआयपी", "एसआईपी", "गुंतव", "गुंतवणूक", "दरमहा", "निवेश", "जमा"
            ]) or bool(re.search(r'\b(?:what\s+if\s+i\s+(?:save|invest)|save\s+[\d,kK]+\s*(?:monthly|per\s*month|\/month|\/mo))\b', msg_lower))

            # Topic 5: Remaining Balance / Money Left / Surplus
            is_balance_query = any(w in msg_lower for w in ["money do i have left", "money left", "balance", "surplus", "how much is left", "kitne paise bache", "bachat"])

            # Topic 6: Spending Analysis / Overspending
            is_spending_query = any(w in msg_lower for w in ["spending too much", "overspending", "spending more", "where am i spending", "kharch", "50/30/20", "budget rule"])

            # Topic 7: Emergency Fund
            is_emergency_query = any(w in msg_lower for w in ["emergency fund", "runway", "cushion", "aapatkaleen", "emergency"])

            if is_numerical_ci:
                # Deterministic Lump-Sum Compound Interest Calculation
                ci_principal = parse_natural_amount(msg_lower) or 10000.0
                r_match = re.search(r'([\d]+(?:\.[\d]+)?)\s*%', msg_lower)
                ci_rate = float(r_match.group(1)) if r_match else 7.1
                y_match = re.search(r'([\d]+|one|two|three|four|five|six|seven|eight|nine|ten|पाच|पांच|दोन|दो|तीन|चार|एक)\s*(?:years?|वर्ष|वर्षां|साल)', msg_lower)
                w_to_num = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'एक': 1, 'दोन': 2, 'दो': 2, 'तीन': 3, 'चार': 4, 'पाच': 5, 'पांच': 5}
                ci_years = float(w_to_num.get(y_match.group(1).lower(), y_match.group(1))) if y_match else 3.0

                ci_res = calculate_compound_interest(principal=ci_principal, rate_pct=ci_rate, time_years=ci_years)
                tools_executed.append({"name": "calculate_compound_interest", "result": ci_res})

                ci_interest = ci_res["total_interest_earned"]
                ci_maturity = ci_res["maturity_amount"]

                if lang == "hi":
                    generated_answer = f"""### 📈 चक्रवृद्धि ब्याज गणना (Compound Interest Calculation)

**संचय शुद्ध गणितीय परिणाम (Lump-Sum Compounding):**
• **मूलधन जमा (Principal):** ₹{format_inr(ci_principal)}
• **वार्षिक ब्याज दर (Annual Rate):** {ci_rate:g}% प्रति वर्ष (वार्षिक चक्रवृद्धित)
• **समय अवधि (Tenure):** {ci_years:g} वर्ष
• **कुल अर्जित चक्रवृद्धि ब्याज:** **₹{format_inr(ci_interest)}**
• **कुल परिपक्वता राशि (Maturity Amount):** **₹{format_inr(ci_maturity)}**

• **लागू गणितीय सूत्र:** $A = P \\times (1 + r/100)^t$
• **सुरक्षित संप्रभु विकल्प:** भारत सरकार की **PPF योजना (7.1% वार्षिक)** और **सुकन्या समृद्धि योजना (8.2% वार्षिक)** 100% कर-मुक्त और गारंटीकृत संप्रभु चक्रवृद्धि लाभ प्रदान करती हैं!"""
                else:
                    generated_answer = f"""### 📈 Deterministic Compound Interest Calculation

**Sanchay Verified Mathematical Result (Lump-Sum Compounding):**
• **Initial Principal:** ₹{format_inr(ci_principal)}
• **Annual Interest Rate:** {ci_rate:g}% p.a. (compounded annually)
• **Time Horizon:** {ci_years:g} year(s)
• **Total Compound Interest Earned:** **₹{format_inr(ci_interest)}**
• **Final Maturity Value:** **₹{format_inr(ci_maturity)}**

• **Compounding Formula Applied:** $A = P \\times (1 + r/100)^t = {format_inr(ci_principal)} \\times (1 + {ci_rate:g}/100)^{{{ci_years:g}}} = ₹{format_inr(ci_maturity)}$
• **Sovereign Safety:** Government small savings schemes like **PPF (7.1% p.a., EEE tax-free)** offer guaranteed, risk-free sovereign compounding without market volatility!"""

            elif is_conceptual_compounding:
                # Pure conceptual explanation without numerical tool calls or invented figures
                if lang == "hi":
                    generated_answer = """### 📈 चक्रवृद्धि ब्याज की शक्ति (Power of Compounding)

चक्रवृद्धि ब्याज (Compound Interest) दीर्घकालिक संपत्ति निर्माण और वित्तीय सुरक्षा का सबसे महत्वपूर्ण सिद्धांत है:
• **ब्याज पर ब्याज:** साधारण ब्याज में केवल मूलधन पर रिटर्न मिलता है, जबकि चक्रवृद्धि ब्याज में मूलधन के साथ-साथ पिछले वर्षों के संचित ब्याज पर भी नया ब्याज मिलता है।
• **समय का प्रभाव:** जितना अधिक समय आप अपनी बचत को बढ़ने देंगे, चक्रवृद्धि का लाभ उतनी ही तेजी से बढ़ता है।
• **सुरक्षित संप्रभु विकल्प:** भारत सरकार की **PPF (7.1% वार्षिक)** और **सुकन्या समृद्धि योजना (8.2% वार्षिक)** वार्षिक चक्रवृद्धि ब्याज के साथ 100% संप्रभु गारंटीकृत सुरक्षित रिटर्न प्रदान करती हैं।

👉 अपनी किसी भी बचत राशि पर सटीक चक्रवृद्धि अनुमान देखने के लिए नीचे **'Goal Simulator'** या **'Smart Budget'** चुनें!"""
                elif lang == "mr":
                    generated_answer = """### 📈 चक्रवाढ व्याजाची ताकद (Power of Compounding)

चक्रवाढ व्याज (Compound Interest) हे दीर्घकालीन बचत आणि संपत्ती निर्मितीचे सर्वात प्रभावी माध्यम आहे:
• **व्याजावर व्याज:** सरळ व्याजात फक्त मूळ मुद्दलावर परतावा मिळतो, तर चक्रवाढ व्याजात मूळ मुद्दलासोबतच जमा झालेल्या व्याजावरही नवीन व्याज मिळते।
• **कालावधीची ताकद:** तुम्ही जितका जास्त काळ गुंतवणूक अखंड चालू ठेवाल, तितकी चक्रवाढ व्याजाची गती अधिक वेगाने वाढते।
• **सुरक्षित सरकारी योजना:** भारत सरकारच्या **PPF (७.१% वार्षिक)** आणि **सुकन्या समृद्धी योजना (८.२% वार्षिक)** या योजनांमध्ये हमखास चक्रवाढ परतावा मिळतो।

👉 तुमच्या स्वतःच्या रकमेवर अचूक अंदाज तपासण्यासाठी खालील **'Goal Simulator'** चा वापर करा!"""
                elif lang == "bn":
                    generated_answer = """### 📈 চক্রবৃদ্ধির শক্তি (Power of Compounding)

চক্রবৃদ্ধি সুদ (Compound Interest) দীর্ঘমেয়াদী সম্পদ বৃদ্ধির সবচেয়ে কার্যকরী ভিত্তি:
• **সুদের ওপর সুদ:** সরল সুদে কেবল মূলধনের ওপর লাভ মেলে, কিন্তু চক্রবৃদ্ধি সুদে মূলধনের পাশাপাশি জমাকৃত সুদের ওপরও নতুন সুদ যোগ হয়।
• **সময়ের গুরুত্ব:** যত বেশি সময় সঞ্চয় বজায় রাখবেন, চক্রবৃদ্ধির সুফল ততই বহুগুণে বৃদ্ধি পাবে।
• **নিরাপদ সরকারি স্কিম:** ভারত সরকারের **PPF (৭.১% বার্ষিক)** এবং **সুকন্যা সমৃদ্ধি যোজনা (৮.২% বার্ষিক)** সম্পূর্ণ নিরাপদ চক্রবৃদ্ধি সুদ প্রদান করে।

👉 আপনার নিজস্ব সঞ্চয় পরিকল্পনা পরীক্ষা করতে নিচে **'Goal Simulator'** ব্যবহার করুন!"""
                elif lang == "te":
                    generated_answer = """### 📈 చక్రవడ్డీ శక్తి (Power of Compounding)

చక్రవడ్డీ (Compound Interest) అనేది దీర్ఘకాలిక సంపద సృష్టికి అత్యంత శక్తివంతమైన విధానం:
• **వడ్డీపై వడ్డీ:** సాధారణ వడ్డీలో అసలుపై మాత్రమే వడ్డీ లభిస్తుంది, కానీ చక్రవడ్డీలో అసలుతో పాటు గతంలో వచ్చిన వడ్డీపై కూడా కొత్త వడ్డీ జమ అవుతుంది.
• **కాలవ్యవధి ప్రాముఖ్యత:** మీరు ఎంత ఎక్కువ కాలం పొదుపు చేస్తే, చక్రవడ్డీ ప్రభావం అంత వేగంగా పెరుగుతుంది.
• **సురక్షిత ప్రభుత్వ పథకాలు:** భారత ప్రభుత్వ **PPF (7.1% వార్షిక)** మరియు **సుకున్య సమృద్ధి యోజన (8.2% వార్షిక)** వార్షిక చక్రవడ్డీతో గ్యారెంటీడ్ రాబడిని అందిస్తాయి.

👉 మీ స్వంత పొదుపు మొత్తంతో అంచనా వేయడానికి క్రింది **'Goal Simulator'** ని ఉపయోగించండి!"""
                else:
                    generated_answer = """### 📈 The Power of Compounding Explained Simply

Compounding is the mathematical engine behind long-term wealth creation:
• **Interest on Interest:** Unlike simple interest where returns are calculated only on your principal, compound interest calculates returns on both your initial principal AND the accumulated interest from previous periods.
• **The Compounding Formula:** $A = P \\times (1 + r/n)^{nt}$ — where earnings generate their own earnings exponentially over time.
• **Beating Inflation:** Over 5 to 15 years, compounding helps your savings outpace inflation and maintain real purchasing power.
• **Sovereign Safety:** Government small savings schemes like **PPF (7.1% p.a.)** and **Sukanya Samriddhi Yojana (8.2% p.a.)** offer risk-free, guaranteed sovereign compound interest compounded annually.

👉 Use the **SIP / Goal Simulator** to test how compounding accelerates with your custom savings contribution!"""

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

**10 से 14 दिन की अमेरिका यात्रा का यथार्थवादी बजट अनुमान (प्रति व्यक्ति):**
• **हवाई टिकट (Round-Trip Flights):** ₹80,000 – ₹1,20,000 (इकोनॉमी)
• **यूएस वीज़ा शुल्क (US B1/B2 Visa Fee):** ~₹16,000 ($185)
• **आवास व होटल (Accommodation):** ~₹70,000 – ₹1,20,000
• **भोजन, स्थानीय परिवहन व दर्शनीय स्थल:** ~₹50,000 – ₹80,000
• **कुल अनुमानित बजट दायरा:** **₹2,20,000 से ₹3,50,000** (औसत मानक लक्ष्य: **₹{format_inr(travel_amount)}**)

🎯 **अनुशंसित बचत योजना ({travel_years:g} वर्ष का लक्ष्य):**
• **लक्ष्य राशि:** {travel_years:g} वर्ष में ₹{format_inr(travel_amount)}
• **आवश्यक मासिक बचत:** **₹{format_inr(req_travel_m)} प्रति माह** (7% वार्षिक सुरक्षित लिक्विड/आरडी दर पर)
• **वित्तीय सुरक्षा सलाह:** यात्रा जैसे अल्पकालिक लक्ष्यों के लिए व्यक्तिगत ऋण (Personal Loan) लेने से बचें; वेतन से हर माह ₹{format_inr(req_travel_m)} अलग सुरक्षित खाते में जमा करें।

💬 *आप कितने दिनों की यात्रा और किस वर्ष में योजना बना रहे हैं? मुझे बताएं, मैं आपकी अवधि के अनुसार सटीक मासिक बचत निकाल दूंगी!*"""
                else:
                    generated_answer = f"""### ✈️ USA Travel Budget & Savings Roadmap

**Realistic Cost Breakdown for a 10–14 Day Trip to the USA (Per Person):**
• **Round-Trip Flights:** ₹80,000 – ₹1,20,000 (economy class)
• **US Visa (B1/B2 Application Fee):** ~₹16,000 ($185 statutory fee)
• **Accommodation (10–14 nights):** ~₹70,000 – ₹1,20,000 (budget to mid-range hotels)
• **Food, Local Transit & Attractions:** ~₹50,000 – ₹80,000
• **Total Estimated Range:** **₹2,20,000 – ₹3,50,000** (Representative benchmark: **₹{format_inr(travel_amount)}**)

🎯 **Structured Savings Feasibility ({travel_years:g} Year Horizon):**
• **Target Corpus:** ₹{format_inr(travel_amount)} in {travel_years:g} year(s)
• **Required Monthly Savings:** **₹{format_inr(req_travel_m)}/month** (at 7.0% safe debt/liquid yield)
• **Prudent Guidance:** Fund leisure travel through disciplined recurring savings (like liquid funds or Post Office RD) rather than high-interest personal loans.

💬 *How many days are you planning to travel, and what is your preferred travel timeline? Let me know and I will fine-tune the exact monthly savings for your plan!*"""

            elif is_budget_query and (query_income is not None or has_income_data):
                # 50/30/20 Budget Planning & Cashflow Allocation
                inc = query_income or monthly_income_val
                b_res = calculate_budget(monthly_income=inc)
                tools_executed.append({"name": "calculate_budget", "result": b_res})

                b_needs = inc * 0.50
                b_wants = inc * 0.30
                b_savings = inc * 0.20
                b_emergency = b_needs * 3.0

                if lang == "hi" or any(w in msg_lower for w in ["earn", "salary", "kama", "manage", "paise"]):
                    generated_answer = f"""### 📊 ₹{format_inr(inc)} मासिक आय के लिए 50/30/20 बजट योजना

आपके **₹{format_inr(inc)} प्रति माह** के वेतन के अनुसार आदर्श वित्तीय आवंटन:

• **50% अनिवार्य ज़रूरतें (Needs):** **₹{format_inr(b_needs)}/माह** (घर का किराया, राशन, बिजली-पानी बिल और आवश्यक आवागमन)
• **30% जीवनशैली व शौक (Wants):** **₹{format_inr(b_wants)}/माह** (बाहर खाना, मनोरंजन, शॉपिंग और व्यक्तिगत शौक)
• **20% बचत व भविष्य के लक्ष्य (Savings):** **₹{format_inr(b_savings)}/माह** (आपातकालीन निधि, सरकारी योजनाएं और निवेश)

🎯 **वित्तीय सुरक्षा के अगले कदम:**
1. **आपातकालीन निधि (Emergency Fund):** सबसे पहले 3 महीने के अनिवार्य खर्च (**₹{format_inr(b_emergency)}**) लिक्विड बचत खाते में सुरक्षित रखें।
2. **सुरक्षित सरकारी योजनाएं:** शेष ₹{format_inr(b_savings)}/माह में से **PPF (7.1% कर-मुक्त)** या **अटल पेंशन योजना (APY)** में अनुशासित योगदान शुरू करें।"""
                else:
                    generated_answer = f"""### 📊 Monthly Budget Blueprint for ₹{format_inr(inc)} Income (50/30/20 Rule)

Based on your monthly take-home income of **₹{format_inr(inc)}/month**, here is your balanced financial allocation:

• **50% Essential Needs:** **₹{format_inr(b_needs)}/month** (Unavoidable living expenses—rent/housing, groceries, utilities, commuting, and essential bills)
• **30% Lifestyle Wants:** **₹{format_inr(b_wants)}/month** (Discretionary spending—dining out, entertainment, shopping, and hobbies)
• **20% Savings & Defense:** **₹{format_inr(b_savings)}/month** (Your financial future—emergency fund, sovereign schemes, and milestone goals)

🎯 **Actionable Next Steps:**
1. **Emergency Cushion:** Accumulate a 3-month essential buffer (**₹{format_inr(b_emergency)}**) in a high-yield liquid savings account or FD.
2. **Sovereign Wealth:** Direct your monthly savings into **Public Provident Fund (PPF)** (7.1% p.a., EEE tax exemption) or **Atal Pension Yojana (APY)** for guaranteed lifelong pension!"""

            elif is_goal_query and not (is_sip_query and not any(w in msg_lower for w in ["bike", "laptop", "car", "scooter", "afford", "buy", "worth", "cost", "बाइक", "बाईक", "स्कूटर", "लॅपटॉप", "लैपटॉप"])):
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

                # 2. Extract explicit target amount from current query
                user_provided_amount = True
                if target_amount is None and active_goal_facts.get("target_amount"):
                    target_amount = float(active_goal_facts.get("target_amount"))
                
                # Check history for explicit target amount
                if target_amount is None and context and context.get("history"):
                    for h in reversed(context.get("history")):
                        pt = h.get("text", "")
                        hist_amt = extract_target_amount(pt)
                        if hist_amt is not None:
                            target_amount = hist_amt
                            break

                # If still not found, use illustrative benchmark with clarification note
                if target_amount is None:
                    user_provided_amount = False
                    if goal_name == "Bike":
                        target_amount = 100000.0  # Illustrative standard benchmark
                    elif goal_name == "Laptop":
                        target_amount = 60000.0
                    elif goal_name == "Car":
                        target_amount = 500000.0
                    else:
                        target_amount = 100000.0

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
                timeframe_display_mr = "1 वर्ष"

                if month_m:
                    m_cnt = int(month_m.group(1))
                    timeframe_years = round(m_cnt / 12.0, 4)
                    timeframe_display_en = f"{m_cnt} month(s)"
                    timeframe_display_hi = f"{m_cnt} माह"
                    timeframe_display_mr = f"{m_cnt} महिने"
                elif year_m:
                    val = year_m.group(1).lower()
                    y_cnt = float(word_to_num.get(val, val))
                    timeframe_years = y_cnt
                    timeframe_display_en = f"{y_cnt:g} year(s)"
                    timeframe_display_hi = f"{y_cnt:g} वर्ष"
                    timeframe_display_mr = f"{y_cnt:g} वर्षे"
                elif any(w in msg_lower for w in ["next year", "अगले साल", "पुढील वर्ष", "1 वर्ष", "one year"]):
                    timeframe_years = 1.0
                    timeframe_display_en = "1 year(s)"
                    timeframe_display_hi = "1 वर्ष"
                    timeframe_display_mr = "1 वर्ष"
                elif any(w in msg_lower for w in ["take 2", "2 years", "two years", "2 वर्ष", "दोन वर्ष", "दो साल"]):
                    timeframe_years = 2.0
                    timeframe_display_en = "2 year(s)"
                    timeframe_display_hi = "2 वर्ष"
                    timeframe_display_mr = "2 वर्षे"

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

                clarification_note_hi = "" if user_provided_amount else "\n\n💬 *नोट: बाइक के लिए मानक कम्यूटर मॉडल ₹80,000–₹1,00,000 व प्रीमियम मॉडल ₹1.5L–₹2L के बीच आते हैं। आपका बजट अलग हो तो मुझे बताएं, मैं सटीक गणना कर दूंगी!*"
                clarification_note_en = "" if user_provided_amount else "\n\n💬 *Note: Standard commuter bikes typically range ₹80,000–₹1,00,000, while premium models cost ₹1.5L–₹2L. If you have an exact target amount in mind, let me know and I will adjust the calculation!*"

                if lang == "hi" or any(w in msg_lower for w in ["bike", "lene", "leni", "kharid", "agle", "saal"]):
                    generated_answer = f"""### 🎯 {goal_name} लक्ष्य व्यवहार्यता विश्लेषण

**परिणाम:** {"✅ लक्ष्य साध्य है (Achievable)!" if goal_res['is_feasible'] else "⚠️ अतिरिक्त बचत आवश्यक (Shortfall)"}
• **लक्ष्य राशि:** {timeframe_display_hi} में ₹{format_inr(target_amount)}
• **आवश्यक मासिक बचत:** **₹{format_inr(req_m)} प्रति माह** (7% वार्षिक संप्रभु/ऋण दर पर)
• **मासिक बजट मूल्यांकन:** {goal_res['message']}
• **सुरक्षित सलाह:** हर महीने ₹{format_inr(req_m)} की अनुशासित बचत पोस्ट ऑफिस आरडी (RD) या सुरक्षित बैंक खाते में रखें ताकि बिना किसी महंगे कर्ज के आपका लक्ष्य पूरा हो सके!{clarification_note_hi}"""
                else:
                    generated_answer = f"""### 🎯 {goal_name} Goal Feasibility Analysis

**Verdict:** {"✅ Goal is Achievable!" if goal_res['is_feasible'] else "⚠️ Additional Savings Needed"}
• **Target Corpus:** ₹{format_inr(target_amount)} in {timeframe_display_en}
• **Required Monthly Savings:** **₹{format_inr(req_m)}/month** (at illustrative 7.0% p.a. sovereign/debt yield)
• **Budget Assessment:** {goal_res['message']}
• **Prudent Financial Guidance:** Maintain this disciplined monthly contribution in a secure yield option (like Post Office RD or liquid buffer) to fund your milestone without expensive personal loans!{clarification_note_en}"""

            elif is_sip_query:
                # Extract SIP numbers (supports '2k', '₹3,000', etc.)
                m_inv = parse_natural_amount(msg_lower)
                if m_inv is None or m_inv > 100000.0:
                    m_inv = 3000.0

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

**संचय शुद्ध गणितीय गणना (Ordinary Annuity):**
• **मासिक निवेश:** ₹{format_inr(m_inv)} प्रति माह
• **समय सीमा:** {y_hor:g} वर्ष ({int(y_hor * 12)} महीने)
• **कुल जमा मूलधन:** **₹{format_inr(tot_inv)}**
• **अनुमानित कुल राशि (10% संतुलित दर पर):** **₹{format_inr(proj_fv)}**
• **अनुमानित चक्रवृद्धि लाभ:** **₹{format_inr(gain)}**

**तुलनात्मक परिदृश्य (Comparative Benchmarks):**
• **सुरक्षित (7% संप्रभु/PPF शैली):** **₹{format_inr(fv_7)}** (लाभ: ₹{format_inr(fv_7 - tot_inv)})
• **संतुलित (10% दर):** **₹{format_inr(proj_fv)}** (लाभ: ₹{format_inr(gain)})
• **दीर्घकालिक विकास (12% दर):** **₹{format_inr(fv_12)}** (लाभ: ₹{format_inr(fv_12 - tot_inv)})

*नोट: यह गणना साधारण वार्षिकी (महीने के अंत में जमा) के चक्रवृद्धि सूत्र पर आधारित है। बाजार से जुड़े रिटर्न सांकेतिक हैं और निश्चित नहीं होते।*"""
                else:
                    generated_answer = f"""### 📈 SIP & Compound Growth Projection (₹{format_inr(m_inv)}/month for {y_hor:g} years)

**Sanchay Deterministic Calculation (Ordinary Annuity):**
• **Monthly Investment:** ₹{format_inr(m_inv)}/month
• **Time Horizon:** {y_hor:g} years ({int(y_hor * 12)} monthly contributions)
• **Total Principal Invested:** **₹{format_inr(tot_inv)}**
• **Projected Future Value (at 10% balanced benchmark):** **₹{format_inr(proj_fv)}**
• **Estimated Compound Returns:** **₹{gain:,.0f}**

**Comparative Benchmark Scenarios:**
• **Conservative (7% p.a. sovereign style, e.g. PPF/Debt):** **₹{format_inr(fv_7)}** (Gain: ₹{format_inr(fv_7 - tot_inv)})
• **Moderate (10% p.a. balanced):** **₹{format_inr(proj_fv)}** (Gain: ₹{format_inr(gain)})
• **Growth (12% p.a. disciplined equity):** **₹{format_inr(fv_12)}** (Gain: ₹{format_inr(fv_12 - tot_inv)})

*Note: Calculations use standard ordinary annuity compounding (end-of-month timing). Market-linked returns are illustrative and fluctuate with market cycles.*"""

            elif is_balance_query or is_spending_query:
                if has_income_data:
                    surplus_status = "Positive monthly cashflow available for savings & goals" if monthly_surplus_val > 0 else "Zero or negative surplus (Budget optimization recommended)"
                    generated_answer = f"""### 💰 Your Monthly Cashflow & Remaining Surplus

**Sanchay Verified Budget Summary:**
• **Monthly Take-Home Income:** ₹{format_inr(monthly_income_val)}/month
• **Total Monthly Expenses:** ₹{format_inr(total_expenses_val)}/month
• **Available Monthly Surplus:** **₹{format_inr(monthly_surplus_val)}/month** ({surplus_status})
• **Current Savings Rate:** **{round((monthly_surplus_val / monthly_income_val) * 100, 1)}%** (50/30/20 guideline benchmark: 20%)

👉 This surplus can be safely allocated towards your emergency fund runway and milestone goals!"""
                else:
                    generated_answer = """### 💰 Financial Information Pending

You have not declared your income and monthly expenses in the **Smart Budget Planner** yet.

👉 To calculate your exact remaining surplus and budget breakdown, click **'Smart Budget'** below or choose **'Fill Sample Data'**!"""

            else:
                schemes_res = search_government_schemes(query="savings", max_results=3)
                tools_executed.append({"name": "search_government_schemes", "result": schemes_res})
                generated_answer = """### 📊 Sanchay Personal Finance Guidance

Disciplined financial planning starts with understanding your cashflow:
• **50/30/20 Rule:** 50% for essential needs, 30% for lifestyle wants, and 20% for savings & investments.
• **Emergency Cushion:** Always maintain 3–6 months of essential living expenses in liquid savings before long-term investments.
• **Sovereign Safety:** For guaranteed returns and tax benefits, explore Government of India small savings schemes like **PPF, SSY, and SCSS**.

👉 Use the **Smart Budget Planner** or **Goal Feasibility Simulator** to customize your personal plan!"""

