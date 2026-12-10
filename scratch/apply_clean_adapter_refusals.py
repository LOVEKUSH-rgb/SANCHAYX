with open('SANCHAY/backend/app/services/gemini_adapter.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

start_idx = None
end_idx = None
for i, line in enumerate(lines):
    if '# 1. Handle Out of Scope Refusal' in line:
        start_idx = i
    if start_idx is not None and 'return SakhiChatResponse(' in line and i > start_idx:
        end_idx = i
        break

replacement = [
    '        # 1. Handle Speculative Market / Cryptocurrency / Gambling Notice\n',
    '        # -------------------------------------------------------------\n',
    '        if intent == "OUT_OF_SCOPE":\n',
    '            refusals = {\n',
    '                "hi": (\n',
    '                    "### 🛡️ संचय वित्तीय मार्गदर्शिका: सट्टा व शेयर बाज़ार पर सूचना\\n\\n"\n',
    '                    "मैं **सखी (Sakhi)** हूँ — संचय की वित्तीय कल्याण एवं सरकारी योजना सहायक।\\n\\n"\n',
    '                    "**कृपया ध्यान दें:**\\n"\n',
    '                    "• संचय प्लेटफ़ॉर्म सुरक्षित, अनुशासित बचत और संप्रभु गारंटीकृत (Sovereign) योजनाओं को प्राथमिकता देता है।\\n"\n',
    '                    "• **हम क्या कवर करते हैं:** भारत सरकार, डाकघर (India Post), PFRDA, EPFO और राज्य सरकारों द्वारा अधिसूचित 100% सुरक्षित सरकारी योजनाएं (जैसे PPF, SSY, SCSS, APY, NPS) एवं LIC पॉलिसियां, तथा जीवन लक्ष्यों की बजट योजना।\\n"\n',
    '                    "• **जोखिम सूचना:** सेबी (SEBI) अध्ययनों के अनुसार 93% से अधिक रिटेल इंट्राडे ट्रेडर शुद्ध घाटे में रहते हैं। इसलिए सखी सट्टेबाजी, इंट्राडे टिप्स या क्रिप्टोकरेंसी में ट्रेडिंग की सिफारिश नहीं करती।\\n\\n"\n',
    '                    "👉 सुरक्षित और सरकारी गारंटीकृत बचत योजनाओं या लक्ष्य बजट के लिए नीचे से विकल्प चुनें:"\n',
    '                ),\n',
    '                "mr": (\n',
    '                    "### 🛡️ संचय वित्तीय सूचना: शेअर बाजार व सट्टा जोखीम\\n\\n"\n',
    '                    "मी **सखी (Sakhi)** आहे — संचयची अधिकृत आर्थिक सल्लागार व सरकारी योजना सहाय्यक.\\n\\n"\n',
    '                    "**माझे मार्गदर्शन:**\\n"\n',
    '                    "• मी केवळ भारत सरकार, टपाल खाते आणि PFRDA च्या अधिकृत योजनांची (PPF, SSY, SCSS, APY, NPS), LIC पॉलिसींची आणि जीवन उद्दिष्टांच्या बजेट नियोजनाची माहिती देते.\\n"\n',
    '                    "• मी शेअर मार्केट, क्रिप्टो किंवा ट्रेडिंग टिप्सवर सट्टा मार्गदर्शन देत नाही.\\n\\n"\n',
    '                    "👉 कृपया सुरक्षित सरकारी योजना किंवा उद्दिष्ट बचतीसाठी प्रश्न विचारा:"\n',
    '                ),\n',
    '                "bn": (\n',
    '                    "### 🛡️ সঞ্চয় আর্থিক তথ্য: ফটকা ও শেয়ার বাজার ঝুঁকি\\n\\n"\n',
    '                    "আমি **সখী (Sakhi)** — সঞ্চয়ের ব্যক্তিগত আর্থিক পরিকল্পনাকারী ও সরকারি স্কিম সহায়ক।\\n\\n"\n',
    '                    "**আমার নির্দেশিকা:**\\n"\n',
    '                    "• আমি ভারত সরকার এবং ডাকঘর অনুমোদিত নিরাপদ স্কিমের (যেমন PPF, SSY, SCSS, APY, NPS), LIC পলিসি এবং লক্ষ্যভিত্তিক আর্থিক পরিকল্পনার তথ্য প্রদান করি।\\n"\n',
    '                    "• আমি শেয়ার মার্केट, ক্রিপ্টোকারেন্সি বা ট্রেডিং টিপস প্রদান করি না।\\n\\n"\n',
    '                    "👉 অনুগ্রহ করে নিরাপদ সরকারি সঞ্চয় বা লক্ষ্য পরিকল্পনার জন্য प्रश्न করুন:"\n',
    '                ),\n',
    '                "te": (\n',
    '                    "### 🛡️ సంచయ్ ఆర్థిక సమాచారం: స్టాక్ మార్కెట్ మరియు ఊహాజనిత రిస్క్\\n\\n"\n',
    '                    "నేను **సఖి (Sakhi)** — సంచయ్ యొక్క వ్యక్తిగత ఆర్థిక సహాయకురాలిని.\\n\\n"\n',
    '                    "**నా పరిమితులు:**\\n"\n',
    '                    "• నేను భారత ప్రభుత్వం మరియు పోస్టాఫీస్ ద్వారా ధృవీకరించబడిన పథకాల (PPF, SSY, SCSS, APY, NPS), LIC పాలసీలు మరియు లక్ష్య ప్రణాళికపై సమాచారాన్ని అందిస్తాను.\\n"\n',
    '                    "• నేను స్టాక్ మార్కెట్, క్రిప్టో లేదా ట్రేడింగ్ టిప్స్‌పై ఊహాజనిత సలహాలు ఇవ్వను.\\n\\n"\n',
    '                    "👉 దయచేసి సురక్షిత ప్రభుత్వ పథకాలు లేదా లక్ష్య పొదుపుపై ప్రశ్నలు అడగండి:"\n',
    '                ),\n',
    '                "en": (\n',
    '                    "### 🛡️ Sanchay Financial Advisory: Speculative Trading & Risk Warning\\n\\n"\n',
    '                    "I am **Sakhi** — Sanchay\'s dedicated Financial Wellness and Sovereign Scheme Assistant.\\n\\n"\n',
    '                    "**Guiding Principles:**\\n"\n',
    '                    "• **Sovereign Capital Safety:** SANCHAY prioritizes disciplined savings, milestone budgeting (50/30/20), and sovereign-guaranteed Government of India schemes (PPF, SSY, SCSS, APY, NPS) and LIC policies.\\n"\n',
    '                    "• **High-Risk Speculative Notice:** Direct intraday trading, derivatives, and cryptocurrencies carry substantial capital loss risks (~93% of retail intraday traders incur net losses per SEBI research). Sakhi does not provide stock tips or get-rich-quick calls.\\n\\n"\n',
    '                    "👉 If you\'d like to calculate monthly savings for a personal goal or explore sovereign-backed alternatives, feel free to ask below:"\n',
    '                )\n',
    '            }\n'
]

new_lines = lines[:start_idx] + replacement + lines[end_idx:]
with open('SANCHAY/backend/app/services/gemini_adapter.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print("Updated gemini_adapter.py lines 1366-1416 successfully!")

