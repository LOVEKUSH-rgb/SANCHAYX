/**
 * SANCHAY Content Localizer Layer
 * Provides full dynamic and catalog content localization for all 5 constitutionally backed languages:
 * 1. en - English
 * 2. hi - Hindi (हिन्दी)
 * 3. mr - Marathi (मराठी)
 * 4. bn - Bengali (বাংলা)
 * 5. te - Telugu (తెలుగు)
 *
 * ARCHITECTURAL PRINCIPLE:
 * Existing Verified Data -> Language Layer -> Selected Language -> User-Facing Content.
 * Deterministic database fields, IDs, UINs, Plan Numbers, and URLs remain strictly preserved.
 */

// Category Localization Dict
export const CATEGORY_NAMES = {
  all: { en: 'All Schemes', hi: 'सभी योजनाएं', mr: 'सर्व योजना', bn: 'সকল স্কিম', te: 'అన్ని పథకాలు' },
  savings: { en: 'Savings', hi: 'बचत योजनाएं', mr: 'बचत योजना', bn: 'সঞ্চয় স্কিম', te: 'పొదుపు పథకాలు' },
  pension: { en: 'Pension & Retirement', hi: 'पेंशन और सेवानिवृत्ति', mr: 'पेन्शन आणि निवृत्ती', bn: 'পেনশন ও অবসর', te: 'పెన్షన్ మరియు రిటైర్మెంట్' },
  protection: { en: 'Protection & Insurance', hi: 'सुरक्षा और बीमा', mr: 'सुरक्षा आणि विमा', bn: 'সুরক্ষা ও বীমা', te: 'రక్షణ మరియు బీమా' },
  education: { en: 'Education & Scholarship', hi: 'शिक्षा और छात्रवृत्ति', mr: 'शिक्षण आणि शिष्यवृत्ती', bn: 'শিক্ষা ও বৃত্তি', te: 'విద్య మరియు స్కాలర్‌షిప్' },
  women: { en: 'Women & Girls', hi: 'महिला और बालिका', mr: 'महिला आणि मुली', bn: 'নারী ও কন্যা সন্তান', te: 'మహిళలు మరియు బాలికలు' },
  agriculture: { en: 'Farmers & Agriculture', hi: 'किसान और कृषि', mr: 'शेतकरी आणि शेती', bn: 'কৃষক ও কৃষি', te: 'రైతులు మరియు వ్యవసాయం' },
  health: { en: 'Healthcare & Medical', hi: 'स्वास्थ्य और चिकित्सा', mr: 'आरोग्य आणि वैद्यकीय', bn: 'স্বাস্থ্যসেবা ও চিকিৎসা', te: 'ఆరోగ్య సంరక్షణ మరియు వైద్య' },
  housing: { en: 'Housing', hi: 'आवास योजना', mr: 'गृहनिर्माण योजना', bn: 'আবাসন স্কিম', te: 'గృహ నిర్మాణ పథకం' },
  employment: { en: 'Employment & Skill', hi: 'रोजगार और कौशल विकास', mr: 'रोजगार आणि कौशल्य विकास', bn: 'কর্মসংস্থান ও দক্ষতা উন্নয়ন', te: 'ఉపాధి మరియు నైపుణ్యాభివృద్ధి' },
  social_security: { en: 'Social Security', hi: 'सामाजिक सुरक्षा', mr: 'सामाजिक सुरक्षा', bn: 'সামাজিক সুরক্ষা', te: 'సామాజిక భద్రత' },
  business: { en: 'Business & MSME', hi: 'व्यापार और एमएसएमई', mr: 'व्यवसाय आणि एमएसएमई', bn: 'ব্যবসা ও এমএসएमই', te: 'వ్యాపారం మరియు ఎంఎస్‌ఎంఈ' },
  financial_inclusion: { en: 'Financial Inclusion', hi: 'वित्तीय समावेशन', mr: 'वित्तीय समावेशन', bn: 'আর্থিক অন্তর্ভুক্তি', te: 'ఆర్థిక సమ్మిళితం' },
  Endowment: { en: 'Endowment Assurance', hi: 'बंदोबस्ती बीमा (Endowment)', mr: 'एंडॉवमेंट विमा', bn: 'এনডাউমেন্ট পলিসি', te: 'ఎండోమెంట్ అస్యూరెన్స్' },
  'Whole Life': { en: 'Whole Life Assurance', hi: 'आजीवन बीमा (Whole Life)', mr: 'संपूर्ण जीवन विमा', bn: 'আজীবন বীমা', te: 'జీవితాంతం బీమా' },
  'Money Back': { en: 'Money Back Plan', hi: 'मनी बैक योजना', mr: 'मनी बॅक प्लॅन', bn: 'মানি ব্যাক প্ল্যান', te: 'మనీ బ్యాక్ ప్లాన్' },
  Term: { en: 'Term Assurance', hi: 'टर्म इंश्योरेंस (सुरक्षा)', mr: 'टर्म इन्शुरन्स', bn: 'টার্ম ইন্স্যুরেন্স', te: 'టర్మ్ అస్యూరెన్స్' },
  Pension: { en: 'Pension & Annuity', hi: 'पेंशन एवं वार्षिकी', mr: 'पेन्शन आणि अॅन्युइटी', bn: 'পেনশন ও বার্ষিকী', te: 'పెన్షన్ మరియు యాన్యుటీ' },
  ULIP: { en: 'Unit Linked (ULIP)', hi: 'यूनिट लिंक्ड (ULIP)', mr: 'युनिट लिंक्ड प्लॅन', bn: 'ইউনিট লিংকড (ULIP)', te: 'యూనిట్ లింక్డ్ (యూలిప్)' },
  Micro: { en: 'Micro Insurance', hi: 'सूक्ष्म बीमा (Micro)', mr: 'मायक्रो इन्शुरन्स', bn: 'মাইক্রো ইন্স্যুরেন্স', te: 'మైక్రో ఇన్సూరెన్స్' }
};

export const BENEFIT_TYPE_NAMES = {
  completely_free: {
    en: '100% Free Benefit',
    hi: '100% निःशुल्क लाभ',
    mr: '१००% मोफत लाभ',
    bn: '১০০% বিনামূল্যের সুবিধা',
    te: '100% ఉచిత ప్రయోజనం'
  },
  free_training: {
    en: 'Free Skill Training',
    hi: 'निःशुल्क कौशल प्रशिक्षण',
    mr: 'मोफत कौशल्य प्रशिक्षण',
    bn: 'বিনামূল্যে দক্ষতা প্রশিক্ষণ',
    te: 'ఉచిత నైపుణ్య శిక్షణ'
  },
  free_coaching: {
    en: 'Free Competitive Coaching',
    hi: 'निःशुल्क प्रतियोगी कोचिंग',
    mr: 'मोफत स्पर्धा परीक्षा कोचिंग',
    bn: 'বিনামূল্যে প্রতিযোগিতামূলক কোচিং',
    te: 'ఉచిత పోటీ పరీక్షల కోచింగ్'
  },
  subsidy: {
    en: 'Government Financial Subsidy',
    hi: 'सरकारी वित्तीय सब्सिडी',
    mr: 'सरकारी आर्थिक अनुदान (सबसिडी)',
    bn: 'সরকারি আর্থিক ভর্তুকি',
    te: 'ప్రభుత్వ ఆర్థిక సబ్సిడీ'
  },
  scholarship: {
    en: 'Direct Scholarship',
    hi: 'प्रत्यक्ष छात्रवृत्ति',
    mr: 'थेट शिष्यवृत्ती',
    bn: 'সরাসরি সরকারি বৃত্তি',
    te: 'ప్రత్యక్ష స్కాలర్‌షిప్'
  },
  cashless_treatment: {
    en: 'Cashless Healthcare Treatment',
    hi: 'कैशलेस स्वास्थ्य उपचार',
    mr: 'कॅशलेस आरोग्य उपचार',
    bn: 'ক্যাশলেস স্বাস্থ্যসেবা চিকিৎসা',
    te: 'క్యాష్‌లెస్‌ ఆరోగ్య చికిత్స'
  }
};

