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

Interactive, in the browser (tab **Eval**, select the eval set, run it):

```bash
PYTHONPATH=. uv run adk web evals
```

## Result (11 December 2026)

**4 of 4 eval cases passed**, every metric at 1.0: the tutor searched and then read the
concept in every case, the judge rated all answers as equivalent to the reference, and all
rubrics were met, including the refusal for the out-of-scope question.
