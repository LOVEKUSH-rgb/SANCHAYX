import fs from 'fs';

const file = 'c:/Users/lovek/OneDrive/clonesanchay/SANCHAY/src/components/assistant/SakhiChatPanel.jsx';
let content = fs.readFileSync(file, 'utf8');

const additionalPrompts = `,
  FinancialHealth: {
    en: [
      { label: '50/30/20 Rule', prompt: 'Explain the 50/30/20 budget rule for savings' },
      { label: 'Emergency Fund', prompt: 'Why is an emergency fund important before investing?' },
      { label: 'Improve Health Score', prompt: 'How can I improve my financial health resilience score?' },
      { label: 'Schemes for Budget', prompt: 'What verified government schemes fit my monthly savings capacity?' },
    ],
    hi: [
      { label: '50/30/20 नियम', prompt: 'बचत के लिए 50/30/20 बजट नियम क्या है?' },
      { label: 'इमरजेंसी फंड', prompt: 'निवेश से पहले आपातकालीन निधि (इमरजेंसी फंड) क्यों जरूरी है?' },
      { label: 'हेल्थ स्कोर सुधारें', prompt: 'मैं अपना वित्तीय स्वास्थ्य स्कोर कैसे सुधार सकता हूँ?' },
      { label: 'बजट के अनुसार योजनाएं', prompt: 'मेरी मासिक बचत क्षमता के अनुसार कौन सी सरकारी योजनाएं उपयुक्त हैं?' },
    ],
    mr: [
      { label: '50/30/20 नियम', prompt: 'बचतीसाठी 50/30/20 बजेट नियम काय आहे?' },
      { label: 'आपत्कालीन निधी', prompt: 'गुंतवणुकीपूर्वी आपत्कालीन निधी का महत्त्वाचा आहे?' },
      { label: 'हेल्थ स्कोअर सुधारा', prompt: 'मी माझा आर्थिक आरोग्य स्कोअर कसा सुधारू शकतो?' },
      { label: 'बजेटनुसार योजना', prompt: 'माझ्या मासिक बचतीनुसार कोणत्या सरकारी योजना योग्य आहेत?' },
    ],
    bn: [
      { label: '৫০/৩০/২০ নিয়ম', prompt: 'সঞ্চয়ের জন্য ৫০/৩০/২০ বাজেট নিয়ম কী?' },
      { label: 'জরুরি তহবিল', prompt: 'বিনিয়োগের আগে জরুরি তহবিল কেন গুরুত্বপূর্ণ?' },
      { label: 'স্বাস্থ্য স্কোর বৃদ্ধি', prompt: 'আমি কীভাবে আমার আর্থিক রেজিলিয়েন্স স্কোর উন্নত করতে পারি?' },
      { label: 'বাজেট অনুযায়ী স্কিম', prompt: 'আমার মাসিক সঞ্চয় ক্ষমতা অনুযায়ী কোন সরকারি স্কিমগুলি উপযুক্ত?' },
    ],
    te: [
      { label: '50/30/20 నియమం', prompt: 'పొదుపు కోసం 50/30/20 బడ్జెట్ నియమం ఏమిటి?' },
      { label: 'ఎమర్జెన్సీ ఫండ్', prompt: 'పెట్టుబడి పెట్టే ముందు అత్యవసర నిధి ఎందుకు ముఖ్యమైనది?' },
      { label: 'హెల్త్ స్కోర్ మెరుగుదల', prompt: 'నేను నా ఆర్థిక స్థితి స్కోర్‌ను ఎలా మెరుగుపరచుకోవచ్చు?' },
      { label: 'బడ్జెట్ పథకాలు', prompt: 'నా నెలవారీ పొదుపు సామర్థ్యానికి ఏ ప్రభుత్వ పథకాలు సరిపోతాయి?' },
    ]
  },
  Goal: {
    en: [
      { label: 'Schemes for My Goal', prompt: 'Which verified schemes are best for my financial goal?' },
      { label: 'How Compounding Works', prompt: 'How does compound interest help grow my savings corpus?' },
      { label: 'Target Feasibility', prompt: 'How do I know if my financial goal is achievable?' },
      { label: 'Safe Savings Options', prompt: 'What are the safest government-backed options for my milestone?' },
    ],
    hi: [
      { label: 'लक्ष्य के लिए योजनाएं', prompt: 'मेरे वित्तीय लक्ष्य के लिए कौन सी सरकारी योजनाएं सबसे अच्छी हैं?' },
      { label: 'चक्रवृद्धि ब्याज', prompt: 'चक्रवृद्धि ब्याज मेरे बचत कोष को बढ़ाने में कैसे मदद करता है?' },
      { label: 'लक्ष्य की संभावना', prompt: 'मुझे कैसे पता चलेगा कि मेरा वित्तीय लक्ष्य प्राप्त करने योग्य है?' },
      { label: 'सुरक्षित विकल्प', prompt: 'मेरे लक्ष्य के लिए सबसे सुरक्षित सरकारी गारंटीकृत विकल्प कौन से हैं?' },
    ],
    mr: [
      { label: 'ध्येयासाठी योजना', prompt: 'माझ्या आर्थिक ध्येयासाठी कोणत्या सरकारी योजना सर्वोत्तम आहेत?' },
      { label: 'चक्रवाढ व्याज', prompt: 'चक्रवाढ व्याज माझी बचत वाढवण्यासाठी कशी मदत करते?' },
      { label: 'ध्येय साध्यता', prompt: 'माझे आर्थिक ध्येय साध्य करण्यायोग्य आहे हे कसे समजेल?' },
      { label: 'सुरक्षित पर्याय', prompt: 'माझ्या ध्येयासाठी सर्वात सुरक्षित सरकारी पर्याय कोणते आहेत?' },
    ],
    bn: [
      { label: 'লক্ষ্যের জন্য স্কিম', prompt: 'আমার আর্থিক লক্ষ্যের জন্য সেরা সরকারি স্কিম কোনগুলি?' },
      { label: 'চক্রবৃদ্ধি সুদ', prompt: 'চক্রবৃদ্ধি সুদ কীভাবে আমার সঞ্চয় তহবিল বৃদ্ধিতে সাহায্য করে?' },
      { label: 'লক্ষ্য সম্ভাব্যতা', prompt: 'আমার আর্থিক লক্ষ্য অর্জনযোগ্য কিনা তা কীভাবে বুঝব?' },
      { label: 'নিরাপদ সঞ্চয়', prompt: 'আমার লক্ষ্যের জন্য সবচেয়ে নিরাপদ সরকারি বিকল্প কী?' },
    ],
    te: [
      { label: 'లక్ష్యానికి పథకాలు', prompt: 'నా ఆర్థిక లక్ష్యానికి ఏ ప్రభుత్వ పథకాలు ఉత్తమమైనవి?' },
      { label: 'చక్రవడ్డీ విధానం', prompt: 'చక్రవడ్డీ నా పొదుపును పెంచడంలో ఎలా సహాయపడుతుంది?' },
      { label: 'లక్ష్య సాధ్యత', prompt: 'నా ఆర్థిక లక్ష్యం సాధించదగినదా అని ఎలా తెలుసుకోవాలి?' },
      { label: 'సురక్షిత ఎంపికలు', prompt: 'నా లక్ష్యం కోసం అత్యంత సురక్షితమైన ప్రభుత్వ ఎంపికలు ఏమిటి?' },
    ]
  }`;

const targetCrlf = '    ]\r\n  }\r\n};';
const targetLf = '    ]\n  }\n};';

if (content.includes(targetCrlf)) {
  content = content.replace(targetCrlf, '    ]\r\n  }' + additionalPrompts.replace(/\n/g, '\r\n') + '\r\n};');
  console.log('Added prompts (CRLF)');
} else if (content.includes(targetLf)) {
  content = content.replace(targetLf, '    ]\n  }' + additionalPrompts + '\n};');
  console.log('Added prompts (LF)');
} else {
  console.log('Target NOT found');
}

fs.writeFileSync(file, content, 'utf8');

