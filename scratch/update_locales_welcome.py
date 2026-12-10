import json

locales_data = {
    "en": {
        "badge": "YOUR PERSONAL AI ASSISTANT",
        "subtitle": "Here to help you make smarter decisions.",
        "disclaimer": "Educational guidance and planning purposes. Independent of financial intermediaries."
    },
    "hi": {
        "badge": "आपकी व्यक्तिगत एआई सहायक",
        "subtitle": "बेहतर और समझदार निर्णय लेने में आपकी मददगार।",
        "disclaimer": "शैक्षिक मार्गदर्शन एवं वित्तीय योजना हेतु। वित्तीय मध्यस्थों से स्वतंत्र।"
    },
    "mr": {
        "badge": "तुमची वैयक्तिक एआय सहाय्यक",
        "subtitle": "अधिक स्मार्ट आणि योग्य निर्णय घेण्यासाठी सहाय्यक.",
        "disclaimer": "शैक्षणिक मार्गदर्शन आणि नियोजनासाठी. वित्तीय मध्यस्थांपासून स्वतंत्र."
    },
    "bn": {
        "badge": "আপনার ব্যক্তিগত এআই সহকারী",
        "subtitle": "আরও সচেতন ও বুদ্ধিমান সিদ্ধান্ত নিতে আপনাকে সাহায্য করতে প্রস্তুত।",
        "disclaimer": "শিক্ষামূলক নির্দেশনা ও পরিকল্পনার উদ্দেশ্যে। আর্থিক মধ্যস্থতাকারী থেকে স্বাধীন।"
    },
    "te": {
        "badge": "మీ వ్యక్తిగత ఏఐ సహాయకురాలు",
        "subtitle": "మరింత తెలివైన నిర్ణయాలు తీసుకోవడంలో మీకు సహాయం చేయడానికి.",
        "disclaimer": "విద్యా మార్గదర్శకత్వం మరియు ప్రణాళిక ప్రయోజనాల కోసం. ఆర్థిక మధ్యవర్తుల నుండి స్వతంత్రం."
    }
}

for loc, vals in locales_data.items():
    path = f'SANCHAY/src/locales/{loc}.json'
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    if "sakhi" in data:
        data["sakhi"]["badge"] = vals["badge"]
        data["sakhi"]["subtitle"] = vals["subtitle"]
    if "footer" in data:
        data["footer"]["disclaimer"] = vals["disclaimer"]
        
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Updated {loc}.json successfully")

