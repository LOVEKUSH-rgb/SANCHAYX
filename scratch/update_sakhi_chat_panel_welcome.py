import re

path = 'SANCHAY/src/components/assistant/SakhiChatPanel.jsx'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update CONTEXTUAL_PROMPTS.Landing
old_landing = """  Landing: {
    en: [
      { label: 'What is PPF?', prompt: 'What is Public Provident Fund (PPF)?' },
      { label: 'Sukanya Scheme', prompt: 'Tell me about Sukanya Samriddhi Yojana (SSY)' },
      { label: 'Pension Schemes', prompt: 'What pension schemes are available (APY / NPS)?' },
      { label: 'Official Sources', prompt: 'What are the official verified sources for Sanchay?' },
    ],
    hi: [
      { label: 'PPF क्या है?', prompt: 'पब्लिक प्रोविडेंट फंड (PPF) क्या है?' },
      { label: 'सुकन्या योजना', prompt: 'सुकन्या समृद्धि योजना (SSY) के बारे में बताएं' },
      { label: 'पेंशन योजनाएं', prompt: 'कौन सी पेंशन योजनाएं उपलब्ध हैं (APY / NPS)?' },
      { label: 'आधिकारिक स्रोत', prompt: 'संचय के आधिकारिक सत्यापित स्रोत कौन से हैं?' },
    ],
    mr: [
      { label: 'PPF काय आहे?', prompt: 'पब्लिक प्रॉव्हिडंट फंड (PPF) काय आहे?' },
      { label: 'सुकन्या योजना', prompt: 'सुकन्या समृद्धी योजना (SSY) बद्दल सांगा' },
      { label: 'पेन्शन योजना', prompt: 'कोणत्या पेन्शन योजना उपलब्ध आहेत (APY / NPS)?' },
      { label: 'अधिकृत स्रोत', prompt: 'संचयचे अधिकृत सत्यापित स्रोत कोणते आहेत?' },
    ],
    bn: [
      { label: 'PPF কী?', prompt: 'পাবলিক প্রভিডেন্ট ফান্ড (PPF) কী?' },
      { label: 'সুকন্যা যোজনা', prompt: 'সুকন্যা সমৃদ্ধি যোজনা (SSY) সম্পর্কে জানান' },
      { label: 'পেনশন স্কিম', prompt: 'কোন কোন পেনশন স্কিম উপলব্ধ (APY / NPS)?' },
      { label: 'অফিসিয়াল উৎস', prompt: 'সঞ্চয়ের যাচাইকৃত অফিসিয়াল সোর্স কোনগুলো?' },
    ],
    te: [
      { label: 'PPF అంటే ఏమిటి?', prompt: 'పబ్లిక్ ప్రావిడెంట్ ఫండ్ (PPF) అంటే ఏమిటి?' },
      { label: 'సుకున్య యోజన', prompt: 'సుకున్య సమృద్ధి యోజన (SSY) గురించి చెప్పండి' },
      { label: 'పెన్షన్ పథకాలు', prompt: 'ఏ పెన్షన్ పథకాలు అందుబాటులో ఉన్నాయి (APY / NPS)?' },
      { label: 'అధికారిక వనరులు', prompt: 'సంచయ్ యొక్క ధృవీకరించబడిన అధికారిక వనరులు ఏమిటి?' },
    ]
  },"""

