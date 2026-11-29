"""LLM planner: prompt A -> topic.json, prompt B -> sceneN.json, with validator-driven repair.

    python -m cinelearn.llm_plan --topic "Binary Search" --out results/plan_test [--guided]

Talks to the OpenAI-compatible server at $OPENAI_API_BASE (vLLM). Writes:
  <out>/spec/          topic.json + sceneN.json that passed all checks (input for run_spec)
  <out>/llm_raw/       every response (content and reasoning), one file per attempt
  <out>/llm_log.json   per spec: attempts, errors per attempt, tokens, seconds, final status
"""
import argparse
import json
import os
import re
import time

import requests
from pydantic import ValidationError

from cinelearn import api_card, executor, registry
from cinelearn.spec import SceneSpec, SpecError, TopicSpec, expand_scene, pydantic_errors

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAX_REPAIRS = 2
# No max_tokens by default: vLLM then allows whatever context is left, which fits any server's
# --max-model-len (a fixed 16000 fails on a 20k-context server, since prompt + 16000 > 20480).
MAX_TOKENS = None
TEMPERATURE = 0.7


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def fill(template, **values):
    for k, v in values.items():
        template = template.replace(f"<<{k}>>", v)
    assert "<<" not in template, re.findall(r"<<\w+>>", template)
    return template


def parse_json(content):
    """Return (obj, error). Accepts optional ```json fences or text around one object."""
    text = content.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return None, "the response contains no JSON object"
    try:
        return json.loads(text[start:end + 1]), None
    except json.JSONDecodeError as e:
        return None, f"the response is not valid JSON: {e}"


class Client:
    def __init__(self, base, model, guided):
        self.url = base.rstrip("/") + "/chat/completions"
        self.model, self.guided = model, guided

    def chat(self, messages, schema=None, name="spec"):
        body = {"model": self.model, "messages": messages, "temperature": TEMPERATURE}
        if MAX_TOKENS is not None:
            body["max_tokens"] = MAX_TOKENS
        if self.guided and schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": name, "schema": schema}}
        t0 = time.time()
        r = requests.post(self.url, json=body, timeout=3600)
        r.raise_for_status()
        out = r.json()
        msg = out["choices"][0]["message"]
        return {
            "content": msg.get("content") or "",
            "reasoning": msg.get("reasoning_content") or msg.get("reasoning") or "",
            "finish_reason": out["choices"][0].get("finish_reason"),
            "usage": out.get("usage", {}),
            "seconds": round(time.time() - t0, 1),
        }


def validator_tag(err):
    """Map an error message to the validator that produced it (for the report)."""
    rules = [("V1 json", ["not valid JSON", "no JSON object"]),
             ("V1 schema", [": Field required", "Extra inputs", "Input should", "String should", "List should",
                            "at least", "at most"]),
             ("V2 code", ["reference_impl line", "must define a top-level", "syntax error"]),
             ("V3 exec", ["reference_impl failed", "timed out", "no events emitted", "is reserved", "events; max"]),
             ("V5 narration", ["narration"]),
             ("V6 latex", ["LaTeX"]),
             ("V4 references", [""])]
    for tag, keys in rules:
        if any(k in err for k in keys):
            return tag
    return "other"