// Common Content Translations dictionary
const COMMON_TRANSLATIONS = {
  verified_source: {
    en: 'VERIFIED SOURCE',
    hi: 'सत्यापित आधिकारिक स्रोत',
    mr: 'सत्यापित अधिकृत स्रोत',
    bn: 'যাচাইকৃত অফিসিয়াল উৎস',
    te: 'ధృవీకరించబడిన అధికారిక మూలం'
  },
  sovereign_safe: {
    en: 'Sovereign Safe',
    hi: 'सरकारी गारंटी',
    mr: 'सार्वभौम हमी',
    bn: 'সরকারি গ্যারান্টিযুক্ত',
    te: 'సార్వభౌమ హామీ'
  },
  benefit_return: {
    en: 'Benefit / Return',
    hi: 'लाभ / रिटर्न',
    mr: 'लाभ / परतावा',
    bn: 'সুবিধা / রিটার্ন',
    te: 'ప్రయోజనం / రాబడి'
  },
  authority: {
    en: 'Authority',
    hi: 'प्राधिकरण / मंत्रालय',
    mr: 'प्राधिकरण',
    bn: 'কর্তৃপক্ষ',
    te: 'ప్రాధికార సంస్థ'
  },
  verified_date: {
    en: 'Verified Date',
    hi: 'सत्यापन तिथि',
    mr: 'पडताळणी दिनांक',
    bn: 'যাচাইয়ের তারিখ',
    te: 'ధృవీకరించబడిన తేదీ'
  },
  view_details: {
    en: 'View Details',
    hi: 'पूरा विवरण देखें',
    mr: 'सविस्तर माहिती पहा',
    bn: 'সম্পূর্ণ বিবরণ দেখুন',
    te: 'పూర్తి వివరాలు చూడండి'
  },
  official_details: {
    en: 'Official Details',
    hi: 'आधिकारिक पोर्टल',
    mr: 'अधिकृत पोर्टल',
    bn: 'অফিসিয়াল পোর্টাল',
    te: 'అధికారిక పోర్టల్'
  },
  official_source_authority: {
    en: 'Official Authority Source:',
    hi: 'आधिकारिक स्रोत प्राधिकरण:',
    mr: 'अधिकृत स्रोत प्राधिकरण:',
    bn: 'অফিসিয়াল উৎস কর্তৃপক্ষ:',
    te: 'అధికారిక మూల ప్రాధికార సంస్థ:'
  },
  official_scheme_parameters: {
    en: 'Official Scheme Parameters',
    hi: 'आधिकारिक योजना पैरामीटर',
    mr: 'अधिकृत योजना निकष',
    bn: 'অফিসিয়াল স্কিম প্যারামিটারসমূহ',
    te: 'అధికారిక పథక పారామితులు'
  },
  what_you_get: {
    en: 'What You Get / Benefit Entitlement',
    hi: 'आपको क्या मिलेगा / मुख्य लाभ',
    mr: 'तुम्हाला काय मिळेल / मुख्य लाभ',
    bn: 'আপনি যা পাবেন / প্রধান সুবিধা',
    te: 'మీకు ఏమి లభిస్తుంది / ప్రధాన ప్రయోజనం'
  },
  who_can_apply: {
    en: 'Who Can Apply / Statutory Eligibility',
    hi: 'कौन आवेदन कर सकता है / वैधानिक पात्रता',
    mr: 'कोण अर्ज करू शकते / वैधानिक पात्रता',
    bn: 'কারা আবেদন করতে পারেন / সংবিধিবদ্ধ योग्यता',
    te: 'ఎవరు దరఖాస్తు చేసుకోవచ్చు / చట్టబద్ధమైన అర్హత'
  },
  required_documents: {
    en: 'Required Documents & Verification Proofs',
    hi: 'आवश्यक दस्तावेज एवं सत्यापन प्रमाण',
    mr: 'आवश्यक कागदपत्रे आणि पडताळणी पुरावे',
    bn: 'প্রয়োজনীয় কাগজপত্র ও যাচাইকরণ প্রমাণ',
    te: 'అవసరమైన పత్రాలు మరియు ధృవీకరణ రుజువులు'
  },
  application_mode_procedure: {
    en: 'Application Mode & Procedure',
    hi: 'आवेदन प्रक्रिया और दिशा-निर्देश',
    mr: 'अर्ज करण्याची पद्धत आणि प्रक्रिया',
    bn: 'আবেদন পদ্ধতি ও নির্দেশিকা',
    te: 'దరఖాస్తు విధానం మరియు ప్రక్రియ'
  },
  active_verified: {
    en: 'Active & Verified',
    hi: 'सक्रिय एवं सत्यापित',
    mr: 'सक्रिय आणि सत्यापित',
    bn: 'সক্রিয় ও যাচাইকৃত',
    te: 'యాక్టివ్ మరియు ధృవీకరించబడింది'
  },
  central_govt: {
    en: 'Central Government',
    hi: 'केंद्र सरकार (Central)',
    mr: 'केंद्र शासन (Central)',
    bn: 'কেন্দ্রীয় সরকার (Central)',
    te: 'కేంద్ర ప్రభుత్వం (Central)'
  },
  state_govt: {
    en: 'State Government',
    hi: 'राज्य सरकार (State)',
    mr: 'राज्य शासन (State)',
    bn: 'রাজ্য সরকার (State)',
    te: 'రాష్ట్ర ప్రభుత్వం (State)'
  },
  apply_on_portal: {
    en: 'Apply on Official Portal',
    hi: 'आधिकारिक पोर्टल पर आवेदन करें',
    mr: 'अधिकृत पोर्टलवर अर्ज करा',
    bn: 'অফিসিয়াল পোর্টালে আবেদন করুন',
    te: 'అధికారిక పోర్టల్‌లో దరఖాస్తు చేయండి'
  },
  check_eligibility_title: {
    en: 'Check Statutory Eligibility',
    hi: 'वैधानिक पात्रता जांचें',
    mr: 'वैधानिक पात्रता तपासा',
    bn: 'সংবিধিবদ্ধ যোগ্যতা যাচাই করুন',
    te: 'చట్టబద్ధమైన అర్హతను తనిఖీ చేయండి'
  },
  lic_plan_features: {
    en: 'Key Features & Highlights',
    hi: 'मुख्य विशेषताएं और लाभ',
    mr: 'प्रमुख वैशिष्ट्ये आणि फायदे',
    bn: 'মূল বৈশিষ্ট্য ও সুবিধাসমূহ',
    te: 'ముఖ్య లక్షణాలు మరియు ప్రయోజనాలు'
  },
  lic_death_benefit: {
    en: 'Death Benefit Coverage',
    hi: 'मृत्यु हितलाभ (Death Benefit)',
    mr: 'मृत्यू लाभ (Death Benefit)',
    bn: 'মৃত্যু সুবিধা (Death Benefit)',
    te: 'మరణ ప్రయోజనం (Death Benefit)'
  },
  lic_maturity_benefit: {
    en: 'Maturity Benefit',
    hi: 'परिपक्वता हितलाभ (Maturity Benefit)',
    mr: 'परिपक्वता लाभ (Maturity Benefit)',
    bn: 'মেয়াদপূর্তি সুবিধা (Maturity Benefit)',
    te: 'మెచ్యూరిటీ ప్రయోజనం (Maturity Benefit)'
  },
  lic_eligibility_rules: {
    en: 'Eligibility & Entry Age Rules',
    hi: 'प्रवेश आयु एवं पात्रता नियम',
    mr: 'प्रवेश वय आणि पात्रता नियम',
    bn: 'প্রবেশের বয়স ও যোগ্যতার নিয়ম',
    te: 'ప్రవేశ వయస్సు మరియు అర్హత నియమాలు'
  },
  lic_policy_terms: {
    en: 'Policy Term & Premium Rules',
    hi: 'पॉलिसी अवधि एवं प्रीमियम शर्तें',
    mr: 'पॉलिसी मुदत आणि प्रीमियम नियम',
    bn: 'পলিসির মেয়াদ ও প্রিমিয়াম সংক্রান্ত নিয়ম',
    te: 'పాలసీ కాలవ్యవధి మరియు ప్రీమియం నిబంధనలు'
  },
  lic_official_brochure: {
    en: 'Official LIC Brochure',
    hi: 'आधिकारिक एलआईसी विवरणिका (Brochure)',
    mr: 'अधिकृत एलआयसी माहितीपत्रक',
    bn: 'অফিসিয়াল এলআইসি বিবরণী',
    te: 'అధికారిక ఎల్‌ఐసీ బ్రోచర్'
  }
};

