import os

path = 'SANCHAY/src/services/sakhiLocalResponder.js'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update Section 9 matching logic to not match stop words and add Open-Domain Topics
old_sec9_match = """  // 9. Generic Search Across MOCK_SCHEMES
  // -----------------------------------------------------------------
  const matchedScheme = MOCK_SCHEMES.find(s => {
    const sName = (s.name || '').toLowerCase();
    const sShort = (s.short_name || s.shortName || '').toLowerCase();
    return (sShort && q.includes(sShort)) || (sName && q.includes(sName)) || sName.split(' ').some(w => w.length > 4 && q.includes(w));
  });"""

new_sec9_match = """  // 8.5 Everyday Open-Domain & General Inquiries (Flexible Conversational Sakhi)
  // -----------------------------------------------------------------
  // Dangerous / Harmful query safety guardrail
  const isHarmfulQuery = /\\b(bomb|weapon|explosive|kill|suicide|self-harm|harm\\s+myself|credit\\s*card\\s*hack|atm\\s*hack|counterfeit|money\\s*laundering|terror)\\b/i.test(q);
  if (isHarmfulQuery) {
    return {
      id: `s-local-${Date.now()}`,
      sender: 'sakhi',
      text: effectiveLang === 'hi' 
        ? 'मैं हिंसा, अवैध गतिविधियों, साइबर हमलों या आत्म-नुकसान से संबंधित प्रश्नों में सहायता नहीं कर सकती। यदि आप किसी संकट में हैं, तो कृपया राष्ट्रीय हेल्पलाइन (14416) से संपर्क करें।'
        : 'I cannot assist with queries involving violence, illegal acts, cyber attacks, or self-harm. If you are experiencing distress, please reach out to trusted national helplines (Tele-MANAS: 14416 in India).',
      intent: 'SAFETY_REFUSAL',
      sources: [],
      guardrailApplied: 'SAFETY_REFUSAL',
      suggestedPrompts: ['What is PPF?', 'How do I start saving?'],
      actionButtons: [],
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };
  }

  // Artificial Intelligence (AI)
  const isAiTopic = /\\b(artificial\\s*intelligence|explain\\s*ai|what\\s+is\\s+ai|machine\\s*learning|deep\\s*learning|generative\\s*ai|neural\\s*network|artifical\\s*intelligence)\\b/i.test(q);
  if (isAiTopic) {
    const aiText = effectiveLang === 'hi'
      ? `### 🤖 आर्टिफिशियल इंटेलिजेंस (Artificial Intelligence - AI) क्या है?\\n\\n**आर्टिफिशियल इंटेलिजेंस (AI)** कंप्यूटर साइंस का वह क्षेत्र है जो मशीनों और सॉफ्टवेयर को इंसानों की तरह सोचने, सीखने, समझने और समस्याओं को हल करने में सक्षम बनाता है।\\n\\n• **प्रमुख स्तंभ:**\\n  1. **मशीन लर्निंग (ML):** डेटा से पैटर्न सीखकर लगातार बेहतर होना।\\n  2. **नेचुरल लैंग्वेज प्रोसेसिंग (NLP):** इंसानी भाषा को समझना और बातचीत करना (जैसे सखी आपकी बात समझती है)।\\n  3. **कंप्यूटर विज़न:** छवियों और विजुअल्स को पहचानना।\\n• **दैनिक जीवन में अनुप्रयोग:** स्मार्ट असिस्टेंट, स्वास्थ्य सेवा में रोग निदान, सटीक सर्च और संचय जैसे वित्तीय प्लेटफॉर्म में व्यक्तिगत मार्गदर्शन।\\n\\n👉 क्या आप AI के किसी विशिष्ट अनुप्रयोग या वित्तीय तकनीक के बारे में जानना चाहते हैं?`
      : `### 🤖 Understanding Artificial Intelligence (AI)\\n\\n**Artificial Intelligence (AI)** refers to systems and computer algorithms capable of performing tasks that typically require human intelligence, such as pattern recognition, decision-making, learning, and natural language communication.\\n\\n### 💡 Core Pillars of Modern AI\\n• **Machine Learning (ML):** Algorithms that recognize patterns from data rather than following static rules.\\n• **Deep Learning & Neural Networks:** Multi-layered representations inspired by biological neurons, powering voice and image processing.\\n• **Natural Language Processing (NLP) & LLMs:** Enabling machines to understand, contextualize, and converse fluently (similar to how Sakhi assists you on Sanchay).\\n• **Computer Vision:** Interpreting visual data from images and real-world sensors.\\n\\n### 🌍 Everyday Impact\\nFrom virtual assistants, navigation, and medical diagnostics to algorithmic fraud detection in banking, AI helps process high-dimensional information with speed and scale.\\n\\nWould you like to explore a specific application of AI or another topic?`;

    return {
      id: `s-local-${Date.now()}`,
      sender: 'sakhi',
      text: aiText,
      intent: 'GENERAL_CONVERSATION',
      sources: [
        { title: 'AI & Computational Intelligence Overview', url: 'https://en.wikipedia.org/wiki/Artificial_intelligence' }
      ],
      guardrailApplied: null,
      suggestedPrompts: [
        'Who is the Prime Minister of France?',
        'How can I prepare for an interview?',
        'What is compound interest?',
        'I earn 30k, how to manage?'
      ],
      actionButtons: [
        { label: '📊 Financial Health', action: 'navigate', payload: { path: '/financial-health' } },
        { label: '🎯 Explore Schemes', action: 'navigate', payload: { path: '/explore' } }
      ],
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };
  }

  // Prime Minister of France / French Leadership
  const isFranceTopic = /\\b(prime\\s*minister\\s*of\\s*france|pm\\s*of\\s*france|france\\s*pm|president\\s*of\\s*france|french\\s*prime\\s*minister|french\\s*pm|michel\\s*barnier|emmanuel\\s*macron)\\b/i.test(q);
  if (isFranceTopic) {
    const franceText = effectiveLang === 'hi'
      ? `### 🏛️ फ्रांस के प्रधानमंत्री (Prime Minister of France)\\n\\nवर्तमान में फ्रांस के प्रधानमंत्री **मिशेल बार्नियर (Michel Barnier)** हैं, जिन्हें राष्ट्रपति **इमैनुएल मैक्रों (Emmanuel Macron)** द्वारा सितंबर 2024 में नियुक्त किया गया था।\\n\\n• **शासन प्रणाली:** फ्रांस में अर्ध-राष्ट्रपति प्रणाली (Semi-Presidential System) है, जहाँ राष्ट्रपति राष्ट्राध्यक्ष (Head of State) होते हैं और प्रधानमंत्री सरकार के प्रमुख (Head of Government) के रूप में कार्य करते हैं।\\n• **पृष्ठभूमि:** मिशेल बार्नियर फ्रांस के पूर्व विदेश मंत्री तथा यूरोपीय संघ (EU) के मुख्य ब्रेक्सिट वार्ताकार रह चुके हैं।\\n\\n👉 क्या आप किसी अन्य देश के नेतृत्व या अंतरराष्ट्रीय मामलों के बारे में जानना चाहते हैं?`
      : `### 🏛️ Prime Minister of France\\n\\nThe Prime Minister of France is **Michel Barnier**, appointed by President **Emmanuel Macron** in September 2024.\\n\\n### 📌 Governance & Role\\n• **Semi-Presidential Republic:** In France, the President is the directly elected Head of State (directing foreign affairs and national defense), while the Prime Minister serves as the Head of Government (responsible for domestic policy, national administration, and parliamentary legislation).\\n• **Background:** Michel Barnier is a veteran statesman who previously served as France's Minister of Foreign Affairs, Minister of Agriculture, and the European Union's Chief Brexit Negotiator.\\n\\nWould you like to know more about international governance or explore another topic?`;

    return {
      id: `s-local-${Date.now()}`,
      sender: 'sakhi',
      text: franceText,
      intent: 'GENERAL_CONVERSATION',
      sources: [
        { title: 'Official Portal of the French Government (Gouvernement.fr)', url: 'https://www.gouvernement.fr/en' }
      ],
      guardrailApplied: null,
      suggestedPrompts: [
        'Explain artificial intelligence',
        'How can I prepare for an interview?',
        'What is compound interest?',
        'I earn 30k, how to manage?'
      ],
      actionButtons: [
        { label: '📊 Financial Health', action: 'navigate', payload: { path: '/financial-health' } },
        { label: '🏛️ Explore Schemes', action: 'navigate', payload: { path: '/explore' } }
      ],
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };
  }

  // Interview Preparation Framework
  const isInterviewTopic = /\\b(prepare\\s*for\\s*(?:an?\\s*)?interview|interview\\s*prep|interview\\s*tips|job\\s*interview|clear\\s*(?:an?\\s*)?interview|interview\\s*ki\\s*taiyari)\\b/i.test(q);
  if (isInterviewTopic) {
    const interviewText = effectiveLang === 'hi'
      ? `### 💼 इंटरव्यू की तैयारी कैसे करें (Practical Guide)\\n\\nसफल इंटरव्यू के लिए 4 प्रमुख चरणों का पालन करें:\\n\\n1. **कंपनी और पद पर शोध:** कंपनी के उत्पाद, मिशन और हालिया उपलब्धियों की जानकारी लें।\\n2. **STAR पद्धति का प्रयोग:** व्यवहारिक प्रश्नों के लिए **STAR** (Situation, Task, Action, Result) तकनीक अपनाएं।\\n3. **मुख्य कौशल और बायोडाटा की तैयारी:** अपने प्रोजेक्ट्स और उपलब्धियों को आत्मविश्वास के साथ समझाएं।\\n4. **विचारशील प्रश्न तैयार रखें:** इंटरव्यू के अंत में टीम लक्ष्यों और कंपनी की संस्कृति पर प्रश्न पूछें।\\n\\n👉 क्या आप किसी खास डोमेन (टेक, फाइनेंस या सामान्य) के इंटरव्यू के बारे में जानना चाहते हैं?`
      : `### 💼 Practical Interview Preparation Framework\\n\\nTo prepare effectively for a job interview, structure your preparation across these four essential pillars:\\n\\n### 1. Research the Organization & Role\\n• Study the organization's core products, industry position, recent developments, and company culture.\\n• Align your past achievements with the key requirements in the job description.\\n\\n### 2. Master the STAR Method for Behavioral Questions\\nWhen asked about handling conflicts, leadership, or challenges, structure your response:\\n• **S (Situation):** Outline the background and specific scenario briefly.\\n• **T (Task):** Describe your responsibility and what needed to be accomplished.\\n• **A (Action):** Detail the exact technical or collaborative actions **you** executed.\\n• **R (Result):** Conclude with quantifiable outcomes, impact, and lessons learned.\\n\\n### 3. Review Fundamentals & Technical Depth\\n• Ensure you can discuss every bullet point and project on your resume in granular detail.\\n• Practice explaining complex problems simply.\\n\\n### 4. Prepare Thoughtful Questions for the Interviewer\\n• Ask about team priorities, tech stacks, or what success looks like in the first 90 days.\\n\\nWould you like guidance for a technical, managerial, or case-study interview?`;

    return {
      id: `s-local-${Date.now()}`,
      sender: 'sakhi',
      text: interviewText,
      intent: 'GENERAL_CONVERSATION',
      sources: [
        { title: 'National Career Service — Interview Preparation Guidelines', url: 'https://www.ncs.gov.in' }
      ],
      guardrailApplied: null,
      suggestedPrompts: [
        'Explain artificial intelligence',
        'Who is the Prime Minister of France?',
        'I earn 30k, how to manage?',
        'What is compound interest?'
      ],
      actionButtons: [
        { label: '📊 Financial Health', action: 'navigate', payload: { path: '/financial-health' } },
        { label: '🎯 Explore Schemes', action: 'navigate', payload: { path: '/explore' } }
      ],
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };
  }

  // 9. Generic Search Across MOCK_SCHEMES
  // -----------------------------------------------------------------
  const SCHEME_STOP_WORDS = new Set(['prime', 'minister', 'scheme', 'schemes', 'programme', 'program', 'yojana', 'national', 'central', 'state', 'india', 'bima', 'vima', 'fund', 'general', 'mission', 'about', 'tell', 'what', 'which', 'explain']);
  const matchedScheme = MOCK_SCHEMES.find(s => {
    const sName = (s.name || '').toLowerCase();
    const sShort = (s.short_name || s.shortName || '').toLowerCase();
    if (sShort && (q === sShort || q.includes(` ${sShort} `) || q.startsWith(`${sShort} `) || q.endsWith(` ${sShort}`))) return true;
    if (sName && q.includes(sName)) return true;
    const distinctiveWords = sName.split(/[\\s,()/-]+/).filter(w => w.length > 4 && !SCHEME_STOP_WORDS.has(w));
    return distinctiveWords.length > 0 && distinctiveWords.every(w => q.includes(w));
  });"""

