with open('SANCHAY/backend/app/services/gemini_adapter.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

start_marker = '    def _generate_offline_general_response(self, message: str, lang: str = "en") -> str:'
end_marker = '    def generate_grounded_response(self, message: str, language: str = "en", context: Optional[Dict[str, Any]] = None) -> SakhiChatResponse:'

start_idx = None
end_idx = None
for i, l in enumerate(lines):
    if start_marker in l:
        start_idx = i
    if end_marker in l:
        end_idx = i
        break

assert start_idx is not None and end_idx is not None

clean_offline_method = '''    def _generate_offline_general_response(self, message: str, lang: str = "en") -> str:
        """
        Deterministic, natural offline fallback responses for general, career,
        technology, and everyday questions when Gemini live API is offline.
        """
        msg_l = message.lower().strip()

        # 1. Artificial Intelligence / Machine Learning / Tech
        if any(w in msg_l for w in ["artificial intelligence", "ai kya", "what is ai", "explain ai", "ai explain", "machine learning", "neural network", "llm", "आर्टिफिशियल", "कृत्रिम बुद्धिमत्ता"]):
            if lang == "hi":
                return """### 🤖 आर्टिफिशियल इंटेलिजेंस (AI) क्या है?

**आर्टिफिशियल इंटेलिजेंस (AI)** यानी 'कृत्रिम बुद्धिमत्ता' कंप्यूटर विज्ञान की वह उन्नत शाखा है जो कंप्यूटर और मशीनों को इंसानों की तरह सोचने, सीखने, डेटा से समझने और निर्णय लेने में सक्षम बनाती है।

**AI के प्रमुख प्रकार व तकनीकें:**
• **मशीन लर्निंग (Machine Learning):** एल्गोरिदम जो बिना स्पष्ट प्रोग्रामिंग के बड़े डेटासेट से पैटर्न सीखते हैं (उदा. फ्रॉड डिटेक्शन, उत्पाद सुझाव)।
• **डीप लर्निंग व न्यूरल नेटवर्क (Deep Learning):** मानव मस्तिष्क की तंत्रिका प्रणाली से प्रेरित बहुस्तरीय नेटवर्क जो आवाज़, चेहरे और तस्वीरों की पहचान करते हैं।
• **जेनेरेटिव AI व LLMs:** विशाल भाषा मॉडल जो इंसानी भाषा में बातचीत, सामग्री लेखन और कोडिंग कर सकते हैं।

**दैनिक जीवन में उपयोग:** वर्चुअल असिस्टेंट, गूगल मैप्स, स्वास्थ्य निदान और संचय (Sanchay) जैसे वित्तीय प्लेटफॉर्म जो आपकी बचत और बजट का विश्लेषण करते हैं!

💬 *क्या आप AI के किसी विशेष पहलू या इसके भविष्य के प्रभाव के बारे में और जानना चाहते हैं?*"""
            return """### 🤖 Understanding Artificial Intelligence (AI)

**Artificial Intelligence (AI)** refers to computer systems and software engineered to perform cognitive tasks traditionally requiring human intellect—such as understanding natural language, recognizing visual patterns, reasoning through complex problems, and learning from experience.

**Key Core Domains of AI:**
• **Machine Learning (ML):** Algorithms that automatically uncover patterns and improve their performance from exposure to large datasets without rule-by-rule programming.
• **Deep Learning & Neural Networks:** Multi-layered computational networks inspired by human biological neurons, powering advanced computer vision, autonomous driving, and speech synthesis.
• **Generative AI & LLMs:** Large Language Models trained on massive corpora of text and code to summarize documents, generate creative ideas, and interact conversationally.

**Everyday Applications:** From fraud detection in banking and medical diagnostic assistance to smart financial companions like Sanchay that calculate personalized savings roadmaps!

💬 *Is there a specific facet of AI—such as machine learning, large language models, or career impact—you would like to explore further?*"""

        # 2. Prime Minister of France / French Leadership / Geography
        if any(w in msg_l for w in ["prime minister of france", "france prime minister", "french prime minister", "pm of france", "फ्रांस के प्रधानमंत्री", "फ्रांस का प्रधानमंत्री"]):
            if lang == "hi":
                return """### 🇫🇷 फ्रांस के प्रधानमंत्री (Prime Minister of France)

फ्रांस के वर्तमान प्रधानमंत्री **मिशेल बार्नियर (Michel Barnier)** हैं। उन्हें राष्ट्रपति इमैनुएल मैक्रों (Emmanuel Macron) द्वारा सितंबर 2024 में नियुक्त किया गया था।

**फ्रांस की शासन प्रणाली:**
• फ्रांस में **अर्ध-राष्ट्रपति शासन प्रणाली (Semi-Presidential System)** लागू है।
• **राष्ट्रपति (Emmanuel Macron):** राज्य के प्रमुख हैं और राष्ट्रीय रक्षा तथा विदेश नीति का संचालन करते हैं।
• **प्रधानमंत्री (Michel Barnier):** सरकार के प्रमुख हैं और संसद के माध्यम से घरेलू नीतियों, प्रशासन और बजट का क्रियान्वयन करते हैं।

💬 *क्या आप फ्रांस की शासन प्रणाली या यूरोपीय राजनीति के बारे में और जानना चाहते हैं?*"""
            return """### 🇫🇷 Prime Minister of France

The current Prime Minister of France is **Michel Barnier** (appointed by President Emmanuel Macron in September 2024, succeeding Gabriel Attal).

**How the French Government Operates:**
• France functions under a **semi-presidential system of governance**.
• The **President** (Emmanuel Macron, Head of State) directs national defense, international diplomacy, and strategic foreign policy.
• The **Prime Minister** (Michel Barnier, Head of Government) oversees day-to-day domestic administration, coordinates cabinet ministries, and steers legislation through the French National Assembly.

💬 *Would you like to know more about the French political system or contemporary European governance?*"""

        # 3. Interview Preparation / Career / Job Advice
        if any(w in msg_l for w in ["interview", "prepare for an interview", "job interview", "interview prep", "इंटरव्यू", "साक्षात्कार"]):
            if lang == "hi":
                return """### 💼 इंटरव्यू की प्रभावी तैयारी कैसे करें

किसी भी जॉब इंटरव्यू में सफलता पाने के लिए यह चार-चरणीय रणनीति अपनाएं:

1. **कंपनी और पद का अध्ययन करें:** कंपनी का विजन, उनके मुख्य उत्पाद और जॉब डिस्क्रिप्शन (JD) में मांगी गई मुख्य योग्यताओं को अच्छी तरह समझें।
2. **STAR तकनीक में महारत हासिल करें:** व्यवहारिक सवालों के जवाब इस फॉर्मूले से दें:
   • **S (Situation):** परिस्थिति की पृष्ठभूमि बताएं।
   • **T (Task):** आपके सामने क्या चुनौती या कार्य था?
   • **A (Action):** आपने समस्या समाधान के लिए कौन से ठोस कदम उठाए?
   • **R (Result):** मापने योग्य सकारात्मक परिणाम (उदा. 20% सुधार) क्या रहा?
3. **बुनियादी प्रश्नों का अभ्यास:** 'Tell me about yourself', अपनी मुख्य ताकत/कमजोरी और 'आप यह कंपनी क्यों ज्वाइन करना चाहते हैं' के जवाब पहले से तैयार रखें।
4. **साक्षात्कारकर्ता से सवाल पूछें:** अंत में टीम कल्चर या आगामी प्राथमिकताओं पर 2 सार्थक सवाल अवश्य पूछें।

💬 *आप किस पद या उद्योग के लिए इंटरव्यू दे रहे हैं? मैं उसके अनुरूप प्रश्नों का अभ्यास करा सकती हूँ!*"""
            return """### 💼 Comprehensive Guide to Interview Preparation

Excelling in a professional interview requires a structured, confident approach across four fundamental pillars:

1. **Company & Role Alignment:** Thoroughly research the company's recent milestones, core products, and culture. Map each requirement in the job description to an exact achievement from your past experience.
2. **Structure with the STAR Method:** For behavioral and situational questions ('Tell me about a time when...'), structure your narrative:
   • **Situation:** Contextual background of the challenge.
   • **Task:** Your specific deliverable or goal.
   • **Action:** The concrete technical and leadership steps you executed.
   • **Result:** The quantifiable, measurable outcome achieved (e.g., 'reduced turnaround time by 30%').
3. **Master Common Core Prompts:** Practice crisp, authentic responses to 'Walk me through your resume', your notable strengths, and why you are uniquely interested in this role.
4. **Prepare Strategic Reverse Questions:** Prepare 2–3 questions for your interviewers regarding team dynamics, technical priorities, or benchmarks for success in the first 90 days.

💬 *What role, domain, or industry are you preparing for? I can help you practice tailored questions!*"""

        # 4. Jokes & Light Entertainment
        if any(w in msg_l for w in ["joke", "chutkula", "funny", "हंसना", "मजाक", "जोक"]):
            if lang == "hi":
                return """यहाँ आपके लिए एक प्यारा सा जोक है! 😄

**टीचर:** संजू, बताओ अगर तुम्हारे पास ₹10 हैं और तुमने ₹5 का समोसा खा लिया, तो तुम्हारे पास क्या बचेगा?
**संजू:** सर, समोसे का स्वाद और ₹5 की बचत! 🥟💰

उम्मीद है इसने आपके चेहरे पर मुस्कान लाई! मैं आपकी वित्तीय योजना या किसी अन्य सवाल में कैसे सहायता करूँ?"""
            return """Here is a light-hearted one for you! 😄

**Why did the computer go to the doctor?**
*Because it caught a bad virus and needed a cache injection!* 💻💊

I hope that brought a smile! How else can I assist you today—whether with personal budgeting, milestone planning, or any everyday questions?"""

        # 5. General Conversational Fallback
        if lang == "hi":
            return """मैं **सखी (Sakhi)** हूँ — संचय की समझदार और मददगार AI सहायिका! 🌟

मैं आपकी बातचीत, सामान्य ज्ञान, करियर मार्गदर्शन और दैनिक प्रश्नों में सहायता करने के लिए हमेशा तैयार हूँ। इसके साथ ही, मैं आपकी व्यक्तिगत वित्तीय योजना, बजट (50/30/20 नियम) और भारत सरकार की प्रमाणित योजनाओं में भी विशेषज्ञ हूँ।

👉 *आप मुझसे सामान्य ज्ञान, अध्ययन, करियर या अपनी बचत योजना के बारे में खुलकर पूछ सकते हैं!*"""
        return """I am **Sakhi** — Sanchay's intelligent, friendly AI conversational assistant! 🌟

I am delighted to assist you with general knowledge, everyday questions, technology concepts, career guidance, and conversational topics. In addition, I specialize in personal finance, disciplined budgeting (such as the 50/30/20 rule), and Government of India sovereign savings schemes.

👉 *Feel free to ask me any question—whether about everyday topics, general knowledge, or planning your future savings!*"""
\n\n'''

updated_lines = lines[:start_idx] + [clean_offline_method] + lines[end_idx:]

with open('SANCHAY/backend/app/services/gemini_adapter.py', 'w', encoding='utf-8') as f:
    f.writelines(updated_lines)

print("Offline method cleanly replaced!")