// Flagship Scheme Localized Content Map
const SCHEME_LOCALIZATIONS = {
  ppf_001: {
    name: {
      hi: 'पब्लिक प्रोविडेंट फंड (PPF)',
      mr: 'पब्लिक प्रॉव्हिडंट फंड (PPF)',
      bn: 'পাবলিক প্রভিডেন্ট ফান্ড (PPF)',
      te: 'పబ్లిక్ ప్రావిడెంట్ ఫండ్ (PPF)'
    },
    description: {
      hi: '15 वर्ष का दीर्घकालिक संप्रभु बचत खाता जो वार्षिक 7.1% गारंटीड कर-मुक्त चक्रवृद्धि ब्याज और धारा 80C के तहत पूर्ण EEE कर छूट प्रदान करता है।',
      mr: '१५ वर्षांचे दीर्घकालीन सरकारी बचत खाते, जे वार्षिक ७.१% हमीदार करमुक्त चक्रवाढ व्याज आणि कलम 80C अंतर्गत पूर्ण EEE कर सवलत देते.',
      bn: '১৫ বছরের দীর্ঘমেয়াদী সরকারি সঞ্চয় অ্যাকাউন্ট, যা বার্ষিক ৭.১% নিশ্চিত কর-মুক্ত চক্রবৃদ্ধি সুদ এবং ধারা 80C-এর অধীনে সম্পূর্ণ EEE কর ছাড় প্রদান করে।',
      te: '15 సంవత్సరాల దీర్ఘకాలిక ప్రభుత్వ పొదుపు ఖాతా, ఇది వార్షికంగా 7.1% హామీతో కూడిన పన్ను రహిత చక్రవడ్డీ మరియు సెక్షన్ 80C క్రింద పూర్తి EEE పన్ను మినహాయింపును అందిస్తుంది.'
    },
    eligibility: {
      hi: 'सभी भारतीय निवासी नागरिक। प्रति व्यक्ति एक खाता अनुमत।',
      mr: 'सर्व भारतीय रहिवासी नागरिक. एका व्यक्तीसाठी एकच खाते अनुज्ञेय.',
      bn: 'সকল ভারতীয় বাসিন্দা নাগরিক। প্রতি ব্যক্তির জন্য একটি অ্যাকাউন্ট অনুমোদিত।',
      te: 'భారతీయ పౌరులందరూ అర్హులు. ఒక వ్యక్తికి ఒక ఖాతా మాత్రమే అనుమతించబడుతుంది.'
    }
  },
  ssy_001: {
    name: {
      hi: 'सुकन्या समृद्धि योजना (SSY)',
      mr: 'सुकन्या समृद्धी योजना (SSY)',
      bn: 'সুকন্যা সমৃদ্ধি যোজনা (SSY)',
      te: 'సుకున్య సమృద్ధి యోజన (SSY)'
    },
    description: {
      hi: '10 वर्ष तक की बालिकाओं के लिए उच्च-उपज वाली सरकारी बचत योजना, जो बालिका शिक्षा और विवाह के लिए 8.2% गारंटीड ब्याज और पूर्ण धारा 80C EEE कर लाभ प्रदान करती है।',
      mr: '१० वर्षांखालील मुलींसाठी उच्च-परतावा देणारी शासकीय बचत योजना, जी मुलीचे शिक्षण व विवाहासाठी ८.२% हमीदार व्याज आणि पूर्ण 80C EEE कर सवलत देते.',
      bn: '১০ বছর পর্যন্ত কন্যা সন্তানদের জন্য উচ্চ-সুদের সরকারি সঞ্চয় প্রকল্প, যা কন্যার উচ্চশিক্ষা ও বিবাহের জন্য ৮.২% নিশ্চিত সুদ এবং ধারা 80C EEE কর ছাড় দেয়।',
      te: '10 సంవత్సరాల లోపు ఆడపిల్లల కోసం రూపొందించిన అధిక రాబడి ప్రభుత్వ పథకం, ఇది బాలికల విద్య మరియు వివాహం కొరకు 8.2% హామీ వడ్డీ మరియు పూర్తి సెక్షన్ 80C EEE పన్ను ప్రయోజనాన్ని అందిస్తుంది.'
    },
    eligibility: {
      hi: '10 वर्ष से कम आयु की बालिका के प्राकृतिक या कानूनी अभिभावक। प्रति परिवार अधिकतम 2 बालिकाओं के लिए।',
      mr: '१० वर्षांखालील मुलीचे पालक किंवा कायदेशीर संरक्षक. एका कुटुंबात जास्तीत जास्त २ मुलींसाठी.',
      bn: '১০ বছরের কম বয়সী কন্যা সন্তানের অভিভাবক। প্রতি পরিবারে সর্বোচ্চ ২ জন কন্যার জন্য।',
      te: '10 సంవత్సరాల కంటే తక్కువ వయస్సు గల బాలిక యొక్క తల్లిదండ్రులు లేదా సంరక్షకులు. ఒక కుటుంబానికి గరిష్టంగా ఇద్దరు ఆడపిల్లలకు మాత్రమే.'
    }
  },
  scss_001: {
    name: {
      hi: 'वरिष्ठ नागरिक बचत योजना (SCSS)',
      mr: 'ज्येष्ठ नागरिक बचत योजना (SCSS)',
      bn: 'সিনিয়র সিটিজেন সেভিংস স্কিম (SCSS)',
      te: 'సీనియర్ సిటిజన్స్ సేవింగ్స్ స్కీమ్ (SCSS)'
    },
    description: {
      hi: '60 वर्ष और उससे अधिक आयु के वरिष्ठ नागरिकों के लिए 8.2% वार्षिक तिमाही देय ब्याज वाली भारत सरकार की नियमित आय और पूंजी सुरक्षा योजना।',
      mr: '६० वर्षे आणि त्यावरील ज्येष्ठ नागरिकांसाठी ८.२% वार्षिक तिमाही देय व्याज देणारी केंद्र सरकारची नियमित उत्पन्न आणि भांडवल सुरक्षा योजना.',
      bn: '৬০ বছর বা তার বেশি বয়সী প্রবীণ নাগরিকদের জন্য ত্রৈমাসিক ৮.২% নিশ্চিত সুদ সহ নিয়মিত আয় এবং মূলধন সুরক্ষার সরকারি প্রকল্প।',
      te: '60 సంవత్సరాలు మరియు అంతకంటే ఎక్కువ వయస్సు ఉన్న సీనియర్ సిటిజన్ల కోసం త్రైమాసికానికి 8.2% హామీ వడ్డీతో కూడిన సురక్షిత ఆదాయ ప్రభుత్వ పథకం.'
    },
    eligibility: {
      hi: '60 वर्ष या उससे अधिक आयु के भारतीय नागरिक (VRS लेने वालों के लिए 55 वर्ष)।',
      mr: '६० वर्षे किंवा त्यावरील भारतीय नागरिक (VRS घेतलेल्यांसाठी ५५ वर्षे).',
      bn: '৬০ বছর বা তার বেশি বয়সী ভারতীয় নাগরিক (VRS প্রাপ্তদের ক্ষেত্রে ৫৫ বছর)।',
      te: '60 సంవత్సరాలు లేదా అంతకంటే ఎక్కువ వయస్సు గల భారతీయ పౌరులు (వీఆర్‌ఎస్ తీసుకున్నవారికి 55 ఏళ్లు).'
    }
  },
  apy_001: {
    name: {
      hi: 'अटल पेंशन योजना (APY)',
      mr: 'अटल पेन्शन योजना (APY)',
      bn: 'অটল পেনশন যোজনা (APY)',
      te: 'అటల్ పెన్షన్ యోజన (APY)'
    },
    description: {
      hi: 'असंगठित क्षेत्र के कामगारों के लिए सरकार द्वारा समर्थित गारंटीड पेंशन योजना, जो 60 वर्ष की आयु के बाद ₹1,000 से ₹5,000 प्रति माह आजीवन पेंशन प्रदान करती है।',
      mr: 'असंघटित क्षेत्रातील कामगारांसाठी केंद्र सरकारची हमीदार पेन्शन योजना, जी वयाच्या ६० वर्षांनंतर आजीवन ₹१,००० ते ₹५,००० मासिक पेन्शन देते.',
      bn: 'অসংগঠিত ক্ষেত্রের কর্মীদের জন্য সরকারি গ্যারান্টিযুক্ত পেনশন স্কিম, যা ৬০ বছর বয়সের পর আজীবন প্রতি মাসে ₹১,০০০ থেকে ₹৫,০০০ নিশ্চিত পেনশন প্রদান করে।',
      te: 'అసంఘటిత రంగ కార్మికుల కోసం ప్రభుత్వం హామీ ఇచ్చిన పెన్షన్ పథకం, ఇది 60 సంవత్సరాల తర్వాత జీవితాంతం నెలకు ₹1,000 నుండి ₹5,000 వరకు స్థిరమైన పెన్షన్‌ను అందిస్తుంది.'
    },
    eligibility: {
      hi: '18 से 40 वर्ष की आयु के सभी भारतीय नागरिक जिनका सक्रिय बचत बैंक खाता हो (आयकरदाता पात्र नहीं हैं)।',
      mr: '१८ ते ४० वयोगटातील सर्व भारतीय नागरिक ज्यांचे बचत बँक खाते आहे (आयकरदाते अपात्र).',
      bn: '১৮ থেকে ৪০ বছর বয়সী সকল ভারতীয় नागरिक যাদের সেভিংস ব্যাঙ্ক অ্যাকাউন্ট রয়েছে (আয়করদাতারা যোগ্য নন)।',
      te: '18 నుండి 40 సంవత్సరాల వయస్సు గల సేవింగ్స్ బ్యాంక్ ఖాతా కలిగిన భారతీయ పౌరులందరూ (ఆదాయపు పన్ను చెల్లించేవారు అర్హులు కారు).'
    }
  },
  pmkisan_001: {
    name: {
      hi: 'पीएम-किसान सम्मान निधि (PM-KISAN)',
      mr: 'पीएम-किसान सन्मान निधी (PM-KISAN)',
      bn: 'পিএম-কিসান সম্মান নিধি (PM-KISAN)',
      te: 'పీఎం-కిసాన్ సమ్మాన్ నిధి (PM-KISAN)'
    },
    description: {
      hi: 'पात्र किसान परिवारों को कृषि आवश्यकताओं के लिए ₹6,000 प्रति वर्ष की प्रत्यक्ष वित्तीय सहायता, जो ₹2,000 की तीन समान किस्तों में सीधे बैंक खाते में दी जाती है।',
      mr: 'पात्र शेतकरी कुटुंबांना शेतीच्या गरजांसाठी दरवर्षी ₹६,००० चे थेट आर्थिक सहाय्य, जे ₹२,००० च्या ३ समान हप्त्यांमध्ये थेट बँक खात्यात दिले जाते.',
      bn: 'যোগ্য কৃষক পরিবারগুলিকে কৃষিকাজের জন্য প্রতি বছর ₹৬,০০০ প্রত্যক্ষ আর্থিক সহায়তা, যা ₹২,০০০ টাকার তিনটি সমান কিস্তিতে সরাসরি ব্যাংক অ্যাকাউন্টে জমা হয়।',
      te: 'అర్హత కలిగిన రైతు కుటుంబాలకు వ్యవసాయ ఖర్చుల కొరకు సంవత్సరానికి ₹6,000 ప్రత్యక్ష ఆర్థిక సహాయం, ఇది ₹2,000 చొప్పున మూడు సమాన విడతలలో నేరుగా బ్యాంక్ ఖాతాలో జమ చేయబడుతుంది.'
    },
    eligibility: {
      hi: 'खेती योग्य भूमि रखने वाले सभी भूमिधारक किसान परिवार (संस्थागत भूमिधारक और उच्च आर्थिक स्थिति वाले अपात्र)।',
      mr: 'लागवडीयोग्य जमीन असलेले सर्व शेतकरी कुटुंबे (संस्थात्मक जमीनधारक आणि उच्च आर्थिक उत्पन्न गट वगळून).',
      bn: 'কৃষিযোগ্য জমির মালিক সকল কৃষক পরিবার (প্রাতিষ্ঠানিক ভূমির মালিক এবং উচ্চ আয়ের ব্যক্তিরা বাদে)।',
      te: 'సాగు భూమి కలిగిన రైతు కుటుంబాలన్నీ అర్హులు (సంస్థాగత భూ యజమానులు మరియు అధిక ఆదాయ వర్గాలు మినహా).'
    }
  },
  pmmvy_001: {
    name: {
      hi: 'प्रधानमंत्री मातृ वंदना योजना (PMMVY)',
      mr: 'प्रधानमंत्री मातृ वंदना योजना (PMMVY)',
      bn: 'প্রধানমন্ত্রী মাতৃ বন্দনা যোজনা (PMMVY)',
      te: 'ప్రధాన మంత్రి మాతృ వందన యోజన (PMMVY)'
    },
    description: {
      hi: 'गर्भवती महिलाओं और स्तनपान कराने वाली माताओं के स्वास्थ्य और पोषण सहायता के लिए प्रथम बच्चे पर ₹5,000 और दूसरी कन्या संतान पर ₹6,000 की प्रत्यक्ष डीबीटी नकद सहायता।',
      mr: 'गरोदर महिला आणि स्तनदा मातांच्या आरोग्य व पोषणासाठी पहिल्या अपत्यासाठी ₹५,००० आणि दुसऱ्या मुलीसाठी ₹६,००० चे थेट बँक खात्यात आर्थिक सहाय्य.',
      bn: 'গর্ভবতী মহিলা ও স্তন্যদানকারী মায়েদের স্বাস্থ্য এবং পুষ্টি সহায়তার জন্য প্রথম সন্তানের ক্ষেত্রে ₹৫,০০০ এবং দ্বিতীয় কন্যা সন্তানের ক্ষেত্রে ₹৬,০০০ সরাসরি ডিবিটি নগদ সহায়তা।',
      te: 'గర్భిణీలు మరియు పాలిచ్చే తల్లుల ఆరోగ్యం మరియు పోషకాహార సహాయం కోసం మొదటి కాన్పుకు ₹5,000 మరియు రెండవ సంతానం ఆడపిల్ల అయితే ₹6,000 ప్రత్యక్ష నగదు బదిలీ (DBT).'
    },
    eligibility: {
      hi: '19 वर्ष से अधिक आयु की गर्भवती महिलाएं और स्तनपान कराने वाली माताएं (सरकारी कर्मचारी अपात्र)।',
      mr: '१९ वर्षांपेक्षा जास्त वयाच्या गरोदर महिला व स्तनदा माता (शासकीय कर्मचारी वगळून).',
      bn: '১৯ বছর বা তার বেশি বয়সী গর্ভবতী ও স্তন্যদানকারী মায়েরা (সরকারি কর্মচারী ব্যতীত)।',
      te: '19 సంవత్సరాలు లేదా అంతకంటే ఎక్కువ వయస్సు ఉన్న గర్భిణీలు మరియు పాలిచ్చే తల్లులు (ప్రభుత్వ ఉద్యోగులు మినహా).'
    }
  },
  pmjjby_001: {
    name: {
      hi: 'प्रधानमंत्री जीवन ज्योति बीमा योजना (PMJJBY)',
      mr: 'प्रधानमंत्री जीवन ज्योती विमा योजना (PMJJBY)',
      bn: 'প্রধানমন্ত্রী জীবন জ্যোতি বীমা যোজনা (PMJJBY)',
      te: 'ప్రధాన మంత్రి జీవన్ జ్యోతి బీమా యోజన (PMJJBY)'
    },
    description: {
      hi: 'किसी भी कारण से मृत्यु होने पर केवल ₹436 प्रति वर्ष के किफायती प्रीमियम पर ₹2,00,000 का सरकारी गारंटीड जीवन बीमा कवर।',
      mr: 'कोणत्याही कारणास्तव मृत्यू झाल्यास केवळ ₹४३६ वार्षिक प्रीमियमवर ₹२,००,००० चे सरकारी जीवन विमा संरक्षण.',
      bn: 'যেকোনো কারণে মৃত্যুর ক্ষেত্রে বছরে মাত্র ₹৪৩৬ সাশ্রয়ী প্রিমিয়ামে ₹২,০০,০০০ সরকারি জীবন বীমা কভারেজ।',
      te: 'ఏ కారణం చేతనైనా మరణం సంభవిస్తే సంవత్సరానికి కేవలం ₹436 ప్రీమియంతో ₹2,00,000 ప్రభుత్వ హామీతో కూడిన జీవిత బీమా రక్షణ.'
    },
    eligibility: {
      hi: '18 से 50 वर्ष की आयु के सभी भारतीय बैंक खाताधारक।',
      mr: '१८ ते ५० वयोगटातील बँक खाते असलेले सर्व भारतीय नागरिक.',
      bn: '১৮ থেকে ৫০ বছর বয়সী ব্যাংক অ্যাকাউন্টধারী সকল ভারতীয় নাগরিক।',
      te: '18 నుండి 50 సంవత్సరాల వయస్సు గల బ్యాంక్ ఖాతా కలిగిన భారతీయ పౌరులందరూ.'
    }
  },
  pmsby_001: {
    name: {
      hi: 'प्रधानमंत्री सुरक्षा बीमा योजना (PMSBY)',
      mr: 'प्रधानमंत्री सुरक्षा विमा योजना (PMSBY)',
      bn: 'প্রধানমন্ত্রী সুরক্ষা বীমা যোজনা (PMSBY)',
      te: 'ప్రధాన మంత్రి సురక్షా బీమా యోజన (PMSBY)'
    },
    description: {
      hi: 'मात्र ₹20 प्रति वर्ष के प्रीमियम पर आकस्मिक मृत्यु या पूर्ण स्थायी विकलांगता पर ₹2 लाख (आंशिक विकलांगता पर ₹1 लाख) का दुर्घटना बीमा।',
      mr: 'केवळ ₹२० वार्षिक प्रीमियमवर अपघाती मृत्यू किंवा पूर्ण अपंगत्वावर ₹२ लाख आणि अंशतः अपंगत्वावर ₹१ लाखांचे अपघात विमा संरक्षण.',
      bn: 'বছরে মাত্র ₹২০ প্রিমিয়ামে दुर्घटनाজনিত মৃত্যু বা স্থায়ী সম্পূর্ণ অক্ষমতার ক্ষেত্রে ₹২ লাখ এবং আংশিক অক্ষমতার ক্ষেত্রে ₹১ লাখ দুর্ঘটনা বীমা।',
      te: 'సంవత్సరానికి కేవలం ₹20 ప్రీమియంతో ప్రమాదవశాత్తు మరణం లేదా శాశ్వత అంగవైకల్యం సంభవించినప్పుడు ₹2 లక్షలు (పాక్షిక వైకల్యానికి ₹1 లక్ష) ప్రమాద బీమా రక్షణ.'
    },
    eligibility: {
      hi: '18 से 70 वर्ष की आयु के सभी भारतीय बैंक खाताधारक।',
      mr: '१८ ते ७० वयोगटातील बँक खाते असलेले सर्व भारतीय नागरिक.',
      bn: '১৮ থেকে ৭০ বছর বয়সী ব্যাংক অ্যাকাউন্টধারী সকল ভারতীয় নাগরিক।',
      te: '18 నుండి 70 సంవత్సరాల వయస్సు గల బ్యాంక్ ఖాతా కలిగిన భారతీయ పౌరులందరూ.'
    }
  }
};

