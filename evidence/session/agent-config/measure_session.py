#!/usr/bin/env python3
"""Token/tool summary of Claude Code session transcripts (dedupes streamed entries by message id).

usage: measure_session.py <session.jsonl>...
"""
import json
import sys

for path in sys.argv[1:]:
    seen, first, prompt, out, tools, model = set(), None, 0, 0, [], None
    for line in open(path):
        o = json.loads(line)
        if o.get("type") != "assistant":
            continue
        m = o["message"]
        tools += [b["name"] for b in m.get("content", []) if b.get("type") == "tool_use"]
        mid, u = m.get("id"), m.get("usage")
        if not u or mid in seen:
            continue
        seen.add(mid)
        p = u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0)
        first = p if first is None else first
        prompt += p
        out += u.get("output_tokens", 0)
        model = m.get("model")
    print(json.dumps({"session": path.rsplit("/", 1)[-1][:8], "model": model, "api_calls": len(seen), "first_call_prompt": first,
                      "sum_prompt": prompt, "sum_output": out, "tool_calls": len(tools)}, ensure_ascii=False))