new_landing = """  Landing: {
    en: [
      { label: 'Manage ₹30k Salary', prompt: 'How should I manage my ₹30,000 salary?' },
      { label: 'USA Trip Budget', prompt: 'How much money do I need for a USA trip?' },
      { label: 'Buy a Bike Next Year', prompt: 'Can I buy a bike next year?' },
      { label: 'Compound Interest', prompt: 'Explain compound interest in simple words.' },
      { label: 'Savings Schemes', prompt: 'Which government savings schemes are available?' },
    ],
    hi: [
      { label: '₹30k वेतन प्रबंधन', prompt: 'How should I manage my ₹30,000 salary?' },
      { label: 'USA यात्रा का बजट', prompt: 'How much money do I need for a USA trip?' },
      { label: 'अगले साल बाइक', prompt: 'Can I buy a bike next year?' },
      { label: 'चक्रवृद्धि ब्याज', prompt: 'Explain compound interest in simple words.' },
      { label: 'सरकारी बचत योजनाएं', prompt: 'Which government savings schemes are available?' },
    ],
    mr: [
      { label: '₹30k पगार नियोजन', prompt: 'How should I manage my ₹30,000 salary?' },
      { label: 'USA सहल खर्च', prompt: 'How much money do I need for a USA trip?' },
      { label: 'बाईक खरेदी', prompt: 'Can I buy a bike next year?' },
      { label: 'चक्रवाढ व्याज', prompt: 'Explain compound interest in simple words.' },
      { label: 'बचत योजना', prompt: 'Which government savings schemes are available?' },
    ],
    bn: [
      { label: '₹৩০k বেতন ব্যবস্থাপনা', prompt: 'How should I manage my ₹30,000 salary?' },
      { label: 'USA ভ্রমণ বাজেট', prompt: 'How much money do I need for a USA trip?' },
      { label: 'বাইক কেনা', prompt: 'Can I buy a bike next year?' },
      { label: 'চক্রবৃদ্ধি সুদ', prompt: 'Explain compound interest in simple words.' },
      { label: 'সরকারি স্কিম', prompt: 'Which government savings schemes are available?' },
    ],
    te: [
      { label: '₹30k జీతం ప్రణాళిక', prompt: 'How should I manage my ₹30,000 salary?' },
      { label: 'USA ట్రిప్ బడ్జెట్', prompt: 'How much money do I need for a USA trip?' },
      { label: 'బైక్ కొనడం', prompt: 'Can I buy a bike next year?' },
      { label: 'చక్రవడ్డీ', prompt: 'Explain compound interest in simple words.' },
      { label: 'ప్రభుత్వ పథకాలు', prompt: 'Which government savings schemes are available?' },
    ]
  },"""

if old_landing in content:
    content = content.replace(old_landing, new_landing)
    print("Replaced CONTEXTUAL_PROMPTS.Landing successfully!")
else:
    print("WARNING: Could not find old_landing!")

# 2. Update Welcome Message Initialization
old_welcome = """      const greetings = {
        hi: "नमस्ते! मैं **सखी (Sakhi)** हूँ — संचय की सत्यापित सरकारी योजना सहायक।\\n\\nमैं केवल आधिकारिक भारत सरकार के राजपत्रों द्वारा सत्यापित योजनाओं (जैसे **PPF, SSY, SCSS, APY, NPS**) की जानकारी देती हूँ।\\n\\nआप किसी भी योजना की ब्याज दर, पात्रता, या लॉक-इन नियमों के बारे में पूछ सकते हैं।",
        mr: "नमस्कार! मी **सखी (Sakhi)** आहे — संचयची अधिकृत सरकारी योजना सहाय्यक.\\n\\nमी केवळ भारत सरकारच्या राजपत्रांद्वारे सत्यापित योजनांची (उदा. **PPF, SSY, SCSS, APY, NPS**) माहिती देते.\\n\\nतुम्ही पात्रता, व्याजदर आणि पैसे काढण्याच्या नियमांबद्दल विचारू शकता.",
        bn: "নমস্কার! আমি **সখী (Sakhi)** — সঞ্চয়ের যাচাইকৃত সরকারি স্কিম সহায়ক।\\n\\nআমি শুধুমাত্র ভারত সরকারের অনুমোদিত স্কিম (যেমন **PPF, SSY, SCSS, APY, NPS**) ব্যাখ্যা করি।\\n\\nআপনি যেকোনো স্কিমের সুদের হার, যোগ্যতা বা নিয়মাবলী সম্পর্কে জিজ্ঞাসা করতে পারেন।",
        te: "నమస్కారం! నేను **సఖి (Sakhi)** — సంచయ్ యొక్క ధృవీకరించబడిన ప్రభుత్వ పథకాల సహాయకురాలిని.\\n\\nనేను భారత ప్రభుత్వ అధికారిక గెజిట్‌ల ద్వారా ధృవీకరించబడిన పథకాల (ఉదా. **PPF, SSY, SCSS, APY, NPS**) పై మాత్రమే సమాచారం అందిస్తాను.\\n\\nమీరు అర్హత, వడ్డీ రేట్లు లేదా విత్‌డ్రా నిబంధనల గురించి అడగవచ్చు.",
        en: "Hello! I am **Sakhi** — Sanchay's Verified Scheme Assistant.\\n\\nI provide grounded explanations strictly based on official Government of India gazettes for schemes like **PPF, SSY, SCSS, APY, and NPS**.\\n\\nHow can I help you understand verified government savings rules today?"
      };

      setMessages([
        {
          id: 'welcome',
          sender: 'sakhi',
          text: greetings[currentLang] || greetings.en,
          intent: 'WELCOME',
          sources: [
            {
              scheme_name: 'National Small Savings & Central Gazettes',
              source_authority: 'Ministry of Finance & PFRDA',
              official_url: 'https://india.gov.in',
              last_verified: '2026-08-28',
              verification_status: 'VERIFIED'
            }
          ],
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
        }
      ]);"""

