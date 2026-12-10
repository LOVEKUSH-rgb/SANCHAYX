with open('SANCHAY/backend/app/services/gemini_adapter.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update import
old_import = 'from app.services.financial_knowledge import retrieve_financial_knowledge, format_knowledge_for_context'
new_import = 'from app.services.financial_knowledge import retrieve_financial_knowledge, format_knowledge_for_context, VERIFIED_KNOWLEDGE_BASE'

assert old_import in content, "old_import not found!"
content = content.replace(old_import, new_import, 1)

# 2. Update allowlist in sanitize_numerical_guardrails
old_allowlist = '[1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 7.1, 8.0, 8.2, 10.0, 12.0, 15.0, 18.0, 20.0, 21.0, 25.0, 30.0, 40.0, 50.0, 55.0, 60.0, 65.0, 70.0, 80.0, 100.0, 500.0, 1000.0, 2000.0, 3000.0, 5000.0, 5649.0, 5650.0, 6000.0, 8069.0, 10000.0, 50000.0, 60000.0, 70000.0, 80000.0, 100000.0, 120000.0, 150000.0]'
new_allowlist = '[1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 7.1, 8.0, 8.2, 10.0, 12.0, 15.0, 18.0, 20.0, 21.0, 25.0, 30.0, 40.0, 50.0, 55.0, 60.0, 65.0, 70.0, 80.0, 100.0, 185.0, 500.0, 1000.0, 2000.0, 3000.0, 5000.0, 5649.0, 5650.0, 6000.0, 8069.0, 10000.0, 15000.0, 16000.0, 25000.0, 30000.0, 35000.0, 40000.0, 50000.0, 60000.0, 70000.0, 75000.0, 80000.0, 100000.0, 120000.0, 150000.0, 200000.0, 220000.0, 250000.0, 300000.0, 350000.0]'

assert old_allowlist in content, "old_allowlist not found!"
content = content.replace(old_allowlist, new_allowlist, 1)

# 3. Add VERIFIED_KNOWLEDGE_BASE to evidence_blocks in _handle_financial_coach
old_evidence = '''        # Verify no hallucinated mathematical numbers
        evidence_blocks = []
        for te in tools_executed:
            evidence_blocks.append(te.get("result", {}))'''

new_evidence = '''        # Verify no hallucinated mathematical numbers
        evidence_blocks = []
        for te in tools_executed:
            evidence_blocks.append(te.get("result", {}))
        if retrieved_knowledge:
            evidence_blocks.extend(retrieved_knowledge)
        evidence_blocks.extend(VERIFIED_KNOWLEDGE_BASE)'''

assert old_evidence in content, "old_evidence not found!"
content = content.replace(old_evidence, new_evidence, 1)

with open('SANCHAY/backend/app/services/gemini_adapter.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("SUCCESS: Guardrails enriched with verified knowledge and allowlist!")