def run_spec_loop(client, first_prompt, validate, schema, name, raw_dir, log):
    """One spec: first attempt + up to MAX_REPAIRS repairs. Returns the valid object or None."""
    messages = [{"role": "user", "content": first_prompt}]
    repair = read(os.path.join(HERE, "prompts", "prompt_repair.txt"))
    for attempt in range(MAX_REPAIRS + 1):
        res = client.chat(messages, schema, name)
        with open(os.path.join(raw_dir, f"{name}_try{attempt}.txt"), "w", encoding="utf-8") as f:
            f.write(res["content"])
        with open(os.path.join(raw_dir, f"{name}_try{attempt}_reasoning.txt"), "w", encoding="utf-8") as f:
            f.write(res["reasoning"])
        obj, err = parse_json(res["content"])
        errors = [err] if err else validate(obj)
        if res["finish_reason"] == "length":
            errors.insert(0, "the response was cut off (no room left in the context); write a shorter answer")
        log["attempts"].append({"errors": errors, "tags": sorted({validator_tag(e) for e in errors}),
                                "seconds": res["seconds"], "finish_reason": res["finish_reason"],
                                "prompt_tokens": res["usage"].get("prompt_tokens"),
                                "completion_tokens": res["usage"].get("completion_tokens"),
                                "reasoning_chars": len(res["reasoning"])})
        print(f"  {name} attempt {attempt}: {'ok' if not errors else f'{len(errors)} errors'} ({res['seconds']} s)")
        if not errors:
            log["status"] = "valid_first_try" if attempt == 0 else f"valid_after_{attempt}_repair"
            return obj
        messages += [{"role": "assistant", "content": res["content"]},
                     {"role": "user", "content": fill(repair, ERRORS="\n".join(f"- {e}" for e in errors[:20]))}]
    log["status"] = "failed"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--topics_file", default=os.path.join(ROOT, "eval_runs", "topics_100.json"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-14B-AWQ")
    ap.add_argument("--guided", action="store_true", help="JSON-schema structured outputs (vLLM)")
    ap.add_argument("--no_latex_check", action="store_true")
    a = ap.parse_args()

    topics = {t["theorem"]: t["description"] for t in json.load(open(a.topics_file, encoding="utf-8"))}
    description = topics[a.topic]
    spec_dir, raw_dir = os.path.join(a.out, "spec"), os.path.join(a.out, "llm_raw")
    os.makedirs(spec_dir, exist_ok=True)
    os.makedirs(raw_dir, exist_ok=True)
    client = Client(os.environ.get("OPENAI_API_BASE", "http://127.0.0.1:8765/v1"), a.model, a.guided)
    ex_dir = os.path.join(HERE, "prompts", "example")
    report = {"topic": a.topic, "model": a.model, "guided": a.guided, "temperature": TEMPERATURE,
              "max_repairs": MAX_REPAIRS, "specs": {}}
    t_start = time.time()

    # ---- prompt A: topic spec
    components = api_card.plan_components()
    prompt_a = fill(read(os.path.join(HERE, "prompts", "prompt_topic.txt")), TOPIC=a.topic, DESCRIPTION=description,
                    COMPONENTS=components, EXAMPLE_TOPIC=read(os.path.join(ex_dir, "topic.json")).strip())
    state = {}

    def validate_topic(obj):
        try:
            topic = TopicSpec(**obj)
        except ValidationError as e:
            return pydantic_errors(e, "topic")
        except TypeError:
            return ["the JSON must be an object"]
        errs = []
        if topic.topic != a.topic:
            errs.append(f"topic: must be exactly {a.topic!r}")
        if any(s.mode != "library" for s in topic.scenes):
            errs.append("scenes: mode must be \"library\" for every scene")
        if [s.n for s in topic.scenes] != list(range(1, len(topic.scenes) + 1)):
            errs.append("scenes: n must be 1, 2, 3, ... in order")
        try:
            state["trace"] = executor.execute(topic.reference_impl, [r.model_dump() for r in topic.runs],
                                              os.path.join(a.out, "tmp"))
        except executor.ExecError as e:
            errs += e.args[0]
        state["topic"] = topic
        return errs

    print("prompt A (topic spec)")
    log_a = report["specs"]["topic"] = {"attempts": []}
    topic_obj = run_spec_loop(client, prompt_a, validate_topic, TopicSpec.model_json_schema(), "topic", raw_dir, log_a)
    if topic_obj is None:
        report["seconds"] = round(time.time() - t_start, 1)
        json.dump(report, open(os.path.join(a.out, "llm_log.json"), "w", encoding="utf-8"), indent=1)
        raise SystemExit("topic spec failed after repairs; see llm_log.json")
    topic, trace = state["topic"], state["trace"]
    json.dump(topic_obj, open(os.path.join(spec_dir, "topic.json"), "w", encoding="utf-8"), indent=1)
    json.dump(trace, open(os.path.join(a.out, "trace.json"), "w", encoding="utf-8"), indent=1)

    # ---- prompt B: one call per scene
    events = json.dumps(executor.event_schema(trace), indent=1)
    template_b = read(os.path.join(HERE, "prompts", "prompt_scene.txt"))
    for entry in topic.scenes:
        n = entry.n
        prompt_b = fill(template_b, TOPIC_SPEC=json.dumps(topic_obj, indent=1), EVENTS=events, N=str(n),
                        SCENE_ENTRY=json.dumps(entry.model_dump()), API_CARD=api_card.card(),
                        EXAMPLE_SCENE=read(os.path.join(ex_dir, "scene2.json")).strip())

        def validate_scene(obj, n=n):
            try:
                scene = SceneSpec(**obj)
            except ValidationError as e:
                return pydantic_errors(e, f"scene {n}")
            except TypeError:
                return ["the JSON must be an object"]
            if scene.n != n:
                return [f"scene: n must be {n}"]
            try:
                comps, steps = expand_scene(scene, topic, trace)
            except SpecError as e:
                return e.errors
            if a.no_latex_check:
                return []
            from cinelearn.lib.latex import check_formulas
            formulas = [c["args"]["latex"] for c in comps if c["type"] == "Formula"]
            formulas += [o["args"]["latex"] for st in steps for b in st["beats"] for o in b if o["do"] == "transform_to"]
            return check_formulas(formulas, os.path.join(a.out, "tmp")) if formulas else []

        print(f"prompt B (scene {n})")
        log_b = report["specs"][f"scene{n}"] = {"attempts": []}
        obj = run_spec_loop(client, prompt_b, validate_scene, SceneSpec.model_json_schema(), f"scene{n}", raw_dir, log_b)
        if obj is not None:
            json.dump(obj, open(os.path.join(spec_dir, f"scene{n}.json"), "w", encoding="utf-8"), indent=1)

    # ---- summary
    report["seconds"] = round(time.time() - t_start, 1)
    statuses = {k: v["status"] for k, v in report["specs"].items()}
    report["summary"] = {
        "specs": len(statuses),
        "valid_first_try": sum(s == "valid_first_try" for s in statuses.values()),
        "valid_after_repair": sum(s.startswith("valid_after") for s in statuses.values()),
        "failed": sum(s == "failed" for s in statuses.values()),
        "error_tags": sorted({t for v in report["specs"].values() for at in v["attempts"] for t in at["tags"]}),
    }
    json.dump(report, open(os.path.join(a.out, "llm_log.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps({"statuses": statuses, **report["summary"], "seconds": report["seconds"]}, indent=1))


if __name__ == "__main__":
    main()