new_welcome = """      const greetings = {
        en: "Hello! I'm Sakhi 👋\\n\\nI can help you manage your money, plan your goals, understand government schemes, explore savings and investments, and answer everyday questions.\\n\\nYou can ask me naturally in English, Hindi or Hinglish. No special format is needed.\\n\\nWhat would you like help with today?",
        hi: "नमस्ते! मैं सखी हूँ 👋\\n\\nमैं आपको अपने पैसों का प्रबंधन करने, अपने लक्ष्यों की योजना बनाने, सरकारी योजनाओं को समझने, बचत व निवेश तलाशने और रोज़मर्रा के सवालों के जवाब देने में मदद कर सकती हूँ।\\n\\nआप मुझसे हिंदी, हिंग्लिश या अंग्रेज़ी में स्वाभाविक रूप से पूछ सकते हैं। किसी खास प्रारूप की आवश्यकता नहीं है।\\n\\nआज आप किस विषय में सहायता चाहते हैं?",
        mr: "नमस्कार! मी सखी आहे 👋\\n\\nमी तुम्हाला तुमचे पैसे व्यवस्थापित करण्यात, उद्दिष्टांचे नियोजन करण्यात, सरकारी योजना समजून घेण्यात, बचत व गुंतवणूक शोधण्यात आणि दैनंदिन प्रश्नांची उत्तरे मिळवण्यात मदत करू शकते।\\n\\nतुम्ही मला मराठी, इंग्रजी किंवा हिंदीमध्ये सहजपणे विचारू शकता. कोणत्याही विशेष स्वरूपाची आवश्यकता नाही।\\n\\nआज तुम्हाला कोणत्या मदतीची आवश्यकता आहे?",
        bn: "নমস্কার! আমি সখী 👋\\n\\nআমি আপনাকে আপনার অর্থ পরিচালনা করতে, লক্ষ্য পরিকল্পনা করতে, সরকারি প্রকল্পগুলি বুঝতে, সঞ্চয় ও বিনিয়োগ অন্বেষণ করতে এবং দৈনন্দিন প্রশ্নের উত্তর দিতে সাহায্য করতে পারি।\\n\\nআপনি আমাকে বাংলা, ইংরেজি বা হিন্দিতে স্বাভাবিকভাবে জিজ্ঞাসা করতে পারেন। কোনো নির্দিষ্ট ফরম্যাটের প্রয়োজন নেই।\\n\\nআজ আপনি কী বিষয়ে সাহায্য চান?",
        te: "నమస్కారం! నేను సఖిని 👋\\n\\nమీ డబ్బును నిర్వహించడంలో, మీ లక్ష్యాలను ప్లాన్ చేయడంలో, ప్రభుత్వ పథకాలను అర్థం చేసుకోవడంలో, పొదుపు మరియు పెట్టుబడులను అన్వేషించడంలో మరియు రోజువారీ ప్రశ్నలకు సమాధానాలు ఇవ్వడంలో నేను మీకు సహాయపడగలను.\\n\\nమీరు నన్ను తెలుగు, ఇంగ్లీష్ లేదా హిందీలో సహజంగా అడగవచ్చు. ప్రత్యేక ఫార్మాట్ ఏదీ అవసరం లేదు.\\n\\nఈరోజు మీకు ఏ విషయంలో సహాయం కావాలి?"
      };

      setMessages([
        {
          id: 'welcome',
          sender: 'sakhi',
          text: greetings[currentLang] || greetings.en,
          intent: 'WELCOME',
          sources: [],
          suggestedPrompts: [
            'How should I manage my ₹30,000 salary?',
            'How much money do I need for a USA trip?',
            'Can I buy a bike next year?',
            'Explain compound interest in simple words.',
            'Which government savings schemes are available?'
          ],
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
        }
      ]);"""

