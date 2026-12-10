import os
import re

ADAPTER_PATH = os.path.join("backend", "app", "services", "gemini_adapter.py")

with open(ADAPTER_PATH, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Update tool_map in _handle_financial_coach
old_tool_map = """        tool_map = {
            "get_user_financial_context": bound_get_user_financial_context,
            "calculate_budget": calculate_budget,
            "calculate_financial_health": calculate_financial_health,
            "calculate_sip_projection": calculate_sip_projection,
            "calculate_goal_feasibility": calculate_goal_feasibility,
            "search_government_schemes": search_government_schemes
        }"""

new_tool_map = """        tool_map = {
            "get_user_financial_context": bound_get_user_financial_context,
            "calculate_budget": calculate_budget,
            "calculate_financial_health": calculate_financial_health,
            "calculate_sip_projection": calculate_sip_projection,
            "calculate_compound_interest": calculate_compound_interest,
            "calculate_goal_feasibility": calculate_goal_feasibility,
            "search_government_schemes": search_government_schemes
        }"""

if old_tool_map in content:
    content = content.replace(old_tool_map, new_tool_map, 1)
    print("tool_map updated")
else:
    print("tool_map already updated or target not found")

# 2. Update system_instruction in _handle_financial_coach
old_sys_inst = """        system_instruction = f\"\"\"You are Sakhi, an intelligent, empathetic, and specialized personal finance companion for Sanchay (India).
Your role is to help users understand their personal finances, budgeting, savings, emergency funds, milestone goals (like buying a laptop or bike), and sovereign Government of India schemes (PPF, SSY, SCSS, APY, PMJDY, etc.).

CRITICAL ARCHITECTURAL RULES:
1. ALWAYS use the provided deterministic tools to calculate figures or look up data. NEVER perform mental math or invent financial figures.
2. For questions about how much money the user has left, what their surplus is, or their financial situation, ALWAYS call get_user_financial_context().
3. For goal questions (e.g. "Can I buy a bike next year?"), call calculate_goal_feasibility() and retrieve the user's context.
4. For recurring savings/SIP/compounding questions (e.g. "What if I invest ₹3,000 for 5 years?"), call calculate_sip_projection().
5. For budgeting questions (income, expenses, 50/30/20), call calculate_budget().
6. For scheme questions (e.g. "Sukanya Samriddhi", "PPF", "best scheme for girl child"), call search_government_schemes().
7. Tone: Warm, respectful, clear, jargon-free, educational.
8. Neutrality: Sanchay provides transparent financial education, NOT speculative trading advice. We never recommend individual stocks, intraday trading, or cryptocurrencies.
9. Language: Respond in {target_lang}. Use clean Markdown with bullet points.
\"\"\""""

new_sys_inst = """        system_instruction = f\"\"\"You are Sakhi, an intelligent, empathetic, and specialized personal finance companion for Sanchay (India).
Your role is to help users understand their personal finances, budgeting, savings, emergency funds, milestone goals (like buying a laptop, bike, or saving for travel), and sovereign Government of India schemes (PPF, SSY, SCSS, APY, PMJDY, etc.).

CRITICAL ARCHITECTURAL RULES:
1. ALWAYS use the provided deterministic tools to calculate figures or look up data. NEVER perform mental math or invent financial figures.
2. For questions about how much money the user has left, what their surplus is, or their financial situation, ALWAYS call get_user_financial_context().
3. For goal questions and travel budgets (e.g. "Can I buy a bike next year?", "I want to go to the USA. What's the budget?"), call calculate_goal_feasibility() and retrieve the user's context. For travel, provide realistic benchmark ranges (flights, visa, lodging) and calculate required monthly savings.
4. For recurring savings/SIP questions (e.g. "What if I invest ₹3,000 for 5 years?", "What if I save 2k monthly?"), call calculate_sip_projection().
5. For lump-sum compound interest calculations with numbers (e.g. "Calculate compound interest on ₹10,000 for 3 years at 8%"), call calculate_compound_interest().
6. For purely conceptual questions like "What is compound interest?", provide a crystal-clear educational explanation without calling tools and without inventing numbers.
7. For budgeting questions (income, expenses, 50/30/20, "I earn 30k. How do I manage?"), call calculate_budget().
8. For scheme questions (e.g. "Sukanya Samriddhi", "PPF", "best scheme for girl child"), call search_government_schemes().
9. Tone: Warm, respectful, clear, jargon-free, educational.
10. Neutrality: Sanchay provides transparent financial education, NOT speculative trading advice. We never recommend individual stocks, intraday trading, or cryptocurrencies.
11. Language: Respond in {target_lang}. Use clean Markdown with bullet points.
\"\"\""""

if old_sys_inst in content:
    content = content.replace(old_sys_inst, new_sys_inst, 1)
    print("system_instruction updated")
else:
    print("system_instruction target not found")

# 3. Update candidate models loop in _handle_financial_coach
old_gemini_call = """        if client and self.api_key:
            try:
                import google.generativeai as genai
                model_name = getattr(client, "model_name", "gemini-3.8-flash")
                if not model_name or "gemini" not in str(model_name):
                    model_name = "gemini-3.8-flash"

                # Convert history from context
                history_parts = []
                if context and context.get("history"):
                    for turn in context.get("history")[-6:]:
                        r = "user" if turn.get("sender") == "user" else "model"
                        t = turn.get("text")
                        if t:
                            history_parts.append(genai.protos.Content(role=r, parts=[genai.protos.Part(text=t)]))

                tool_model = genai.GenerativeModel(
                    model_name=model_name,
                    tools=tools_list,
                    system_instruction=system_instruction
                )
                chat_session = tool_model.start_chat(history=history_parts)

                response = chat_session.send_message(
                    message,
                    generation_config={"temperature": 0.2, "max_output_tokens": 1000},
                    request_options={"timeout": 8.0}
                )

                max_iterations = 4
                iteration = 0
                while iteration < max_iterations:
                    iteration += 1
                    fn_calls = []
                    if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
                        for p in response.candidates[0].content.parts:
                            if hasattr(p, "function_call") and p.function_call and p.function_call.name:
                                fn_calls.append(p.function_call)

                    if not fn_calls:
                        break

                    fn_response_parts = []
                    for fc in fn_calls:
                        fname = fc.name
                        fargs = dict(fc.args) if fc.args else {}
                        if fname in tool_map:
                            try:
                                fres = tool_map[fname](**fargs)
                                tools_executed.append({"name": fname, "args": fargs, "result": fres})
                            except Exception as e:
                                fres = {"status": "ERROR", "error": str(e)}
                        else:
                            fres = {"status": "ERROR", "error": f"Tool '{fname}' not recognized"}

                        resp_part = genai.protos.Part(
                            function_response=genai.protos.FunctionResponse(
                                name=fname,
                                response={"result": fres}
                            )
                        )
                        fn_response_parts.append(resp_part)

                    response = chat_session.send_message(
                        fn_response_parts,
                        generation_config={"temperature": 0.2, "max_output_tokens": 1000},
                        request_options={"timeout": 8.0}
                    )

                if response and response.text:
                    generated_answer = response.text.strip()
            except Exception as e:
                print(f"Notice: Gemini tool execution fallback triggered: {e}")
                generated_answer = None"""

new_gemini_call = """        if client and self.api_key:
            candidate_models = ["gemini-flash-lite-latest", "gemini-3.8-flash", "gemini-flash-latest"]
            for target_model in candidate_models:
                try:
                    import google.generativeai as genai
                    history_parts = []
                    if context and context.get("history"):
                        for turn in context.get("history")[-6:]:
                            r = "user" if turn.get("sender") == "user" else "model"
                            t = turn.get("text")
                            if t:
                                history_parts.append(genai.protos.Content(role=r, parts=[genai.protos.Part(text=t)]))

                    tool_model = genai.GenerativeModel(
                        model_name=target_model,
                        tools=tools_list,
                        system_instruction=system_instruction
                    )
                    chat_session = tool_model.start_chat(history=history_parts)

                    response = chat_session.send_message(
                        message,
                        generation_config={"temperature": 0.2, "max_output_tokens": 1000},
                        request_options={"timeout": 8.0}
                    )

                    max_iterations = 4
                    iteration = 0
                    while iteration < max_iterations:
                        iteration += 1
                        fn_calls = []
                        if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
                            for p in response.candidates[0].content.parts:
                                if hasattr(p, "function_call") and p.function_call and p.function_call.name:
                                    fn_calls.append(p.function_call)

                        if not fn_calls:
                            break

                        fn_response_parts = []
                        for fc in fn_calls:
                            fname = fc.name
                            fargs = dict(fc.args) if fc.args else {}
                            if fname in tool_map:
                                try:
                                    fres = tool_map[fname](**fargs)
                                    tools_executed.append({"name": fname, "args": fargs, "result": fres})
                                except Exception as e:
                                    fres = {"status": "ERROR", "error": str(e)}
                            else:
                                fres = {"status": "ERROR", "error": f"Tool '{fname}' not recognized"}

                            resp_part = genai.protos.Part(
                                function_response=genai.protos.FunctionResponse(
                                    name=fname,
                                    response={"result": fres}
                                )
                            )
                            fn_response_parts.append(resp_part)

                        response = chat_session.send_message(
                            fn_response_parts,
                            generation_config={"temperature": 0.2, "max_output_tokens": 1000},
                            request_options={"timeout": 8.0}
                        )

                    if response and response.text:
                        generated_answer = response.text.strip()
                        break
                except Exception as e:
                    print(f"Notice: Gemini tool execution fallback on {target_model}: {e}")
                    continue"""

if old_gemini_call in content:
    content = content.replace(old_gemini_call, new_gemini_call, 1)
    print("gemini_call loop updated")
else:
    print("gemini_call target not found")

with open(ADAPTER_PATH, "w", encoding="utf-8") as f:
    f.write(content)
print("Phase 1 of adapter update saved.")
