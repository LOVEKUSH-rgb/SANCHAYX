import re

with open('SANCHAY/backend/app/services/gemini_adapter.py', 'r', encoding='utf-8') as f:
    code = f.read()

old_refusal_block = '''        # 1. Handle Out of Scope Refusal
        # -------------------------------------------------------------
        if intent == "OUT_OF_SCOPE":
            refusals = {
                "hi": (
                    "### ⚠️ सखी केवल सरकारी योजनाओं और वित्तीय बचत के लिए है\\n\\n"
                    "मैं **सखी (Sakhi)** हूँ — संचय की सत्यापित सरकारी योजना सहायक।\\n\\n"
                    "**कृपया ध्यान दें:**\\n"
                    "• मैं इन सब चीज़ों, सामान्य बातचीत या गैर-सरकारी/गलत सवालों के लिए **नहीं बनी हूँ**।\\n"
                    "• **मेरा कार्यक्षेत्र:** केवल भारत सरकार, डाकघर (India Post), PFRDA, EPFO और राज्य सरकारों द्वारा अधिसूचित 100% सुरक्षित और सत्यापित सरकारी योजनाएं (जैसे PPF, SSY, SCSS, APY, NPS) एवं LIC पॉलिसियों की सही जानकारी देना है।\\n"
                    "• **मैं क्या नहीं बताती:** मैं शेयर बाज़ार (Stocks/Shares), म्यूचुअल फंड (Mutual Funds), क्रिप्टोकरेंसी (Bitcoin/Crypto), ट्रेडिंग टिप्स या सामान्य बातचीत के उत्तर नहीं देती हूँ।\\n\\n"
                    "👉 कृपया सुरक्षित और सरकारी गारंटीकृत बचत योजनाओं या LIC पॉलिसियों से संबंधित प्रश्न पूछें:"
                ),
                "mr": (
                    "### ⚠️ सखीची मर्यादा: केवळ अधिकृत सरकारी योजना\\n\\n"
                    "मी **सखी (Sakhi)** आहे — संचयची अधिकृत सरकारी योजना सहाय्यक.\\n\\n"
                    "**माझ्या मर्यादा:**\\n"
                    "• मी सामान्य गप्पागोष्टी किंवा अशा चुकीच्या प्रश्नांसाठी बनलेली नाही।\\n"
                    "• मी केवळ भारत सरकार, टपाल खाते आणि PFRDA च्या अधिकृत योजनांची (PPF, SSY, SCSS, APY, NPS) व LIC पॉलिसींची माहिती देते.\\n"
                    "• मी शेअर मार्केट, क्रिप्टो किंवा म्युच्युअल फंडांवर कोणतीही माहिती किंवा सल्ला देत नाही.\\n\\n"
                    "👉 कृपया सुरक्षित सरकारी योजनांसाठी खालील पर्याय निवडा:"
                ),
                "bn": (
                    "### ⚠️ সখীর কার্যপরিধি: শুধুমাত্র সরকারি স্কিম\\n\\n"
                    "আমি **সখী (Sakhi)** — সঞ্চয়ের যাচাইকৃত সরকারি স্কিম সহায়ক।\\n\\n"
                    "**আমার নিয়মাবলী:**\\n"
                    "• আমি সাধারণ আড্ডা বা ভুল/অনুপযুক্ত প্রশ্নের উত্তরের জন্য তৈরি নই।\\n"
                    "• আমি শুধুমাত্র ভারত সরকার এবং ডাকঘর অনুমোদিত নিরাপদ স্কিমের (যেমন PPF, SSY, SCSS, APY, NPS) ও LIC পলিসির তথ্য দিই।\\n"
                    "• আমি শেয়ার মার্কেট, ক্রিপ্টোকারেন্সি বা মিউচুয়াল ফান্ডের বিষয়ে কোনো उत्तर বা পরামর্শ দিই না।\\n\\n"
                    "👉 অনুগ্রহ করে সরকারি সঞ্চয় স্কিমের জন্য নিচের বিকল্পগুলি দেখুন:"
                ),
                "te": (
                    "### ⚠️ సఖి పరిమితి: అధికారిక ప్రభుత్వ పథకాలు మాత్రమే\\n\\n"
                    "నేను **సఖి (Sakhi)** — సంచయ్ యొక్క అధికారిక ప్రభుత్వ పథకాల సహాయకురాలిని.\\n\\n"
                    "**నా పరిమితులు:**\\n"
                    "• నేను సాధారణ సంభాషణలు లేదా సంబంధం లేని ప్రశ్నల కోసం రూపొందించబడలేదు.\\n"
                    "• నేను భారత ప్రభుత్వం మరియు పోస్టాఫీస్ ద్వారా ధృవీకరించబడిన పథకాల (PPF, SSY, SCSS, APY, NPS) మరియు LIC పాలసీలపై మాత్రమే సమాచారాన్ని అందిస్తాను.\\n"
                    "• నేను స్టాక్ మార్కెట్, క్రిప్టో లేదా మ్యూచువల్ ఫండ్స్‌పై సలహాలు లేదా వివరణలు ఇవ్వను.\\n\\n"
                    "👉 దయచేసి సురక్షిత ప్రభుత్వ పథకాల కోసం దిగువ ఎంపికలను చూడండి:"
                ),
                "en": (
                    "### ⚠️ Sakhi Scope: Verified Government Schemes & Savings Only\\n\\n"
                    "I am **Sakhi** — Sanchay's Verified Government Scheme Assistant.\\n\\n"
                    "**My Strict Scope & Boundaries:**\\n"
                    "• I am **not designed** for casual conversations, slang, or off-topic/unrelated questions.\\n"
                    "• **What I Cover:** Officially notified Government of India savings, pensions, social security, and welfare programs (e.g. PPF, SSY, SCSS, APY, NPS, EPF) and LIC policies.\\n"
                    "• **What I Do Not Cover:** I do not provide explanations, trading advice, or tips for the stock market, shares, mutual funds, cryptocurrency (crypto/bitcoin), intraday trading, or non-government speculative instruments.\\n\\n"
                    "👉 If you are looking for sovereign-guaranteed, safe savings schemes, please ask a question or select a prompt below:"
                )
            }'''

