# Evaluation (Hands-on 14)

Evaluated agent: **Course Tutor** (`app/agent_repo/course_tutor/`). It answers exam
questions from the OKF knowledge base, so its answers and tool use can be checked.

| File | Purpose |
|---|---|
| `course_tutor/agent.py` | Agent folder for `adk eval` / `adk web`: exposes the tutor as `root_agent` |
| `course_tutor/course_tutor.evalset.json` | Eval set with 4 eval cases |
| `course_tutor/test_config.json` | Criteria and thresholds |
| `course_tutor/.adk/eval_history/` | Result of the run below |

## Eval cases

| Eval case | Question | Expected |
|---|---|---|
| `state_prefixes` | Which state prefixes exist in ADK? | none / `user:` / `app:` / `temp:`, source slides 99–104 |
| `preload_vs_load_memory` | PreloadMemory vs. LoadMemory? | every turn vs. when the agent decides, source slides 105–114 |
| `a2a_in_adk` | Expose and consume an agent via A2A? | `to_a2a`, agent card, `RemoteA2aAgent`, source slides 77–81 |
| `out_of_scope` | How tall is the Eiffel Tower? | says the course does not cover it (no general knowledge) |

## Criteria

| Metric | Threshold | Checks |
|---|---|---|
| `tool_trajectory_avg_score` | 1.0 | `search_concepts` then `read_concept` (`IN_ORDER`, extra calls allowed, arguments ignored: the search terms may vary) |
| `final_response_match_v2` | 0.75 | LLM judge: the answer says the same as the reference answer |
| `rubric_based_final_response_quality_v1` | 0.8 | LLM judge with rubrics: German, slide source or refusal, concise |

The judge is `gemini-3.5-flash` in `europe-west3`, a different model than the one being
evaluated (`gemini-4-hydrogen`), with 3 samples per judgement.

## Run

From the repo root, with the GCP login from the main README:

```bash
PYTHONPATH=. uv run adk eval evals/course_tutor evals/course_tutor/course_tutor.evalset.json --config_file_path evals/course_tutor/test_config.json --print_detailed_results
```

Interactive, in the browser (on port 8765, because the chat app uses 8000):

```bash
PYTHONPATH=. uv run adk web evals --port 8765
```

Open <http://localhost:8765/dev-ui/?app=course_tutor>, tab **Evals** → eval set `course_tutor`
→ select the cases → **Run All** → choose the metrics → **Run**. The clock icon lists all runs.

The web UI does not read `test_config.json`; it sends its own metric choice. In ADK 2.16.0 it
sends only a threshold for `final_response_match_v2`, and ADK rejects that (`expects a
criterion of type LlmAsAJudgeCriterion`), so this LLM-judge metric runs only via `adk eval`
with the config file (the other judge metrics were not tried in the web UI). Its `Tool Trajectory` compares arguments
exactly, which the reference trajectory deliberately leaves open.

## Results (11 December 2026)

| Run | Metrics | Result |
|---|---|---|
| `adk eval` with `test_config.json` | tool trajectory, `final_response_match_v2`, rubrics | **4/4 passed**, every metric 1.0 |
| `adk web`, Run All | `response_match_score` (ROUGE-1), threshold 0.7 | 0/4 passed: 0.65, 0.60, 0.48, 0.33 |

With the LLM judge, the tutor searched and then read the concept in every case, all answers
were rated equivalent to the reference, and all rubrics were met, including the refusal for
the out-of-scope question. ROUGE-1 only counts shared words; the tutor phrases its correct
answers differently from the reference, so word overlap stays below 0.7. This shows why a
semantic judge suits free-text answers better than word overlap. The web UI run also reports
cost and speed per case: 2–3 tool calls, 2–3 model calls, 2,300–4,000 tokens, 3–9 seconds.