if old_welcome in content:
    content = content.replace(old_welcome, new_welcome)
    print("Replaced Welcome Message Initialization successfully!")
else:
    print("WARNING: Could not find old_welcome!")

# 3. Update Header Badge and Subtitle
old_header = """                <span className="px-2 py-0.5 rounded-full bg-sanchay-emerald-600/90 text-white font-mono font-bold text-[9px] uppercase tracking-wider flex items-center gap-1 border border-sanchay-emerald-400/30">
                  <CheckCircle2 className="w-2.5 h-2.5" />
                  <span>{t('sakhi.badge', 'VERIFIED ASSISTANT')}</span>
                </span>
              </div>
              <p className="text-[10px] text-slate-400 font-mono mt-0.5">
                {t('sakhi.subtitle', 'Grounded in Official Gazettes')}
              </p>"""

new_header = """                <span className="px-2.5 py-0.5 rounded-full bg-sanchay-emerald-600/90 text-white font-mono font-bold text-[9px] uppercase tracking-wider flex items-center gap-1 border border-sanchay-emerald-400/30">
                  <Sparkles className="w-2.5 h-2.5 text-sanchay-gold-400" />
                  <span>{t('sakhi.badge', 'YOUR PERSONAL AI ASSISTANT')}</span>
                </span>
              </div>
              <p className="text-[10px] text-slate-400 font-mono mt-0.5">
                {t('sakhi.subtitle', 'Here to help you make smarter decisions.')}
              </p>"""

if old_header in content:
    content = content.replace(old_header, new_header)
    print("Replaced Header Badge and Subtitle successfully!")
else:
    print("WARNING: Could not find old_header!")

# 4. Add Welcome verdict badge
old_badge_check = """            } else if (msg.intent === 'GENERAL_CONVERSATION') {"""
new_badge_check = """            } else if (msg.id === 'welcome' || msg.intent === 'WELCOME') {
              verdictBadge = (
                <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-900 border border-emerald-300 font-mono font-bold text-[10px] uppercase tracking-wider mb-2">
                  <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
                  <span>YOUR PERSONAL AI ASSISTANT</span>
                </div>
              );
            } else if (msg.intent === 'GENERAL_CONVERSATION') {"""

if old_badge_check in content:
    content = content.replace(old_badge_check, new_badge_check)
    print("Added Welcome verdictBadge successfully!")
else:
    print("WARNING: Could not find old_badge_check!")

# 5. Add Interactive Conversational Suggested Questions in Welcome Card
old_body_end = """                  {/* Body Text / Markdown Formatter */}
                  <div className="prose-xs space-y-1 text-sanchay-navy-950 leading-relaxed">
                    {renderMarkdown(msg.text)}
                  </div>"""

