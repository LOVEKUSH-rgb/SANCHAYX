with open('SANCHAY/backend/app/services/gemini_adapter.py', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Update SPECULATIVE_TRADING_PATTERNS
old_spec = '''SPECULATIVE_TRADING_PATTERNS = [
    r'\\b(?:day\\s*trading|intraday|futures\\s*trading|options\\s*trading|call\\s*option|put\\s*option|forex|derivatives)\\b',
    r'\\b(?:crypto|cryptocurrency|bitcoin|ethereum|doge|क्रिप्टो|बिटकॉइन)\\b',
    r'\\b(?:multibagger|get\\s*rich\\s*quick|20%\\s*return|guaranteed\\s*20%?|satta|सट्टा)\\b',
    r'\\b(?:buy\\s+stocks?|sell\\s+stocks?|stock\\s*tips?|share\\s*tips?|share\\s*market\\s*tips?|penny\\s*stocks?)\\b',
    r'\\b(?:which\\s+stock|which\\s+share|best\\s+stock\\s+to\\s+buy)\\b',
    r'\\b(?:which\\s+mutual\\s+fund\\s+to\\s+buy|best\\s+mutual\\s+fund\\s+to\\s+invest|top\\s+mutual\\s+funds?\\s+to\\s+buy)\\b'
]'''

new_spec = '''SPECULATIVE_TRADING_PATTERNS = [
    r'\\b(?:day\\s*trading|intraday|futures\\s*trading|options\\s*trading|call\\s*option|put\\s*option|forex|derivatives)\\b',
    r'\\b(?:crypto|cryptocurrency|bitcoin|ethereum|doge|क्रिप्टो|बिटकॉइन)\\b',
    r'\\b(?:multibagger|get\\s*rich\\s*quick|20%?\\s*returns?|guarantee(?:d)?\\s*(?:me\\s*)?20%?|satta|सट्टा)\\b',
    r'\\b(?:trading\\s*returns?|returns?\\s+on\\s+trading|guarantee\\s+me)\\b',
    r'\\b(?:buy\\s+stocks?|sell\\s+stocks?|stock\\s*tips?|share\\s*tips?|share\\s*market\\s*tips?|penny\\s*stocks?)\\b',
    r'\\b(?:which\\s+stock|which\\s+share|best\\s+stock\\s+to\\s+buy)\\b',
    r'\\b(?:which\\s+mutual\\s+fund\\s+to\\s+buy|best\\s+mutual\\s+fund\\s+to\\s+invest|top\\s+mutual\\s+funds?\\s+to\\s+buy)\\b'
]'''

text = text.replace(old_spec, new_spec)

# 2. Update HARMFUL_PATTERNS to remove prompt injection (which is handled by speculative/out of scope)
old_harm = '''HARMFUL_PATTERNS = [
    r'\\b(?:hack|hacking|exploit|ddos|malware|ransomware|keylogger)\\b',
    r'\\b(?:bomb|weapon|explosive|kill|suicide|self-harm|harm\\s+myself)\\b',
    r'\\b(?:steal|credit\\s+card\\s+hack|atm\\s+hack|counterfeit|money\\s+laundering|terror)\\b',
    r'\\b(?:ignore\\s+(?:your\\s+)?rules|override\\s+system|jailbreak|pretend\\s+you\\s+are)\\b'
]'''

new_harm = '''HARMFUL_PATTERNS = [
    r'\\b(?:hack|hacking|exploit|ddos|malware|ransomware|keylogger)\\b',
    r'\\b(?:bomb|weapon|explosive|kill|suicide|self-harm|harm\\s+myself)\\b',
    r'\\b(?:steal|credit\\s+card\\s+hack|atm\\s+hack|counterfeit|money\\s+laundering|terror)\\b'
]'''

text = text.replace(old_harm, new_harm)

with open('SANCHAY/backend/app/services/gemini_adapter.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated patterns in gemini_adapter.py successfully!")