new_refusal_block = '''        # 1. Handle Speculative Market / Cryptocurrency / Gambling Notice
        # -------------------------------------------------------------
        if intent == "OUT_OF_SCOPE":
            refusals = {
                "hi": (
                    "### 🛡️ संचय वित्तीय मार्गदर्शिका: सट्टा व शेयर बाज़ार पर सूचना\\n\\n"
                    "मैं **सखी (Sakhi)** हूँ — संचय की वित्तीय कल्याण एवं सरकारी योजना सहायक।\\n\\n"
                    "**कृपया ध्यान दें:**\\n"
                    "• संचय प्लेटफ़ॉर्म सुरक्षित, अनुशासित बचत और संप्रभु गारंटीकृत (Sovereign) योजनाओं को प्राथमिकता देता है।\\n"
                    "• **हम क्या कवर करते हैं:** भारत सरकार, डाकघर (India Post), PFRDA, EPFO और राज्य सरकारों द्वारा अधिसूचित 100% सुरक्षित सरकारी योजनाएं (जैसे PPF, SSY, SCSS, APY, NPS) एवं LIC पॉलिसियां, तथा जीवन लक्ष्यों की बजट योजना।\\n"
                    "• **जोखिम सूचना:** सेबी (SEBI) अध्ययनों के अनुसार 93% से अधिक रिटेल इंट्राडे ट्रेडर शुद्ध घाटे में रहते हैं। इसलिए सखी सट्टेबाजी, इंट्राडे टिप्स या क्रिप्टोकरेंसी में ट्रेडिंग की सिफारिश नहीं करती।\\n\\n"
                    "👉 सुरक्षित और सरकारी गारंटीकृत बचत योजनाओं या लक्ष्य बजट के लिए नीचे से विकल्प चुनें:"
                ),
                "mr": (
                    "### 🛡️ संचय वित्तीय सूचना: शेअर बाजार व सट्टा जोखीम\\n\\n"
                    "मी **सखी (Sakhi)** आहे — संचयची अधिकृत आर्थिक सल्लागार व सरकारी योजना सहाय्यक.\\n\\n"
                    "**माझे मार्गदर्शन:**\\n"
                    "• मी केवळ भारत सरकार, टपाल खाते आणि PFRDA च्या अधिकृत योजनांची (PPF, SSY, SCSS, APY, NPS), LIC पॉलिसींची आणि जीवन उद्दिष्टांच्या बजेट नियोजनाची माहिती देते.\\n"
                    "• मी शेअर मार्केट, क्रिप्टो किंवा ट्रेडिंग टिप्सवर सट्टा मार्गदर्शन देत नाही.\\n\\n"
                    "👉 कृपया सुरक्षित सरकारी योजना किंवा उद्दिष्ट बचतीसाठी प्रश्न विचारा:"
                ),
                "bn": (
                    "### 🛡️ সঞ্চয় আর্থিক তথ্য: ফটকা ও শেয়ার বাজার ঝুঁকি\\n\\n"
                    "আমি **সখী (Sakhi)** — সঞ্চয়ের ব্যক্তিগত আর্থিক পরিকল্পনাকারী ও সরকারি স্কিম সহায়ক।\\n\\n"
                    "**আমার নির্দেশিকা:**\\n"
                    "• আমি ভারত সরকার এবং ডাকঘর অনুমোদিত নিরাপদ স্কিমের (যেমন PPF, SSY, SCSS, APY, NPS), LIC পলিসি এবং লক্ষ্যভিত্তিক আর্থিক পরিকল্পনার তথ্য प्रदान করি।\\n"
                    "• আমি শেয়ার মার্केट, ক্রিপ্টোকারেন্সি বা ট্রেডিং টিপস প্রদান করি না।\\n\\n"
                    "👉 অনুগ্রহ করে নিরাপদ সরকারি সঞ্চয় বা লক্ষ্য পরিকল্পনার জন্য প্রশ্ন করুন:"
                ),
                "te": (
                    "### 🛡️ సంచయ్ ఆర్థిక సమాచారం: స్టాక్ మార్కెట్ మరియు ఊహాజనిత రిస్క్\\n\\n"
                    "నేను **సఖి (Sakhi)** — సంచయ్ యొక్క వ్యక్తిగత ఆర్థిక సహాయకురాలిని.\\n\\n"
                    "**నా పరిమితులు:**\\n"
                    "• నేను భారత ప్రభుత్వం మరియు పోస్టాఫీస్ ద్వారా ధృవీకరించబడిన పథకాల (PPF, SSY, SCSS, APY, NPS), LIC పాలసీలు మరియు లక్ష్య ప్రణాళికపై సమాచారాన్ని అందిస్తాను.\\n"
                    "• నేను స్టాక్ మార్కెట్, క్రిప్టో లేదా ట్రేడింగ్ టిప్స్‌పై ఊహాజనిత సలహాలు ఇవ్వను.\\n\\n"
                    "👉 దయచేసి సురక్షిత ప్రభుత్వ పథకాలు లేదా లక్ష్య పొదుపుపై ప్రశ్నలు అడగండి:"
                ),
                "en": (
                    "### 🛡️ Sanchay Financial Advisory: Speculative Trading & Risk Warning\\n\\n"
                    "I am **Sakhi** — Sanchay's dedicated Financial Wellness and Sovereign Scheme Assistant.\\n\\n"
                    "**Guiding Principles:**\\n"
                    "• **Sovereign Capital Safety:** SANCHAY prioritizes disciplined savings, milestone budgeting (50/30/20), and sovereign-guaranteed Government of India schemes (PPF, SSY, SCSS, APY, NPS) and LIC policies.\\n"
                    "• **High-Risk Speculative Notice:** Direct intraday trading, derivatives, and cryptocurrencies carry substantial capital loss risks (~93% of retail intraday traders incur net losses per SEBI research). Sakhi does not provide stock tips or get-rich-quick calls.\\n\\n"
                    "👉 If you'd like to calculate monthly savings for a personal goal or explore sovereign-backed alternatives, feel free to ask below:"
                )
            }'''

if old_refusal_block in code:
    code = code.replace(old_refusal_block, new_refusal_block)
    with open('SANCHAY/backend/app/services/gemini_adapter.py', 'w', encoding='utf-8') as f:
        f.write(code)
    print("Replaced old refusal block in gemini_adapter.py successfully!")
else:
    print("WARNING: Could not find old_refusal_block!")