new_body_end = """                  {/* Body Text / Markdown Formatter */}
                  <div className="prose-xs space-y-1 text-sanchay-navy-950 leading-relaxed">
                    {renderMarkdown(msg.text)}
                  </div>

                  {/* Interactive Conversational Suggested Questions on Welcome Card */}
                  {msg.id === 'welcome' && (
                    <div className="mt-3.5 pt-3 border-t border-slate-100 space-y-2">
                      <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 font-bold block">
                        {currentLang === 'hi' ? 'सुझाए गए प्रश्न (क्लिक करें):' :
                         currentLang === 'mr' ? 'सुचवलेले प्रश्न (क्लिक करा):' :
                         currentLang === 'bn' ? 'প্রস্তাবিত প্রশ্নাবলী (ক্লিক করুন):' :
                         currentLang === 'te' ? 'సూచించబడిన ప్రశ్నలు (క్లిక్ చేయండి):' :
                         'Suggested Questions:'}
                      </span>
                      <div className="grid grid-cols-1 gap-1.5">
                        {[
                          { label: 'How should I manage my ₹30,000 salary?', icon: '💰' },
                          { label: 'How much money do I need for a USA trip?', icon: '✈️' },
                          { label: 'Can I buy a bike next year?', icon: '🏍️' },
                          { label: 'Explain compound interest in simple words.', icon: '📈' },
                          { label: 'Which government savings schemes are available?', icon: '🏛️' }
                        ].map((sq, sIdx) => (
                          <button
                            key={sIdx}
                            type="button"
                            onClick={() => handleSendMessage(sq.label)}
                            className="text-left px-3 py-2 rounded-xl bg-slate-50 hover:bg-emerald-50 hover:border-emerald-300 border border-slate-200/80 text-sanchay-navy-950 hover:text-emerald-900 text-xs font-medium transition-all shadow-2xs flex items-center justify-between group cursor-pointer"
                          >
                            <span className="flex items-center gap-2">
                              <span className="text-sm shrink-0">{sq.icon}</span>
                              <span className="leading-snug">{sq.label}</span>
                            </span>
                            <ChevronRight className="w-3.5 h-3.5 text-slate-400 group-hover:text-emerald-600 transition-transform group-hover:translate-x-0.5 shrink-0" />
                          </button>
                        ))}
                      </div>
                    </div>
                  )}"""

if old_body_end in content:
    content = content.replace(old_body_end, new_body_end)
    print("Added Suggested Questions to Welcome Card successfully!")
else:
    print("WARNING: Could not find old_body_end!")

# 6. Update Provenance footer
old_provenance = """                  <div className="flex items-center justify-between text-[9px] font-mono text-slate-400 pt-1">
                    <span>Single Source of Truth: MongoDB Master</span>
                    <span>{msg.timestamp}</span>
                  </div>"""

new_provenance = """                  <div className="flex items-center justify-between text-[9px] font-mono text-slate-400 pt-1">
                    <span>
                      {msg.sources && msg.sources.length > 0 
                        ? 'Single Source of Truth: Verified Gazette Master' 
                        : (msg.id === 'welcome' 
                            ? "Namaste! I'm Sakhi. What would you like help with today?" 
                            : 'AI Assistant • Sanchay')}
                    </span>
                    <span>{msg.timestamp}</span>
                  </div>"""

if old_provenance in content:
    content = content.replace(old_provenance, new_provenance)
    print("Updated Provenance line successfully!")
else:
    print("WARNING: Could not find old_provenance!")

# 7. Update bottom permanent disclaimer
old_disclaimer = """          <p className="text-[9px] font-mono text-slate-400 text-center mt-2">
            {t('footer.disclaimer', 'Educational guidance grounded in Government of India gazettes.')}
          </p>"""

new_disclaimer = """          <p className="text-[9.5px] font-mono text-slate-400 text-center mt-2 leading-tight">
            {t('footer.disclaimer', 'Educational guidance and planning purposes. Independent of financial intermediaries.')}
          </p>"""

if old_disclaimer in content:
    content = content.replace(old_disclaimer, new_disclaimer)
    print("Updated footer disclaimer successfully!")
else:
    print("WARNING: Could not find old_disclaimer!")

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("Updated SakhiChatPanel.jsx successfully!")

