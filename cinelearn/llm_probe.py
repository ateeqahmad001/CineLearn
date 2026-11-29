"""Check what the running vLLM server supports before the planner runs.

    python -m cinelearn.llm_probe [--model Qwen/Qwen3-14B-AWQ]

1. the model is listed
2. plain chat: the reasoning parser separates thinking from the answer
3. JSON schema via OpenAI "response_format" (thinking still free, answer forced to the schema)
4. JSON schema via vLLM's own "structured_outputs" field
5. the server accepts the real TopicSpec and SceneSpec schemas (thinking off, short answer)
"""
import argparse
import json
import os
import time

import requests

from cinelearn.spec import SceneSpec, TopicSpec

SMALL = {"type": "object", "properties": {"product": {"type": "integer"}, "sure": {"type": "string", "enum": ["yes", "no"]}},
         "required": ["product", "sure"], "additionalProperties": False}
PROSE = "What is 17 times 23? Explain your answer in two sentences of prose."


def post(base, body):
    t0 = time.time()
    r = requests.post(base + "/chat/completions", json=body, timeout=900)
    dt = round(time.time() - t0, 1)
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}: {r.text[:300]}", dt
    msg = r.json()["choices"][0]["message"]
    return msg, None, dt


def check_small(msg):
    content = (msg.get("content") or "").strip()
    reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
    try:
        obj = json.loads(content)
        ok = set(obj) == {"product", "sure"} and isinstance(obj["product"], int) and obj["sure"] in ("yes", "no")
    except json.JSONDecodeError:
        obj, ok = None, False
    return ok, f"content={content[:80]!r} reasoning_chars={len(reasoning)} correct_product={bool(obj) and obj.get('product') == 391}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-14B-AWQ")
    a = ap.parse_args()
    base = os.environ.get("OPENAI_API_BASE", "http://127.0.0.1:8765/v1").rstrip("/")
    results = []

    ids = [m["id"] for m in requests.get(base + "/models", timeout=30).json()["data"]]
    results.append(("1 model listed", a.model in ids, f"models={ids}"))

    msg, err, dt = post(base, {"model": a.model, "messages": [{"role": "user", "content": PROSE}], "max_tokens": 4000})
    if err:
        results.append(("2 plain chat", False, err))
    else:
        reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
        content = msg.get("content") or ""
        results.append(("2 plain chat", bool(reasoning) and "<think>" not in content,
                        f"{dt} s, reasoning_chars={len(reasoning)}, content={content[:80]!r}"))

    for label, extra in [("3 response_format json_schema",
                          {"response_format": {"type": "json_schema", "json_schema": {"name": "small", "schema": SMALL}}}),
                         ("4 structured_outputs json", {"structured_outputs": {"json": SMALL}})]:
        msg, err, dt = post(base, {"model": a.model, "messages": [{"role": "user", "content": PROSE}],
                                   "max_tokens": 4000, **extra})
        if err:
            results.append((label, False, err))
        else:
            ok, info = check_small(msg)
            results.append((label, ok, f"{dt} s, {info}"))

    for label, schema in [("5a TopicSpec schema accepted", TopicSpec.model_json_schema()),
                          ("5b SceneSpec schema accepted", SceneSpec.model_json_schema())]:
        msg, err, dt = post(base, {"model": a.model, "max_tokens": 300,
                                   "messages": [{"role": "user", "content": "Output an example JSON object."}],
                                   "chat_template_kwargs": {"enable_thinking": False},
                                   "response_format": {"type": "json_schema", "json_schema": {"name": "s", "schema": schema}}})
        results.append((label, err is None, err or f"{dt} s, starts with {(msg.get('content') or '')[:60]!r}"))

    for name, ok, info in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {info}")


if __name__ == "__main__":
    main()
