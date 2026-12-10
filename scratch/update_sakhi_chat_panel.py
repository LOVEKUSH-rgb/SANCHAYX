with open('SANCHAY/src/components/assistant/SakhiChatPanel.jsx', 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
i = 0
replaced_badge = False
replaced_placeholder = False

while i < len(lines):
    line = lines[i]
    if "msg.intent === 'OUT_OF_SCOPE'" in line and not replaced_badge:
        # replace the 7 lines of out of scope block
        new_lines.append("            } else if (msg.intent === 'GENERAL_CONVERSATION') {\n")
        new_lines.append("              verdictBadge = (\n")
        new_lines.append("                <div className=\"inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-sky-50 text-sky-900 border border-sky-300 font-mono font-bold text-[10px] uppercase tracking-wider mb-2\">\n")
        new_lines.append("                  <Sparkles className=\"w-3.5 h-3.5 text-sky-600\" />\n")
        new_lines.append("                  <span>AI ASSISTANT</span>\n")
        new_lines.append("                </div>\n")
        new_lines.append("              );\n")
        new_lines.append("            } else if (msg.intent === 'FINANCIAL_COACH') {\n")
        new_lines.append("              verdictBadge = (\n")
        new_lines.append("                <div className=\"inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-900 border border-emerald-300 font-mono font-bold text-[10px] uppercase tracking-wider mb-2\">\n")
        new_lines.append("                  <Sparkles className=\"w-3.5 h-3.5 text-emerald-600\" />\n")
        new_lines.append("                  <span>FINANCIAL COACH</span>\n")
        new_lines.append("                </div>\n")
        new_lines.append("              );\n")
        new_lines.append("            } else if (msg.intent === 'OUT_OF_SCOPE') {\n")
        new_lines.append("              verdictBadge = (\n")
        new_lines.append("                <div className=\"inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-50 text-amber-900 border border-amber-300 font-mono font-bold text-[10px] uppercase tracking-wider mb-2\">\n")
        new_lines.append("                  <ShieldCheck className=\"w-3.5 h-3.5 text-amber-700\" />\n")
        new_lines.append("                  <span>FINANCIAL RISK NOTICE</span>\n")
        new_lines.append("                </div>\n")
        new_lines.append("              );\n")
        # skip lines until the closing of this else if
        while i < len(lines) and ");" not in lines[i]:
            i += 1
        i += 1 # skip the line with ");"
        replaced_badge = True
        continue

    if "Ask Sakhi about verified scheme rules..." in line:
        line = line.replace("Ask Sakhi about verified scheme rules...", "Ask Sakhi anything about finances, goals, or schemes...")
        replaced_placeholder = True

    new_lines.append(line)
    i += 1

print(f"Replaced badge: {replaced_badge}, Replaced placeholder: {replaced_placeholder}")
with open('SANCHAY/src/components/assistant/SakhiChatPanel.jsx', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print("Updated SANCHAY/src/components/assistant/SakhiChatPanel.jsx successfully!")