// Free Benefits Localized Content Map
const FREE_BENEFIT_LOCALIZATIONS = {
  'CENTRAL-PMGKAY': {
    name: {
      hi: 'प्रधानमंत्री गरीब कल्याण अन्न योजना (PMGKAY)',
      mr: 'प्रधानमंत्री गरीब कल्याण अन्न योजना (PMGKAY)',
      bn: 'প্রধানমন্ত্রী গরিব কল্যাণ অন্ন যোজনা (PMGKAY)',
      te: 'ప్రధాన మంత్రి గరీబ్ కళ్యాణ్ అన్న యోజన (PMGKAY)'
    },
    benefit: {
      hi: 'अंत्योदय (AAY) परिवारों को 35 किलो खाद्यान्न प्रति परिवार प्रति माह और प्राथमिकता (PHH) परिवारों को 5 किलो खाद्यान्न प्रति व्यक्ति प्रति माह 100% निःशुल्क।',
      mr: 'अंत्योदय (AAY) कुटुंबांना दरमहा ३५ किलो मोफत अन्नधान्य आणि प्राधान्य (PHH) कुटुंबांना प्रति व्यक्ती दरमहा ५ किलो १००% मोफत अन्नधान्य.',
      bn: 'অন্ত্যোদয় (AAY) পরিবারগুলিকে প্রতি মাসে পরিবার পিছু ৩৫ কেজি খাদ্যশস্য এবং অগ্রাধিকারপ্রাপ্ত (PHH) পরিবারগুলিকে সদস্য পিছু ৫ কেজি খাদ্যশস্য সম্পূর্ণ বিনামূল্যে প্রদান।',
      te: 'అంత్యోదయ (AAY) కుటుంబాలకు నెలకు 35 కిలోల ఆహార ధాన్యాలు మరియు ప్రాధాన్యత (PHH) కుటుంబాలకు నెలకు ప్రతి వ్యక్తికి 5 కిలోల ఆహార ధాన్యాలు 100% ఉచితంగా అందజేయబడతాయి.'
    },
    eligibility: {
      hi: 'राष्ट्रीय खाद्य सुरक्षा अधिनियम (NFSA) के अंतर्गत वैध AAY या PHH राशन कार्ड धारक परिवार।',
      mr: 'राष्ट्रीय अन्न सुरक्षा कायद्यांतर्गत (NFSA) वैध AAY किंवा PHH रेशनकार्डधारक कुटुंबे.',
      bn: 'জাতীয় খাদ্য সুরক্ষা আইনের (NFSA) অধীন বৈধ AAY বা PHH রেশন কার্ডধারী পরিবারসমূহ।',
      te: 'జాతీయ ఆహార భద్రతా చట్టం (NFSA) క్రింద చెల్లుబాటు అయ్యే AAY లేదా PHH రేషన్ కార్డు కలిగిన కుటుంబాలు.'
    }
  },
  'CENTRAL-PM-DAKSH': {
    name: {
      hi: 'पीएम-दक्ष योजना (PM-DAKSH)',
      mr: 'पीएम-दक्ष योजना (PM-DAKSH)',
      bn: 'পিএম-দক্ষ যোজনা (PM-DAKSH)',
      te: 'పీఎం-దక్ష యోజన (PM-DAKSH)'
    },
    benefit: {
      hi: 'निःशुल्क कौशल प्रशिक्षण, उपस्थिति पर वजीफा (Stipend), सरकारी प्रमाणन और रोजगार सहायता।',
      mr: 'मोफत कौशल्य प्रशिक्षण, उपस्थितीनुसार विद्यावेतन (Stipend), शासकीय प्रमाणपत्र आणि रोजगार मार्गदर्शन.',
      bn: 'বিনামূল্যে দক্ষতা প্রশিক্ষণ, স্টাইপেন্ড (ভাতা), সরকারি সার্টিফিকেট এবং কর্মসংস্থান সহায়তা।',
      te: 'ఉచిత నైపుణ్య శిక్షణ, హాజరు ఆధారిత స్టైపెండ్, ప్రభుత్వ ధృవీకరణ మరియు ఉపాధి అవకాశాలు.'
    },
    eligibility: {
      hi: '18 से 45 वर्ष के SC, OBC, EWS, विमुक्त जातियां और सफाई कर्मचारी। OBC/EWS की वार्षिक पारिवारिक आय ₹3 लाख से कम होनी चाहिए।',
      mr: '१८ ते ४५ वयोगटातील SC, OBC, EWS, विमुक्त जाती आणि सफाई कामगार. OBC/EWS साठी वार्षिक उत्पन्न ₹३ लाखांपेक्षा कमी असणे आवश्यक.',
      bn: '১৮ থেকে ৪৫ বছর বয়সী SC, OBC, EWS, যাযাবর সম্প্রদায় এবং সাফাই কর্মী। OBC/EWS-এর ক্ষেত্রে বার্ষিক আয় ₹৩ লাখের নিচে হতে হবে।',
      te: '18 నుండి 45 సంవత్సరాల వయస్సు గల SC, OBC, EWS, సంచార జాతులు మరియు సఫాయి కర్మచారులు. OBC/EWS వారి వార్షిక ఆదాయం ₹3 లక్షల లోపు ఉండాలి.'
    }
  },
  'CENTRAL-SMILE-TRAINING': {
    name: {
      hi: 'स्माइल योजना – उभयलिंगी (ट्रांसजेंडर) व्यक्तियों के लिए कौशल प्रशिक्षण',
      mr: 'स्माईल योजना – ट्रान्सजेंडर व्यक्तींसाठी मोफत कौशल्य प्रशिक्षण',
      bn: 'স্মাইল যোজনা – রূপান্তরকামী ব্যক্তিদের জন্য দক্ষতা প্রশিক্ষণ',
      te: 'స్మైల్ పథకం – ట్రాన్స్‌జెండర్ వ్యక్తుల కోసం ఉచిత నైపుణ్య శిక్షణ'
    },
    benefit: {
      hi: '100% निःशुल्क व्यावसायिक कौशल विकास प्रशिक्षण, मासिक वजीफा और प्लेसमेंट सहायता।',
      mr: '१००% मोफत व्यावसायिक कौशल्य विकास प्रशिक्षण, दरमहा विद्यावेतन आणि नोकरी मिळवून देण्यासाठी सहाय्य.',
      bn: '১০০% বিনামূল্যে পেশাগত দক্ষতা প্রশিক্ষণ, মাসিক ভাতা এবং প্লেসমেন্ট সহায়তা।',
      te: '100% ఉచిత వృత్తి విద్యా నైపుణ్య శిక్షణ, నెలవారీ స్టైపెండ్ మరియు ఉద్యోగ సహాయం.'
    }
  },
  'CENTRAL-PMJAY': {
    name: {
      hi: 'आयुष्मान भारत – प्रधानमंत्री जन आरोग्य योजना (AB-PMJAY)',
      mr: 'आयुष्मान भारत – प्रधानमंत्री जन आरोग्य योजना (AB-PMJAY)',
      bn: 'আয়ুষ্মান ভারত – প্রধানমন্ত্রী জন আরোগ্য যোজনা (AB-PMJAY)',
      te: 'ఆయుష్మాన్ భారత్ – ప్రధాన మంత్రి జన్ ఆరోగ్య యోజన (AB-PMJAY)'
    },
    benefit: {
      hi: 'प्रति पात्र परिवार प्रति वर्ष ₹5,00,000 तक का द्वितीयक और तृतीयक अस्पताल में 100% निःशुल्क कैशलेस उपचार।',
      mr: 'पात्र कुटुंबासाठी दरवर्षी ₹५,००,००० पर्यंतचे दुय्यम आणि तृतीयक रुग्णालयीन उपचारांसाठी १००% मोफत कॅशलेस आरोग्य संरक्षण.',
      bn: 'প্রতিটি যোগ্য পরিবারের জন্য প্রতি বছর ₹৫,০০,০০০ পর্যন্ত হাসপাতালে ভর্তি এবং অস্ত্রোপচারের জন্য সম্পূর্ণ বিনামূল্যে ক্যাশলেস চিকিৎসা।',
      te: 'అర్హత కలిగిన కుటుంబానికి సంవత్సరానికి ₹5,00,000 వరకు ఆసుపత్రిలో ద్వితీయ మరియు తృతీయ స్థాయి చికిత్సలకు 100% ఉచిత క్యాష్‌లెస్ వైద్యం.'
    },
    eligibility: {
      hi: 'SECC 2011 डेटाबेस के अनुसार चिन्हित वंचित ग्रामीण और शहरी परिवार तथा सभी 70+ वरिष्ठ नागरिक।',
      mr: 'SECC २०११ नुसार वंचित ग्रामीण व शहरी कुटुंबे तसेच ७० वर्षांवरील सर्व ज्येष्ठ नागरिक.',
      bn: 'SECC ২০১১ তালিকাভুক্ত সুবিধাভোগী পরিবার এবং দেশের ৭০ বছর বা তার বেশি বয়সী সকল প্রবীণ নাগরিক।',
      te: 'SECC 2011 ఆధారంగా ఎంపిక చేయబడిన పేద కుటుంబాలు మరియు 70 సంవత్సరాలు దాటిన సీనియర్ సిటిజన్లు అందరూ.'
    }
  },
  'CENTRAL-PM-SURYA-GHAR': {
    name: {
      hi: 'पीएम सूर्य घर: मुफ्त बिजली योजना',
      mr: 'पीएम सूर्य घर: मोफत वीज योजना',
      bn: 'পিএম সূর্য ঘর: বিনামূল্যে বিদ্যুৎ যোজনা',
      te: 'పీఎం సూర్య ఘర్: ఉచిత విద్యుత్ పథకం'
    },
    benefit: {
      hi: 'रूफटॉप सोलर पैनल स्थापित करने पर ₹78,000 तक की प्रत्यक्ष केंद्रीय सब्सिडी और प्रति माह 300 यूनिट तक मुफ्त बिजली।',
      mr: 'घराच्या छतावर सोलर पॅनेल बसवण्यासाठी ₹७८,००० पर्यंत थेट शासकीय सबसिडी आणि दरमहा ३०० युनिटपर्यंत मोफत वीज.',
      bn: 'বাড়ির ছাদে সোলার প্যানেল বসানোর জন্য ₹৭৮,০০০ পর্যন্ত সরকারি আর্থিক ভর্তুকি এবং প্রতি মাসে ৩০০ ইউনিট পর্যন্ত বিনামূল্যে বিদ্যুৎ।',
      te: 'రూఫ్‌టాప్ సోలార్ ప్యానెళ్ల ఏర్పాటుకు ₹78,000 వరకు ప్రభుత్వ సబ్సిడీ మరియు నెలకు 300 యూనిట్ల వరకు ఉచిత విద్యుత్.'
    }
  }
};

