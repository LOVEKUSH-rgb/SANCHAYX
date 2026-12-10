import json

path = r'C:\Users\lovek\.gemini\antigravity\brain\fb9d730f-6011-4596-bcb2-0def117992d6\.system_generated\logs\transcript.jsonl'
with open(path, 'r', encoding='utf-8') as f:
    for line in f:
        obj = json.loads(line)
        if obj.get('step_index', 0) >= 10116:
            step = obj.get('step_index')
            source = obj.get('source')
            stype = obj.get('type')
            media = obj.get('media', [])
            content = obj.get('content', '')
            print(f"Step {step}: source={source} type={stype} media_len={len(media)} content={content[:80]!r}")

