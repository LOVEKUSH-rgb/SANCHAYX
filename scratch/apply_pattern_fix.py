with open("backend/app/services/gemini_adapter.py", "r", encoding="utf-8") as f:
    content = f.read()

target = """    # Milestone Savings Goals & Natural Affordability (laptop, bike, car, gadget, etc.)
    r'\\b(?:can\\s+i\\s+(?:buy|get|afford|purchase|have|plan\\s+for))\\s+(?:a\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|house|flat|home|vehicle|trip|gadget)\\b',
    r'\\b(?:i\\s+want\\s+(?:to\\s+(?:buy|get|have)\\s+)?(?:a\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|gadget|vehicle))\\b',
    r'\\b(?:bike|laptop|car|scooter|motorcycle|phone|mobile)\\s+(?:worth|costing|costs?|cost|for|price)\\b',"""

replacement = """    # Milestone Savings Goals & Natural Affordability (laptop, bike, car, gadget, etc.)
    r'\\b(?:bike|laptop|car|scooter|motorcycle|phone|mobile|vehicle)\\b.*(?:buy|afford|purchase|save|saving|cost|price|year|years|mahine|saal|₹|rs|inr)',
    r'(?:can\\s+i\\s+|i\\s+want\\s+to\\s+)?(?:buy|afford|purchase|save|saving|cost|price).*(?:bike|laptop|car|scooter|motorcycle|phone|mobile|vehicle)\\b',
    r'\\b(?:can\\s+i\\s+(?:buy|get|afford|purchase|have|plan\\s+for))\\s+(?:an?\\s+)?(?:(?:₹|rs\\.?|inr)?\\s*[\\d,kK]+(?:\\s*(?:lakh|lac|k))?\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|house|flat|home|vehicle|trip|gadget)\\b',
    r'\\b(?:i\\s+want\\s+(?:to\\s+(?:buy|get|have)\\s+)?(?:an?\\s+)?(?:(?:₹|rs\\.?|inr)?\\s*[\\d,kK]+(?:\\s*(?:lakh|lac|k))?\\s+)?(?:bike|laptop|car|scooter|motorcycle|phone|mobile|gadget|vehicle))\\b',
    r'\\b(?:bike|laptop|car|scooter|motorcycle|phone|mobile)\\s+(?:worth|costing|costs?|cost|for|price)\\b',"""

if target in content:
    content = content.replace(target, replacement, 1)
    with open("backend/app/services/gemini_adapter.py", "w", encoding="utf-8") as f:
        f.write(content)
    print("Successfully replaced target")
else:
    # Try normalizing newlines
    content_norm = content.replace("\r\n", "\n")
    if target in content_norm:
        content_norm = content_norm.replace(target, replacement, 1)
        with open("backend/app/services/gemini_adapter.py", "w", encoding="utf-8") as f:
            f.write(content_norm)
        print("Successfully replaced normalized target")
    else:
        print("Target not found")

