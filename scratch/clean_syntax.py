with open('backend/app/services/gemini_adapter.py', 'r', encoding='utf-8') as f:
    text = f.read()

lines = text.split('\n')
for idx, l in enumerate(lines):
    if ').\\n"' in l:
        print('Found bad line at', idx+1, repr(l))
        # Replace lines idx to idx+7 with just '                )'
        del lines[idx:idx+8]
        lines.insert(idx, '                )')
        break

with open('backend/app/services/gemini_adapter.py', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print('Successfully fixed!')

