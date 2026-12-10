import json

path = r'C:\Users\lovek\.gemini\antigravity\brain\fb9d730f-6011-4596-bcb2-0def117992d6\.system_generated\logs\transcript.jsonl'
with open(path, 'r', encoding='utf-8') as f:
    for line in f:
        obj = json.loads(line)
        if obj.get('type') == 'USER_INPUT':
            step = obj.get('step_index')
            content = obj.get('content', '')
            media = obj.get('media', [])
            print(f"Step {step}: content={content[:60]!r} media_len={len(media) if media else 0}")
            if media:
                for m in media:
                    print(f"   media: {m.get('uri')}")

