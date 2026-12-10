import re

path = 'SANCHAY/src/services/sakhiLocalResponder.js'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

old_block = '''  // 7d. Milestone Goals (Laptop, Bike, Gadget, Vehicle, Timeline)
  const isMilestoneTopic = /laptop|bike|car|scooter|phone|mobile|gadget|vehicle|milestone|लॅपटॉप|लैपटॉप|बाईक|बाइक|গ্যাজেট|ల్యాప్‌టాప్|బైక్|feasibility|afford|shortfall/i.test(q);
  if (isMilestoneTopic) {
    return {
      id: `s-local-${Date.now()}`,
      sender: 'sakhi',
      text: COACH_MILESTONE_TEXTS[effectiveLang] || COACH_MILESTONE_TEXTS.en,
      intent: 'FINANCIAL_COACH',
      sources: COACH_SOURCES,
      guardrailApplied: false,
      suggestedPrompts: [
        'Explain the 50/30/20 budget rule',
        'What is an SIP?',
        'How does compounding work?',
        'Back to Budget Planner'
      ],
      actionButtons: COACH_ACTION_BUTTONS,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };
  }'''

new_block = '''  // 7d. Milestone Goals (Laptop, Bike, Gadget, Vehicle, Timeline)
  const isMilestoneTopic = /laptop|bike|car|scooter|phone|mobile|gadget|vehicle|milestone|लॅपटॉप|लैपटॉप|बाईक|बाइक|গ্যাজেট|ల్యాప్‌టాప్|బైక్|feasibility|afford|shortfall/i.test(q);
  if (isMilestoneTopic) {
    const hasExplicitAmount = /₹?\\s*[\\d]+(?:,[\\d]+)*(?:\\s*(?:k|lakhs?|lakh|हजार|लाख))?|\\b\\d{4,7}\\b/i.test(q);
    const hasTimeframe = /year|month|saal|mahine|साल|माह|वर्ष|महिने|বছর|মাস|సంవత్సర|నెల/i.test(q);

    if (!hasExplicitAmount) {
      // Missing target amount: ask for target price instead of assuming 70,000 or any default
      const askTexts = {
        hinglish: hasTimeframe
          ? `Bike ke liye saving shuru karna ek bohot accha goal hai! Aap kis budget ya price ki bike lene ki soch rahe hain (aapka target amount kitna hai)?`
          : `Bike ke liye saving shuru karna ek bohot accha goal hai! Aap kis budget ya price ki bike lene ki soch rahe hain (aapka target amount kitna hai), aur aap ise kitne samay (mahine ya saal) mein kharidna chahte hain?`,
        hi: hasTimeframe
          ? `बाइक के लिए बचत शुरू करना एक बहुत ही बढ़िया लक्ष्य है! सटीक बचत योजना बनाने के लिए, आप किस बजट या अनुमानित कीमत की बाइक खरीदना चाहते हैं (आपका टारगेट अमाउंट कितना है)?`
          : `बाइक के लिए बचत शुरू करना एक बहुत ही बढ़िया लक्ष्य है! सटीक बचत योजना बनाने के लिए, आप किस बजट या अनुमानित कीमत की बाइक खरीदना चाहते हैं (आपका टारगेट अमाउंट कितना है), और आपका लक्ष्य इसे कितने समय (महीने या साल) में खरीदने का है?`,
        en: hasTimeframe
          ? `Planning to save for a bike is a fantastic milestone! To calculate your exact monthly savings contribution, what is your estimated budget or target price for the bike?`
          : `Planning to save for a bike is a fantastic milestone! To calculate your exact monthly savings contribution, what is your estimated budget or target price for the bike, and in what timeframe (months or years) do you plan to buy it?`,
        mr: `बाईकसाठी बचत करणे हे एक उत्तम उद्दिष्ट आहे! अचूक नियोजन करण्यासाठी, आपले अंदाजे बजेट (किंमत) किती आहे आणि किती कालावधीत आपल्याला ही बाईक खरेदी करायची आहे?`,
        bn: `বাইকের জন্য সঞ্চয় শুরু করা একটি দারুণ লক্ষ্য! সঠিক পরিকল্পনা তৈরি করতে, বাইকটির আনুমানিক বাজেট (টার্গেট মূল্য) কত এবং কত সময়ের মধ্যে আপনি এটি কিনতে চান?`,
        te: `బైక్ కోసం పొదుపు చేయడం చాలా మంచి లక్ష్యం! ఖచ్చితమైన ప్రణాళిక కోసం, మీ అంచనా బడ్జెట్ ఎంత మరియు ఎంత కాలంలో దీనిని కొనుగోలు చేయాలనుకుంటున్నారు?`
      };

      return {
        id: `s-local-${Date.now()}`,
        sender: 'sakhi',
        text: askTexts[effectiveLang] || askTexts.en,
        intent: 'GOAL_FEASIBILITY',
        sources: COACH_SOURCES,
        guardrailApplied: false,
        suggestedPrompts: [
          '₹80,000 in 1 year',
          '₹1,00,000 in 2 years',
          '₹60,000 in 6 months',
          'Back to Budget Planner'
        ],
        actionButtons: COACH_ACTION_BUTTONS,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      };
    }

    if (!hasTimeframe) {
      // Amount is known, but timeframe is missing
      const tfTexts = {
        hinglish: `Aapka target amount note kar liya gaya hai! Is goal ke liye exact monthly savings calculate karne ke liye, aapka target timeframe kitna hai (aap ise kitne mahine ya saal mein achieve karna chahte hain)?`,
        hi: `आपकी लक्ष्य राशि नोट कर ली गई है! सटीक मासिक बचत की गणना करने के लिए, आपका लक्ष्य इसे कितने समय (महीने या साल) में हासिल करने का है?`,
        en: `Your target amount has been noted! To calculate your exact required monthly savings, what is your target timeframe (how many months or years do you have to reach this goal)?`,
        mr: `आपली लक्ष्य रक्कम नोंदवली गेली आहे! मासिक बचत काढण्यासाठी, आपला कालावधी (महिने किंवा वर्ष) किती आहे?`,
        bn: `আপনার লক্ষ্য মূল্য নথিভুক্ত করা হয়েছে! মাসিক সঞ্চয় হিসাব করতে, আপনার সময়সীমা কত (কত মাস বা বছর)?`,
        te: `మీ లక్ష్య మొత్తం నమోదు చేయబడింది! ఖచ్చితమైన నెలవారీ పొదుపు లెక్కించడానికి, మీరు ఎంత కాలంలో కొనుగోలు చేయాలనుకుంటున్నారు?`
      };

      return {
        id: `s-local-${Date.now()}`,
        sender: 'sakhi',
        text: tfTexts[effectiveLang] || tfTexts.en,
        intent: 'GOAL_FEASIBILITY',
        sources: COACH_SOURCES,
        guardrailApplied: false,
        suggestedPrompts: [
          'In 1 year',
          'In 2 years',
          'In 6 months',
          'Back to Budget Planner'
        ],
        actionButtons: COACH_ACTION_BUTTONS,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      };
    }

    return {
      id: `s-local-${Date.now()}`,
      sender: 'sakhi',
      text: COACH_MILESTONE_TEXTS[effectiveLang] || COACH_MILESTONE_TEXTS.en,
      intent: 'FINANCIAL_COACH',
      sources: COACH_SOURCES,
      guardrailApplied: false,
      suggestedPrompts: [
        'Explain the 50/30/20 budget rule',
        'What is an SIP?',
        'How does compounding work?',
        'Back to Budget Planner'
      ],
      actionButtons: COACH_ACTION_BUTTONS,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };
  }'''

if old_block in content:
    content = content.replace(old_block, new_block)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Updated sakhiLocalResponder.js milestone handling successfully!")
else:
    print("WARNING: Could not find old_block in sakhiLocalResponder.js")

