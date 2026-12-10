import py_compile

file_path = 'SANCHAY/backend/app/services/gemini_adapter.py'
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

marker1 = 'elif is_budget_query and (query_income is not None or has_income_data):'
sip_start = '            elif is_sip_query:'
sip_end = '            elif is_balance_query or is_spending_query:'

assert marker1 in content, 'marker1 not found'
assert sip_start in content, 'sip_start not found'
assert sip_end in content, 'sip_end not found'

p1 = content.index(sip_start)
p2 = content.index(sip_end)
sip_block = content[p1:p2]

# Remove sip block from original place
content_without_sip = content[:p1] + content[p2:]

# Insert sip block before is_budget_query
target_insert = '            ' + marker1
new_insert = sip_block + '            elif is_budget_query and not is_sip_query and (query_income is not None or has_income_data):'

assert target_insert in content_without_sip, 'target_insert not found'
content_new = content_without_sip.replace(target_insert, new_insert, 1)

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content_new)

py_compile.compile(file_path, doraise=True)
print('SUCCESSFULLY MOVED SIP BLOCK AND COMPILED')