// LIC Localized Content Map
const LIC_LOCALIZATIONS = {
  '717': { plan_name: { hi: "एलआईसी सिंगल प्रीमियम एंडोमेंट प्लान" } },
  '714': { plan_name: { hi: "एलआईसी न्यू एंडोमेंट प्लान" } },
  '715': { plan_name: { hi: "एलआईसी न्यू जीवन आनंद" } },
  '733': { plan_name: { hi: "एलआईसी जीवन लक्ष्य" } },
  '736': { plan_name: { hi: "एलआईसी जीवन लाभ प्लान" } },
  '774': { plan_name: { hi: "एलआईसी अमृतबाल" } },
  '890': { plan_name: { hi: "एलआईसी न्यू बीमा ज्योति" } },
  '912': { plan_name: { hi: "एलआईसी नव जीवन श्री" } },
  '881': { plan_name: { hi: "एलआईसी बीमा लक्ष्मी" } },
  '888': { plan_name: { hi: "एलआईसी न्यू जीवन साथी – सिंगल प्रीमियम" } },
  '889': { plan_name: { hi: "एलआईसी न्यू जीवन साथी – लिमिटेड प्रीमियम" } },
  '745': { plan_name: { hi: "एलआईसी जीवन उमंग" } },
  '771': { plan_name: { hi: "एलआईसी जीवन उत्सव" } },
  '883': { plan_name: { hi: "एलआईसी जीवन उत्सव सिंगल प्रीमियम" } },
  '748': { plan_name: { hi: "एलआईसी बीमा श्री" } },
  '720': { plan_name: { hi: "एलआईसी न्यू मनी बैक प्लान – 20 वर्ष" } },
  '721': { plan_name: { hi: "एलआईसी न्यू मनी बैक प्लान – 25 वर्ष" } },
  '732': { plan_name: { hi: "एलआईसी न्यू चिल्ड्रन्स मनी बैक प्लान" } },
  '734': { plan_name: { hi: "एलआईसी जीवन तरुण" } },
  '876': { plan_name: { hi: "एलआईसी डिजी टर्म" } },
  '878': { plan_name: { hi: "एलआईसी डिजी क्रेडिट लाइफ" } },
  '877': { plan_name: { hi: "एलआईसी युवा क्रेडिट लाइफ" } },
  '875': { plan_name: { hi: "एलआईसी युवा टर्म" } },
  '954': { plan_name: { hi: "एलआईसी न्यू टेक-टर्म" } },
  '955': { plan_name: { hi: "एलआईसी न्यू जीवन अमर" } },
  '859': { plan_name: { hi: "एलआईसी सरल जीवन बीमा" } },
  '887': { plan_name: { hi: "एलआईसी बीमा कवच" } },
  '867': { plan_name: { hi: "एलआईसी न्यू पेंशन प्लस" } },
  '857': { plan_name: { hi: "एलआईसी जीवन अक्षय-VII" } },
  '758': { plan_name: { hi: "एलआईसी न्यू जीवन शांति" } },
  '862': { plan_name: { hi: "एलआईसी सरल पेंशन" } },
  '879': { plan_name: { hi: "एलआईसी स्मार्ट पेंशन" } },
  '873': { plan_name: { hi: "एलआईसी इंडेक्स प्लस" } },
  '749': { plan_name: { hi: "एलआईसी निवेश प्लस" } },
  '752': { plan_name: { hi: "एलआईसी एसआईआईपी" } },
  '886': { plan_name: { hi: "एलआईसी प्रोटेक्शन प्लस" } },
  '751': { plan_name: { hi: "एलआईसी माइक्रो बचत" } },
  '880': { plan_name: { hi: "एलआईसी जन सुरक्षा" } }
};