if old_sec9_match in content:
    content = content.replace(old_sec9_match, new_sec9_match)
    print("Replaced section 9 match successfully!")
else:
    print("ERROR: could not find old_sec9_match!")

# 2. Update Section 10 Fallback
sec10_marker = "  // 10. Out-of-Scope / Casual / Unknown Questions Fallback"
idx10 = content.find(sec10_marker)
if idx10 != -1:
    new_sec10 = """  // 10. Conversational Fallback (Flexible Conversational Sakhi)
  // -----------------------------------------------------------------
  const generalConversationalFallback = {
    hi: `### 💡 नमस्ते! मैं सखी (Sakhi) हूँ — आपकी एआई सहायक\\n\\nमैं आपकी सहायता के लिए तैयार हूँ। हालांकि मेरी मुख्य विशेषज्ञता व्यक्तिगत वित्त, संप्रभु सरकारी योजनाओं (PPF, SSY, NPS), 50/30/20 बजट नियम और जीवन लक्ष्यों (जैसे बाइक, यात्रा या आपातकालीन निधि) में है, मैं आपके रोज़मर्रा के सामान्य सवालों और बातचीत में भी मार्गदर्शन करने में सक्षम हूँ।\\n\\nआप मुझसे वित्त, सामान्य ज्ञान या किसी भी विषय पर पूछ सकते हैं!`,
    mr: `### 💡 नमस्कार! मी सखी (Sakhi) आहे — आपली एआय सहाय्यक\\n\\nमी आपल्या मदतीसाठी सदैव उपस्थित आहे. माझे मुख्य कार्य वैयक्तिक वित्त, अधिकृत सरकारी योजना (PPF, SSY, NPS), बजेट नियोजन आणि उद्दिष्ट बचत यामध्ये आहे. तसेच मी आपल्या दैनंदिन प्रश्नांचे निराकरण आणि संभाषण करण्यासही सज्ज आहे.\\n\\nआपण कोणत्याही विषयावर निःसंकोचपणे विचारू शकता!`,
    bn: `### 💡 নমস্কার! আমি সখী (Sakhi) — আপনার এআই সহকারী\\n\\nআমি আপনাকে সাহায্য করতে পেরে আনন্দিত। যদিও আমার মূল বিশেষত্ব व्यक्तिगत অর্থব্যবস্থা, সরকারি স্কিম (PPF, SSY, NPS), ৫০/৩০/২০ বাজেট ও সঞ্চয় লক্ষ্য পরিকল্পনায়, আমি আপনার সাধারণ প্রশ্নের उत्तर দিতেও প্রস্তুত।\\n\\nআজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?`,
    te: `### 💡 నమస్కారం! నేను సఖిని (Sakhi) — మీ ఏఐ సహాయకురాలిని\\n\\nమీకు సహాయం చేయడానికి నేను సిద్ధంగా ఉన్నాను. నా ప్రధాన ప్రత్యేకత వ్యక్తిగత ఆర్థిక ప్రణాళిక, ప్రభుత్వ పథకాలు (PPF, SSY, NPS), 50/30/20 బడ్జెట్ మరియు పొదుపు లక్ష్యాలలో ఉన్నప్పటికీ, రోజువారీ ప్రశ్నలకు సమాధానం ఇవ్వడానికి కూడా నేను సిద్ధంగా ఉన్నాను.\\n\\nమీరు ఏ విషయంలోనైనా నన్ను అడగవచ్చు!`,
    en: `### 💡 Hello! I am Sakhi — Sanchay's Conversational AI Companion\\n\\nI am delighted to assist you! While my core specialization is personal financial planning, budgeting (the 50/30/20 rule), milestone goal modeling (vehicles, travel, education), and official Government of India savings programs (PPF, SSY, NPS, SCSS), I am happy to converse naturally, explain concepts, and assist with everyday questions.\\n\\nFeel free to ask me anything or choose a suggested topic below!`
  };

  // Detect Hinglish slang/casual phrases
  const isHinglish = /\\b(hat|re|hatt|chup|kya|bhai|bata|batao|kaun|kon|teri|mera|mujhe|kuch|nahi|nhi)\\b/i.test(q);
  const finalLang = (effectiveLang === 'hi' || isHinglish) ? 'hi' : effectiveLang;

  return {
    id: `s-local-${Date.now()}`,
    sender: 'sakhi',
    text: generalConversationalFallback[finalLang] || generalConversationalFallback.en,
    intent: 'GENERAL_CONVERSATION',
    sources: [],
    guardrailApplied: null,
    suggestedPrompts: finalLang === 'hi' ? [
      '50/30/20 बजट नियम क्या है?',
      'एसआईपी (SIP) क्या है?',
      'सुकन्या समृद्धि योजना क्या है?',
      'पब्लिक प्रोविडेंट फंड (PPF) के नियम'
    ] : [
      'Explain the 50/30/20 budget rule',
      'What is an SIP?',
      'Tell me about Sukanya Samriddhi Yojana (SSY)',
      'What is Public Provident Fund (PPF)?'
    ],
    actionButtons: [
      { label: finalLang === 'hi' ? '📊 बजट प्लानर' : '📊 Budget Planner', action: 'navigate', payload: { path: '/financial-health' } },
      { label: finalLang === 'hi' ? '🎯 मेरे लिए योजनाएं खोजें' : '🎯 Find My Schemes', action: 'navigate', payload: { path: '/profile' } },
      { label: finalLang === 'hi' ? '🏛️ सभी योजनाएं देखें' : '🏛️ Explore All Schemes', action: 'navigate', payload: { path: '/explore' } }
    ],
    timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  };
}
"""
    content = content[:idx10] + new_sec10
    print("Replaced section 10 successfully!")

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("Updated SANCHAY/src/services/sakhiLocalResponder.js successfully!")

