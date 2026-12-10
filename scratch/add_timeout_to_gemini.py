target_file = 'SANCHAY/backend/app/services/gemini_adapter.py'
with open(target_file, 'r', encoding='utf-8') as f:
    content = f.read()

old_call = '''                    gen_res = client.generate_content(
                        gen_prompt,
                        generation_config={"temperature": 0.2, "max_output_tokens": 700}
                    )'''

new_call = '''                    gen_res = client.generate_content(
                        gen_prompt,
                        generation_config={"temperature": 0.2, "max_output_tokens": 700},
                        request_options={"timeout": 5.0}
                    )'''

count = content.count(old_call)
print(f"Found {count} instances to update")
assert count == 2, f"Expected 2 instances, found {count}"

content = content.replace(old_call, new_call)

with open(target_file, 'w', encoding='utf-8') as f:
    f.write(content)

print("Successfully added timeout to generate_content calls!")