/**
 * Localize Government Scheme Item
 */
const ELIGIBILITY_LABELS = {
  min_age: { en: 'Minimum age', hi: 'न्यूनतम आयु', mr: 'किमान वय', bn: 'ন্যূনতম বয়স', te: 'కనీస వయస్సు' },
  max_age: { en: 'Maximum age', hi: 'अधिकतम आयु', mr: 'कमाल वय', bn: 'সর্বোচ্চ বয়স', te: 'గరిష్ఠ వయస్సు' },
  gender: { en: 'Gender', hi: 'लिंग', mr: 'लिंग', bn: 'লিঙ্গ', te: 'లింగం' },
  residency: { en: 'Residency', hi: 'निवास स्थिति', mr: 'रहिवास स्थिती', bn: 'বসবাসের অবস্থা', te: 'నివాస స్థితి' },
  income_limit: { en: 'Income limit', hi: 'आय सीमा', mr: 'उत्पन्न मर्यादा', bn: 'আয়ের সীমা', te: 'ఆదాయ పరిమితి' },
  occupation: { en: 'Occupation', hi: 'व्यवसाय', mr: 'व्यवसाय', bn: 'পেশা', te: 'వృత్తి' },
  education: { en: 'Education', hi: 'शिक्षा', mr: 'शिक्षण', bn: 'শিক্ষা', te: 'విద్య' },
  marital_status: { en: 'Marital status', hi: 'वैवाहिक स्थिति', mr: 'वैवाहिक स्थिती', bn: 'বৈবাহিক অবস্থা', te: 'వైవాహిక స్థితి' },
  special_conditions: { en: 'Special conditions', hi: 'विशेष शर्तें', mr: 'विशेष अटी', bn: 'বিশেষ শর্ত', te: 'ప్రత్యేక షరతులు' }
};

