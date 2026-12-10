import py_compile

target_file = "SANCHAY/backend/app/services/gemini_adapter.py"
coach_code_file = "SANCHAY/scratch/new_coach_code.py"

with open(target_file, "r", encoding="utf-8") as f:
    target_code = f.read()

with open(coach_code_file, "r", encoding="utf-8") as f:
    new_method = f.read()

start_marker = "    def _handle_financial_coach("
end_marker = "    def generate_grounded_response("

p1 = target_code.find(start_marker)
p2 = target_code.find(end_marker)

assert p1 != -1, "start_marker not found"
assert p2 != -1, "end_marker not found"

updated_code = target_code[:p1] + new_method + "\n\n" + target_code[p2:]

with open(target_file, "w", encoding="utf-8") as f:
    f.write(updated_code)

py_compile.compile(target_file, doraise=True)
print("SUCCESSFULLY INSERTED _handle_financial_coach AND COMPILED!")
