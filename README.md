# CineLearn

CineLearn is a system for making personalized teaching videos. The aim is that a learner names a topic and gets an animated, narrated video that suits their level and interests.

This first phase covers one domain, data structures and algorithms (DSA), because the videos are built from a library of drawing parts (arrays, pointers, trees, graphs) and DSA topics share a small set of such structures. You give it a DSA topic such as "Binary Search" and it returns a video with animations, a voice and subtitles.

It is my B.Tech project at IIT Bhubaneswar, supervised by Dr. Shreya Ghosh and Dr. Abhik Jana.

## Sample videos

All videos below were made by Qwen3 models (8B, 14B or 32B, AWQ) served with vLLM on one NVIDIA L40. They are all in [one Google Drive folder](https://drive.google.com/drive/folders/1qPW09sn8N1VWjYnWACP6JZRbKdjY2wEh). "Score" is the overall grade from the five TEA scores described under [Results](#results), from 0 to 1.

### Fifteen of the best

| # | Topic | Model | Score | Video |
|---|---|---|---|---|
| 1 | Binary Search | Qwen3-32B | 0.89 | [watch](https://drive.google.com/file/d/1arL5bjQxYYtio2wLNMpeEaxy6RAzXFvI/view) |
| 2 | Lowest Common Ancestor in a BST | Qwen3-32B | 0.84 | [watch](https://drive.google.com/file/d/1dZvfROI806tjI8v-RFq8QONBAeGxM7j1/view) |
| 3 | Dutch National Flag partition | Qwen3-32B | 0.84 | [watch](https://drive.google.com/file/d/1hFXFc4MMc71dlku4XXSHbQ2Qt5cTuGVU/view) |
| 4 | Search in a Rotated Sorted Array | Qwen3-32B | 0.84 | [watch](https://drive.google.com/file/d/1t0AE_qT0YBEwo5Iz8Lk2xslkCpAfuNWT/view) |
| 5 | Breadth-First Search | Qwen3-32B | 0.79 | [watch](https://drive.google.com/file/d/1QSnE-7Mt1hankrBrhpHurA4j_56cQAPo/view) |
| 6 | Prim's Minimum Spanning Tree | Qwen3-32B | 0.79 | [watch](https://drive.google.com/file/d/11cFGCA_e2eb1fCLZCAuK1ePkQjRmF-yp/view) |
| 7 | Bellman-Ford shortest paths | Qwen3-8B | 0.79 | [watch](https://drive.google.com/file/d/1-wj3kHNv1YeDqNB_M5yb1nOxBcP8ASbE/view) |
| 8 | Longest Increasing Subsequence (DP) | Qwen3-32B | 0.79 | [watch](https://drive.google.com/file/d/1OygwUsVXIjxK4Fi60W7r4ZwPEcC6Q3Fs/view) |
| 9 | Floyd's cycle detection | Qwen3-32B | 0.79 | [watch](https://drive.google.com/file/d/1O4EjatJzTn8Ig2nw31Caod2xvBRdTtUl/view) |
| 10 | Level order traversal of a binary tree | Qwen3-32B | 0.79 | [watch](https://drive.google.com/file/d/1vv7ZAyh-NU98jSNXnwBSnASco1xpZ3A_/view) |
| 11 | Subset Sum (DP) | Qwen3-32B | 0.79 | [watch](https://drive.google.com/file/d/1jFOJhSy1skE4UtT-ZFy02eTzted5edg6/view) |
| 12 | Dijkstra's shortest paths | Qwen3-8B | 0.79 | [watch](https://drive.google.com/file/d/1QDu0U8IQWTB5SJ_8MXqRNiBb5ukXqxGp/view) |
| 13 | House Robber (DP) | Qwen3-32B | 0.79 | [watch](https://drive.google.com/file/d/1--r10rNEUdt5-sakwi_pfQk6eYk4riO3/view) |
| 14 | Extract Max from a max-heap | Qwen3-32B | 0.79 | [watch](https://drive.google.com/file/d/1CteZxKdGeDfb34fdIKX8jMonJAAZZ639/view) |
| 15 | Fractional Knapsack | Qwen3-32B | 0.79 | [watch](https://drive.google.com/file/d/1Z623tEtUCft1eLVrXmG6NTW2J0i5ihDz/view) |

Even these have flaws. The Prim video, for example, leaves two edges out of the heap picture although the voice says they are pushed. The grader's note for every video is in [`results/grades.jsonl`](results/grades.jsonl).

### Four that went wrong

| Topic | Model | Score | What went wrong | Video |
|---|---|---|---|---|
| Checking Anagrams | Qwen3-14B | 0.29 | The count array stays all zeros in every frame, and the voice repeats "initialized to zeros" seven times. | [watch](https://drive.google.com/file/d/1HkJ8efmDnMo1YruOMO6Urs6Zh6TN_u5k/view) |
| Sieve of Eratosthenes | Qwen3-8B | 0.33 | Only the complexity scene rendered. It writes counts into the sieve cells, `p` stays at 2 and no primes are marked. | [watch](https://drive.google.com/file/d/1c-35tY658p8ehBifiL_sTL_xXm_L9UjW/view) |
| Kruskal's Minimum Spanning Tree | Qwen3-14B | 0.29 | Only 1 of 5 scenes passed the checks: a single-node edge case with no graph and no edges. | [watch](https://drive.google.com/file/d/19sA5r6lPDvDihbAdU3M1Ow8u95GKhc4B/view) |
| Min-Heap Insertion | Qwen3-32B | 0.33 | Only 1 of 4 scenes passed. The array result is right, but the tree drawing is broken, and there is no intro and no heap property. | [watch](https://drive.google.com/file/d/1sWkpNOlcGzQc9M24FJHF40HDxufvIz3W/view) |

These show the main weakness: a scene that fails its checks three times is cut, so a video can lose most of its scenes. When the plan itself fails three times there is no video at all (15 of 100 topics at 32B).

### The same topic without the library

[House Robber by Qwen3-32B with no library](https://drive.google.com/file/d/14jb3q2YxSuNzEs2BhikH2QJeoKg9PfcM/view) (score 0.38). The model wrote one Manim script from one prompt. It is silent, and the title covers the house values. Compare it with video 13 above, made by the same model.

| CineLearn (0.79) | No library (0.38) |
|---|---|
| ![House Robber made with CineLearn](results/house_robber_ours_32b.png) | ![House Robber without the library](results/house_robber_baseline_32b.png) |

## Why a library

Text-to-video models such as Sora generate pixels, so nothing makes sure that a shape, a number or an algorithm step is correct. Systems like TheoremExplainAgent (TEA) and LASEV have an LLM write [Manim](https://www.manim.community/) code instead, and Manim draws exactly what the code says.

We first ran TEA with open models (Qwen3 8B, 14B and 32B). They could not write working Manim code: a scene that still crashed after 5 retries was dropped, and TEA needs every scene, so no topic produced a full video. Manim's error tells the model what broke but not how to fix it, so each retry was a guess.

So in CineLearn the LLM never writes raw Manim code. It decides what to teach and calls a small library of tested DSA components (an array row with pointers, a stack or queue, a tree, a graph, a hash table, a grid, a variable panel, text and formulas). Our code supplies everything that has to be exact:

* the numbers come from running the algorithm,
* the positions, sizes and colours come from the library,
* and a scene is checked against the algorithm's real run before it is rendered.

## Pipeline

```mermaid
flowchart TD
    T["Topic name + one-line description<br/>(eval_runs/topics_100.json)"] --> P

    subgraph PLAN["1 . Plan (LLM, one call, guided JSON)"]
        P["LLM writes topic.json:<br/>scenes with goals, a few example inputs (runs),<br/>and a Python reference function run(inp, trace)<br/>that emits a trace event at every step"]
    end

    P --> V1{"Schema valid?<br/>scenes numbered 1..N?<br/>inputs small enough to draw?"}
    V1 -- no --> RP
    V1 -- yes --> EX

    subgraph TRACE["2 . Trace (our code, no LLM)"]
        EX["AST allowlist on the function,<br/>then run it in an isolated Python process<br/>with a timeout, once per input"]
        EX --> TR["trace.json: every event with its fields<br/>(low=0, high=4, mid=2 ...)"]
    end

    TR --> V2{"Trace usable?<br/>events emitted, lists the video shows<br/>carried in the events, data fits a component"}
    V2 -- no --> RP
    V2 -- yes --> RC{"Result check (2 LLM calls, code hidden):<br/>work out the answer by hand,<br/>compare with the function's answer"}
    RC -- "function wrong" --> RP
    RP["Error messages go back to the LLM<br/>(at most 3 plan tries)"] --> P
    RP -. "3 tries failed" .-> NOV(["No video for this topic"])
    RC -- ok --> SC

    subgraph SCENES["3 . Scene code (LLM, once per scene)"]
        SC["Prompt: the plan, the trace tables,<br/>the API card (components, ops, size limits)<br/>and one example scene"]
        SC --> CODE["LLM writes SceneN.py using only<br/>from cinelearn.lib import *"]
    end

    CODE --> C1

    subgraph CHECKS["4 . Checks before rendering (our code)"]
        C1["Static: one import, only library calls,<br/>right arguments, no Manim, no coordinates"]
        C1 --> C2["Dry run with a silent voice:<br/>automatic layout, text above the size floor,<br/>no two ops on one element in a beat,<br/>a new sentence for every step"]
        C2 --> C3["Numbers: every number spoken is in the trace or the input"]
        C3 --> C4["Facts: '9 is less than 4' or '(0+4)/2 is 3' is caught"]
        C4 --> C5["Shown state: rows, tables, stacks and queues<br/>match the trace; values really move"]
        C5 --> C6["Inputs: data the voice talks about is on screen"]
        C6 --> C7["LaTeX: every formula compiles"]
    end

    C2 -. "only beat clashes" .-> SPLIT["Split the clashing beat in the code<br/>(no LLM call), check again"]
    SPLIT -.-> C1
    C7 --> OK{"All checks pass?"}
    OK -- no --> FIX["Messages that say what to change, e.g.<br/>'number 2.32 is not in the trace or the input'<br/>(at most 3 tries per scene)"]
    FIX --> CODE
    FIX -. "3 tries failed" .-> CUT(["Scene is cut"])
    OK -- yes --> R

    subgraph RENDER["5 . Render (our code)"]
        R["Manim renders at 1080p;<br/>each step's beats are spread over its sentence"]
        R --> VO["Kokoro TTS voice + subtitles"]
        VO --> J["ffmpeg joins the scenes that passed"]
    end

    J --> OUT(["Video with voice<br/>+ report.json with every try and check"])

    classDef llm fill:#fde7d4,stroke:#d9661b,color:#000
    classDef code fill:#ffffff,stroke:#1f3a68,color:#000
    class P,SC,CODE,RC llm
    class EX,TR,C1,C2,C3,C4,C5,C6,C7,SPLIT,R,VO,J code
```

Orange boxes are LLM calls. White boxes are our code.

A small example of how the pieces fit, for Binary Search looking for 7:

| Step | What it holds |
|---|---|
| Plan | input `[1,3,5,7,9]`, target 7, plus 3 more inputs (not found, first, last) |
| Trace | `step 1: low=0, high=4, mid=2` |
| Scene code | `row.point(name="mid", i=2)` with the sentence "mid is 2" |
| Checks | 2 is in the trace, so the sentence passes |
| Render | the video, with animations and voice |

## Results

We made videos for 100 DSA topics (arrays, searching and sorting, stacks and queues, trees, heaps, graphs, hashing, dynamic programming, greedy) with Qwen3 8B, 14B and 32B. Each topic was also made by the same model without the library ("No library": one Manim script from one prompt, with 2 repair tries, narration written as `# SAY:` comments). That is 600 videos in all, with no paid API.

### How the videos are graded

We use the five scores from TheoremExplainAgent (TEA). An LLM judge (Claude Opus 5.5) grades every video, as the TEA paper does with GPT-4o. It gets two things: the narration text (the subtitles for CineLearn, the `# SAY:` lines for No library) and 12 frames spread evenly over the whole video. It grades the video as a student would see it, so nothing that is only in the plan or the code earns credit.

| Score | 1 means | 0.5 means | 0 means |
|---|---|---|---|
| Accuracy and depth | everything said and shown is correct, the algorithm runs fully on a real example, each step's reason is explained, complexity is given | mostly right but shallow, or one real mistake | wrong algorithm, wrong result, or almost no content |
| Logical flow | idea, then the example step by step, then a summary, with no repetition | can be followed, but jumps or repeats | no clear order |
| Visual relevance | the picture shows what the voice is explaining at that moment | partly matches; some frames are only text | visuals unrelated to the topic |
| Element layout | nothing overlaps or is cut off, text is readable | some overlap or crowding | frequent overlap or cut-off text |
| Visual consistency | same colours, positions and fonts throughout, smooth changes, no blank frames | some jumps or a few blank frames | messy or mostly blank |

Each score is 0, 0.25, 0.5, 0.75 or 1, and the judge writes a one-line reason for each. The overall score is the geometric mean of the five, so a 0 on any one of them makes the overall 0. A topic with no video (plan failed or no scene rendered) gets 0 on everything. If some scenes are missing, the judge grades what is there, and the missing parts lower accuracy and flow.

### Scores

| Model | System | Overall | Videos made | Overall of videos made | Median length |
|---|---|---|---|---|---|
| 32B | CineLearn | **0.56** | 85 | **0.66** | 2:15 |
| 32B | No library | 0.44 | 95 | 0.46 | 0:35 |
| 14B | CineLearn | 0.33 | 59 | **0.56** | 2:15 |
| 14B | No library | **0.38** | 87 | 0.44 | 0:32 |
| 8B | CineLearn | **0.41** | 72 | **0.58** | 1:54 |
| 8B | No library | 0.14 | 65 | 0.21 | 0:28 |

* At 32B, CineLearn scores 0.56 against 0.44 and is better on 75 of the 100 topics.
* Layout gains the most: 0.59 against 0.37 at 32B. Without the library, layout falls to 0.13 at 8B, while CineLearn stays at 0.50.
* At 14B CineLearn loses overall only because fewer topics got a video (59 against 87): on 25 of the 41 topics without a video, the plan failed all 3 tries.
* No library still scores 0.44 at 32B because its videos are short and silent and the grader sees 12 frames and the text, not length. One short file almost always renders, so it makes more videos, while CineLearn stops after 3 failed tries.

The full tables are in [`results/final_tables.md`](results/final_tables.md), and every grade, with the grader's note, is in [`results/grades.jsonl`](results/grades.jsonl). In run names, `s100` is CineLearn and `bl100` is No library, `q32`, `q14` and `q8` are the model sizes, and `p1` to `p3` are the three parts each set of 100 topics was run in.

Limits: one run per topic, one automatic judge, and no ratings from students yet.

## Repository layout

```
cinelearn/
  lib/                 the component library and CineScene (the base class of every scene)
    components/        ArrayRow, VarPanel, SequenceView, TreeView, GraphView, HashTableView,
                       GridView, TitleText, Bullets, Formula
  registry.py          what each component accepts and its size limits
  api_card.py          the component list the LLM sees, built from registry.py
  llm_plan.py          plan prompt, JSON checks, repair loop, OpenAI-compatible client
  executor.py          runs the reference function safely and collects the trace
  result_check.py      checks the function's final answer with two LLM calls
  llm_code.py          all scene checks (static, numbers, facts, shown state, inputs, ...)
  llm_video.py         the whole pipeline for one topic
  baseline.py          the No library baseline
  layout.py, graph_layout.py   automatic layout and graph node positions
  narration.py         turns symbols into words the voice can say
  voice.py, combine.py Kokoro voice and video joining, taken from TheoremExplainAgent
  rerender.py, redo_scenes.py  render an earlier run again, or redo only its failed scenes
  prompts/             the prompts and the example scene
  tests/               offline tests (python -m cinelearn.tests.test_spec)
eval_runs/
  topics_100.json      the 100 topics
  run_set.sh           CineLearn on every topic of a topics file
  run_baseline_set.sh  No library on every topic
  grade_prep.py        12-frame grids and narration text for grading
  add_grade.py, summary.py, run_stats.py, failures.py, repeat_check.py   result tools
results/               grades, final tables and the House Robber frames
```

## Running it

You need Python 3.12, LaTeX (TinyTeX is enough), ffmpeg, and an OpenAI-compatible LLM server such as vLLM.

```bash
pip install -r requirements.txt

# an LLM server, for example
vllm serve Qwen/Qwen3-32B-AWQ --port 8765 --max-model-len 20480 --reasoning-parser qwen3
export OPENAI_API_BASE=http://127.0.0.1:8765/v1
export OPENAI_API_KEY=local

# Kokoro voice files, in the environment or in a .env file
export KOKORO_MODEL_PATH=/path/to/kokoro-v0_19.onnx
export KOKORO_VOICES_PATH=/path/to/voices.bin
export KOKORO_DEFAULT_VOICE=af KOKORO_DEFAULT_SPEED=1.0 KOKORO_DEFAULT_LANG=en-us

# offline tests (no GPU, no LLM)
python -m cinelearn.tests.test_spec

# one topic
python -m cinelearn.llm_video --topic "Binary Search" --topics_file eval_runs/topics_100.json \
    --out results/binary_search --model Qwen/Qwen3-32B-AWQ

# all 100 topics, then the baseline
CL_MODEL=Qwen/Qwen3-32B-AWQ bash eval_runs/run_set.sh s100_q32 eval_runs/topics_100.json
CL_MODEL=Qwen/Qwen3-32B-AWQ bash eval_runs/run_baseline_set.sh bl100_q32 eval_runs/topics_100.json
```

The video lands in `results/binary_search/binary_search/binary_search_combined_partial.mp4` (the name ends in `_partial` even when every scene rendered). `report.json` next to it lists every try of every scene and which checks failed.

## Next phase

1. Personalization, the main idea of the CineLearn proposal that phase 1 did not build: the learner gives a skill level and interests, and the video changes its depth, explains with an analogy from those interests (BFS and DFS as two explorers in a maze), and ends with 3 MCQs.
2. More library parts, for example a side-by-side view that compares two algorithms, so more topics can be shown.
3. A dataset of working Manim code, used to fine-tune an open model.
4. Student ratings on a sample of videos, to check the automatic judge.

## Credits

* M. Ku et al. TheoremExplainAgent: Towards Video-based Multimodal Explanations for LLM Theorem Understanding. ACL 2025. Its grading rubric is used here, and `voice.py` and `combine.py` are taken from its code.
* L. Yan et al. Beyond End-to-End Video Models: An LLM-Based Multi-Agent System for Educational Video Generation (LASEV). KDD 2026.
* The Manim Community Developers. Manim, v0.18.
* hexgrad. Kokoro-82M text-to-speech.
* S. Ghosh, A. Jana. CineLearn: Multi-Agent Reasoning for Personalized Educational Video Generation. Project proposal, IIT Bhubaneswar, 2025.

Author: Mohammad Ateeq Ahmad (23CS02016), Department of Computer Science and Engineering, IIT Bhubaneswar.