function formatEligibility(eligibility, lang) {
  if (!eligibility || typeof eligibility !== 'object') return typeof eligibility === 'string' ? eligibility : '';
  const parts = [];
  const add = (key, value) => {
    if (value === null || value === undefined || value === '' || (Array.isArray(value) && value.length === 0)) return;
    const label = ELIGIBILITY_LABELS[key]?.[lang] || ELIGIBILITY_LABELS[key]?.en || key.replace(/_/g, ' ');
    let rendered = Array.isArray(value) ? value.join(', ') : String(value);
    if (key === 'gender' && value === 'all') rendered = ({ hi: 'सभी', mr: 'सर्व', bn: 'সকল', te: 'అందరూ' }[lang] || 'All');
    parts.push(`${label}: ${rendered}`);
  };
  add('min_age', eligibility.min_age);
  add('max_age', eligibility.max_age);
  add('gender', eligibility.gender);
  add('residency', eligibility.residency);
  add('income_limit', eligibility.income_limit);
  add('occupation', eligibility.occupation);
  add('education', eligibility.education);
  add('marital_status', eligibility.marital_status);
  add('special_conditions', eligibility.special_conditions);
  return parts.join(' • ');
}

export function localizeScheme(scheme, lang = 'en') {
  if (!scheme) return scheme;

  const id = String(scheme.scheme_id || scheme.id || '').toLowerCase();
  const loc = SCHEME_LOCALIZATIONS[id];
  const names = typeof scheme.name === 'object' && scheme.name !== null ? scheme.name : {};
  const defaultName = names.en || (typeof scheme.name === 'string' ? scheme.name : null) || scheme.short_name || scheme.shortName;
  const sourceLocalizedName = names[lang] || scheme[`name_${lang}`] || (lang === 'hi' ? scheme.name_hi : null);
  const localizedName = lang === 'en' ? defaultName : (loc?.name?.[lang] || sourceLocalizedName || defaultName);

  const defaultDesc = scheme.descriptionSimple || scheme.short_description || scheme.full_description || scheme.description || scheme.benefits?.summary;
  const localizedDesc = lang === 'en' ? defaultDesc : (loc?.description?.[lang] || defaultDesc);
  const rawEligibility = scheme.eligibilitySummary || scheme.eligibility;
  const defaultElig = formatEligibility(rawEligibility, 'en');
  const localizedElig = lang === 'en' ? defaultElig : (loc?.eligibility?.[lang] || formatEligibility(rawEligibility, lang) || defaultElig);
  const categoryObj = CATEGORY_NAMES[scheme.category] || CATEGORY_NAMES[String(scheme.category).toLowerCase()];
  const localizedCategory = categoryObj?.[lang] || scheme.category;

  return {
    ...scheme,
    displayName: localizedName || defaultName,
    displayDescription: localizedDesc || defaultDesc,
    displayEligibility: localizedElig || defaultElig,
    displayBenefitsSummary: localizedDesc || scheme.benefits?.summary || defaultDesc,
    displayCategory: localizedCategory || scheme.category,
    translationStatus: {
      name: lang === 'en' || Boolean(loc?.name?.[lang] || sourceLocalizedName),
      description: lang === 'en' || Boolean(loc?.description?.[lang]),
      eligibilityLabels: lang === 'en' || Boolean(ELIGIBILITY_LABELS.min_age?.[lang])
    }
  };
}

/**
 * Localize LIC Plan Item
 */
export function localizeLICPlan(plan, lang = 'en') {
  if (!plan) return plan;

  const planNum = String(plan.plan_number || '').trim();
  const loc = LIC_LOCALIZATIONS[planNum];

  const officialName = plan.plan_name || plan.name || '';
  const localizedName = lang === 'en' ? officialName : (loc?.plan_name?.[lang] || officialName);
  // Do not present English descriptions as translated content. Description localization
  // remains pending until reviewed translations are available for the selected language.
  const localizedDesc = plan.short_description || plan.description;
  const localizedPurpose = plan.main_purpose;

  const categoryObj = CATEGORY_NAMES[plan.category];
  const localizedCategory = categoryObj?.[lang] || plan.category;

  return {
    ...plan,
    officialName,
    displayName: localizedName || officialName,
    displayDescription: localizedDesc || plan.short_description,
    displayPurpose: localizedPurpose || plan.main_purpose,
    displayCategory: localizedCategory || plan.category
  };
}

/**
 * Localize Free Benefit / Free Plan Item
 */
export function localizeFreeBenefit(benefit, lang = 'en') {
  if (!benefit) return benefit;

  const bId = String(benefit.benefit_id || '').trim();
  const loc = FREE_BENEFIT_LOCALIZATIONS[bId];

  const backendFields = benefit.display_language === lang
    ? (benefit.translation_status?.fields || {})
    : {};

  const backendName = backendFields.name ? benefit.name : null;
  const backendBenefit = backendFields.benefit ? benefit.benefit : null;
  const backendEligibility = backendFields.eligibility_text
    ? benefit.eligibility_text
    : null;

  const localizedName = lang === 'en'
    ? benefit.name
    : (backendName || loc?.name?.[lang] || benefit.name);

  const localizedBenefit = lang === 'en'
    ? benefit.benefit
    : (backendBenefit || loc?.benefit?.[lang] || benefit.benefit);

  const localizedElig = lang === 'en'
    ? (benefit.eligibility_text || benefit.eligibility)
    : (backendEligibility || loc?.eligibility?.[lang] || benefit.eligibility_text || benefit.eligibility);

  const typeObj = BENEFIT_TYPE_NAMES[benefit.benefit_type];
  const localizedBenefitType = typeObj?.[lang] || (benefit.benefit_type ? benefit.benefit_type.replace(/_/g, ' ') : 'Benefit');

  return {
    ...benefit,
    displayName: localizedName || benefit.name,
    displayBenefit: localizedBenefit || benefit.benefit,
    displayEligibility: localizedElig || benefit.eligibility_text || benefit.eligibility,
    displayBenefitType: localizedBenefitType
  };
}

/**
 * General helper for UI labels
 */
export function getLocalizedCommonText(key, lang = 'en') {
  const item = COMMON_TRANSLATIONS[key];
  if (!item) return key;
  return item[lang] || item.en || key;
}

/**
 * Get category label in active language
 */
export function getLocalizedCategory(catKey, lang = 'en') {
  const obj = CATEGORY_NAMES[catKey] || CATEGORY_NAMES[String(catKey).toLowerCase()];
  if (!obj) return catKey;
  return obj[lang] || obj.en || catKey;
}

/**
 * Get benefit type label in active language (preserving subsidy vs completely free)
 */
export function getLocalizedBenefitType(typeKey, lang = 'en') {
  const obj = BENEFIT_TYPE_NAMES[typeKey];
  if (!obj) return typeKey ? typeKey.replace(/_/g, ' ') : '';
  return obj[lang] || obj.en || typeKey;
}
