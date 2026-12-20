# Failure modes

Each row below points to a test in the offline suite, which needs no API key. Run one example's suite with `uv run pytest examples/<ch>/<example>/tests -q`; the CI workflow (`.github/workflows/ci.yml`) runs `uv run pytest "$d" -q` in a loop over `examples/*/*/tests`, one pytest process per example. Tests marked `live` are excluded by default (`addopts = '-m "not live"'` in `pyproject.toml`).

As of 19 December 2026.

## Kinds of failure

| Kind | What it means here |
| --- | --- |
| Model call fails or times out | The provider is unreachable, returns an error, or does not answer in time. |
| Rate limit (HTTP 429) and retry | A caller is told to slow down. The only 429 in this repository is the one the compliance proxy sends to its own callers. |
| Malformed or truncated model output | The reply is not valid JSON, is not the expected shape, or is empty. |
| Output fails schema validation | The reply parses but a typed schema rejects it. |
| Empty, partial or noisy input | A document, field or reply is missing, blank or carries extra characters. |
| Tool or external service fails | A tool, subprocess, HTTP service or MCP server raises or cannot be reached. |
| Crash and resume | State saved on disk is loaded again and the run continues from it. |
| Limit reached (steps, tokens, budget, loop) | A cap on iterations, tokens, time or rounds stops the run. |
| Unsafe input or action refused | A request, path or sender is blocked before any model or tool call. |

## Index

### 1. Model call fails or times out

| Example | What the code does | Test |
| --- | --- | --- |
| `examples/ch04-agentic-shift/research-loop` | `SafeAnthropic` catches any exception from the real client and answers from the offline client, so the loop still finishes. | `examples/ch04-agentic-shift/research-loop/tests/test_llm.py::test_a_failing_provider_falls_back_to_the_deterministic_loop` |
| `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | `complete_json` catches any error from the HTTP call and returns `None`; the proposer then uses its scripted plans. | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_llm.py::test_provider_failure_degrades_to_none_instead_of_raising` |
| `examples/ch13-advanced-agentic/personal-agent` | The orchestrator catches an exception from the model call and returns a failure result with reason `llm_error`; nothing is raised. | `examples/ch13-advanced-agentic/personal-agent/tests/test_orchestrator.py::test_llm_failure_is_a_typed_result_not_an_exception` |
| `examples/ch14-observability-testing-economics/observable-agent` | The OpenRouter agent and verifier clients catch the provider error and return the deterministic offline reply; the error text is not passed on. | `examples/ch14-observability-testing-economics/observable-agent/tests/test_llm.py::test_a_raising_provider_degrades_to_the_offline_output` |
| `examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper` | `with_timeout` stops waiting after the deadline and raises `TimeoutError` with a label; the request also carries the SDK timeout. | `examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/tests/test_gemini_client.py::test_with_timeout_raises_a_labelled_timeout_error_when_the_operation_stalls` |
| `examples/ch08-kanban-pattern/multi-agent-etl` | If an agent raises, the board stops in status `ERRORED`, keeps the error text, and leaves the card where it failed. | `examples/ch08-kanban-pattern/multi-agent-etl/tests/test_kanban.py::test_an_agent_failure_errors_the_board` |

### 2. Rate limit (HTTP 429) and retry

| Example | What the code does | Test |
| --- | --- | --- |
| `examples/ch15-governance/compliance-proxy` | A sliding-window limiter counts requests per agent; over the limit the proxy answers 429 with a retry-after message. | `examples/ch15-governance/compliance-proxy/tests/test_server.py::test_rate_limits_repeated_requests_from_the_same_agent` |

### 3. Malformed or truncated model output

| Example | What the code does | Test |
| --- | --- | --- |
| `examples/ch10-team-archetypes/archetype-arena` | `Agent.ask` parses the reply; on invalid JSON or a schema mismatch it sends the error back once and asks again. | `examples/ch10-team-archetypes/archetype-arena/tests/test_agent.py::test_agent_ask_retries_once_on_a_schema_invalid_reply_then_succeeds` |
| `examples/ch10-team-archetypes/archetype-arena` | After a second unparseable reply `Agent.ask` raises `RuntimeError`. | `examples/ch10-team-archetypes/archetype-arena/tests/test_agent.py::test_agent_ask_raises_after_two_unparseable_replies` |
| `examples/ch03-agentic-patterns/patterns-sampler` | `parse_json` returns a result with an error string such as `invalid JSON: ...` instead of raising, for the caller to feed back. | `examples/ch03-agentic-patterns/patterns-sampler/tests/test_llm.py::test_parse_json_rejects_invalid_json_with_typed_error` |
| `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | If the reply is not valid JSON the proposer falls back to its scripted plans and the loop still converges. | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_propose.py::test_key_and_unparseable_reply_or_network_error_fall_back_the_same_way` |
| `examples/ch15-governance/compliance-proxy` | A successful upstream reply with a non-JSON body is not relayed; the proxy returns 502 and counts a breaker failure. | `examples/ch15-governance/compliance-proxy/tests/test_proxy_handler.py::test_rejects_successful_non_json_upstream_bodies_as_bad_gateway` |
| `examples/ch14-observability-testing-economics/observable-agent` | A verifier reply that is neither `PASS` nor `REJECT: ...` counts as a rejection, with the raw text as the reason. | `examples/ch14-observability-testing-economics/observable-agent/tests/test_verifier.py::test_non_pass_non_reject_reply_is_a_reject_with_the_raw_text_as_reason` |

### 4. Output fails schema validation

| Example | What the code does | Test |
| --- | --- | --- |
| `examples/ch16-future-scalable-evolving/hybrid-agent` | `safe_parse_plan` returns `None` for a bad plan; the loop records `{"rejected": "schema"}` and asks again. | `examples/ch16-future-scalable-evolving/hybrid-agent/tests/test_orchestrator.py::TestExhaustionWritesAReflection::test_schema_reject_is_captured_and_the_loop_continues` |
| `examples/ch03-agentic-patterns/patterns-sampler` | `call_tool` validates arguments with pydantic and returns an error result; the next model turn sees it and sends valid arguments. | `examples/ch03-agentic-patterns/patterns-sampler/tests/test_patterns.py::test_p03_invalid_args_fed_back_then_valid_retry_succeeds` |
| `examples/ch04-agentic-shift/research-loop` | A tool call with a query under three characters fails `WebSearchInput` validation and the pydantic `ValidationError` propagates; it is not recovered. | `examples/ch04-agentic-shift/research-loop/tests/test_loop.py::test_raises_when_the_llm_emits_a_query_shorter_than_three_chars` |
| `examples/ch05-agentic-data/memory-data` | `generate_object` checks the model's object against the schema; an invalid object returns the caller's fallback value, not an exception. | `examples/ch05-agentic-data/memory-data/tests/test_llm.py::test_generate_object_falls_back_when_the_model_returns_an_invalid_object` |
| `examples/ch12-mcp-protocol/enterprise-telemetry` | The MCP tool declares `min_length` on `customerId`; a short id comes back as a result with `isError` set, not as an exception. | `examples/ch12-mcp-protocol/enterprise-telemetry/tests/test_mcp_stdio.py::test_b1_invalid_input_is_returned_as_is_error_never_raised` |
| `examples/ch06-memory-patterns/experience-buffer` | `ExperienceBuffer.add` validates each record with pydantic and raises `ValidationError` for a negative priority or an unknown outcome. | `examples/ch06-memory-patterns/experience-buffer/tests/test_buffer.py::test_pydantic_validation_rejects_malformed_records` |

### 5. Empty, partial or noisy input

| Example | What the code does | Test |
| --- | --- | --- |
| `examples/ch01-landscape/enterprise-risk-auditor` | `run_compliance_check` on empty document text reports every policy as a gap. | `examples/ch01-landscape/enterprise-risk-auditor/tests/test_compliance.py::test_flags_all_policies_when_docs_are_empty` |
| `examples/ch01-landscape/enterprise-risk-auditor` | If the scraper reply has no markdown (null, unsuccessful, or empty), the Firecrawl scraper returns the no-docs fallback text. | `examples/ch01-landscape/enterprise-risk-auditor/tests/test_auditor.py::test_firecrawl_scraper_falls_back_when_markdown_is_missing` |
| `examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper` | The extractors return no modality, no findings and no summary when the reply has none of the expected sections; the analysis still succeeds. | `examples/ch17-ethics-alignment-sustainability/AgenticMedicalImagingHelper/tests/test_gemini_client.py::TestAnalyzeImage::test_no_modality_and_no_findings_when_response_has_no_patterns` |
| `examples/ch15-governance/compliance-proxy` | A message with `content: None` is allowed by the firewall instead of causing an error. | `examples/ch15-governance/compliance-proxy/tests/test_heuristic_firewall.py::test_handles_null_message_content_gracefully` |
| `examples/ch01-landscape/customer-support` | `check_refund_eligibility` for an unknown order id returns a not-eligible result with a reason, not an exception. | `examples/ch01-landscape/customer-support/tests/test_orders.py::test_unknown_order_is_a_miss_not_a_crash` |
| `examples/ch13-advanced-agentic/personal-agent` | A missing pairing file loads as an empty allowlist rather than an error. | `examples/ch13-advanced-agentic/personal-agent/tests/test_pairing.py::test_an_absent_file_is_an_empty_allowlist_not_an_error` |

### 6. Tool or external service fails

| Example | What the code does | Test |
| --- | --- | --- |
| `examples/ch01-landscape/enterprise-risk-auditor` | If the Firecrawl call raises (here a connection error), the scraper returns the checked-in fixture page. | `examples/ch01-landscape/enterprise-risk-auditor/tests/test_auditor.py::test_firecrawl_scraper_degrades_to_the_fixture_when_the_call_raises` |
| `examples/ch16-future-scalable-evolving/hybrid-agent` | `HttpMcpClient.call_tool` catches a connection failure and returns a dict with an `error` key, so the trace shows it. | `examples/ch16-future-scalable-evolving/hybrid-agent/tests/test_mcp_server.py::test_an_unreachable_server_becomes_an_error_value` |
| `examples/ch16-future-scalable-evolving/hybrid-agent` | `LocalSandbox.exec` kills a command that runs past its timeout and returns exit code 1 with `timed out` in stderr. | `examples/ch16-future-scalable-evolving/hybrid-agent/tests/test_sandbox.py::test_a_hanging_command_times_out_into_a_failed_result` |
| `examples/ch12-mcp-protocol/enterprise-telemetry` | `build_telemetry_result` catches an exception from the summary step and returns `isError` with `Error: <message>`. | `examples/ch12-mcp-protocol/enterprise-telemetry/tests/test_telemetry_tool.py::test_build_telemetry_result_reports_failures_in_band` |
| `examples/ch15-governance/compliance-proxy` | A transport error to the upstream becomes a 502 `BadGatewayError` and counts one failure against the circuit breaker. | `examples/ch15-governance/compliance-proxy/tests/test_proxy_handler.py::test_maps_upstream_transport_failures_to_bad_gateway_and_records_failure` |
| `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | If a tool raises while a plan runs, the loop writes a failure reflection into the experience buffer and returns the partial results. | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_loop.py::test_d_rejections_and_reflections_persist_into_the_ch6_buffer` |

### 7. Crash and resume

| Example | What the code does | Test |
| --- | --- | --- |
| `examples/ch04-agentic-shift/research-loop` | The loop saves a checkpoint after each tool round. With a saved checkpoint it continues from it and does not push the goal again. | `examples/ch04-agentic-shift/research-loop/tests/test_loop.py::test_resumes_from_a_pre_existing_checkpoint_without_replaying_earlier_messages` |
| `examples/ch04-agentic-shift/research-loop` | If the saved checkpoint already ends in a final answer, the loop returns it without calling the model. | `examples/ch04-agentic-shift/research-loop/tests/test_loop.py::test_returns_cached_answer_when_checkpoint_ends_with_a_completed_assistant_turn` |
| `examples/ch04-agentic-shift/research-loop` | If the saved checkpoint ends in a pending tool call, the loop does not treat it as an answer and carries on. | `examples/ch04-agentic-shift/research-loop/tests/test_loop.py::test_does_not_return_cached_answer_when_checkpoint_ends_with_a_pending_tool_use` |
| `examples/ch06-memory-patterns/experience-buffer` | Every `add` writes the buffer to a JSON file; a new `ExperienceBuffer` on the same path loads the entries and their reflections. | `examples/ch06-memory-patterns/experience-buffer/tests/test_buffer.py::test_c_reflections_persist_across_a_fresh_process` |
| `examples/ch01-landscape/enterprise-risk-auditor` | The graph saves state at the approval gate; invoking again with the same thread id runs only the steps after it. | `examples/ch01-landscape/enterprise-risk-auditor/tests/test_graph.py::test_resume_routes_to_complete_when_the_ciso_approves` |
| `examples/ch01-landscape/enterprise-risk-auditor` | Resuming a thread id that has no saved checkpoint raises `KeyError`. | `examples/ch01-landscape/enterprise-risk-auditor/tests/test_graph.py::test_resuming_an_unknown_thread_raises` |

### 8. Limit reached (steps, tokens, budget, loop)

| Example | What the code does | Test |
| --- | --- | --- |
| `examples/ch04-agentic-shift/research-loop` | After `max_iter` tool rounds the loop makes one more request without tools, asking for a best-effort answer. | `examples/ch04-agentic-shift/research-loop/tests/test_loop.py::test_the_ceiling_request_drops_the_tools_and_adds_the_best_effort_prompt` |
| `examples/ch14-observability-testing-economics/observable-agent` | When total tokens reach `MAX_TOKENS` the run ends with a failed result, reason `budget-exhausted`. | `examples/ch14-observability-testing-economics/observable-agent/tests/test_budget.py::test_returns_budget_exhausted_once_total_tokens_hit_max_tokens` |
| `examples/ch14-observability-testing-economics/observable-agent` | When elapsed time passes the cap (checked with an injected clock) the run ends with reason `wall-clock-exceeded`. | `examples/ch14-observability-testing-economics/observable-agent/tests/test_budget.py::test_returns_wall_clock_exceeded_when_synthetic_now_runs_past_the_cap` |
| `examples/ch13-advanced-agentic/personal-agent` | A budget ticks on each loop turn; when the iteration cap is hit the run returns `budget_exceeded` with the detail `iteration budget exhausted`. | `examples/ch13-advanced-agentic/personal-agent/tests/test_orchestrator.py::test_e_iteration_budget_halts_a_runaway_tool_use_loop` |
| `examples/ch16-future-scalable-evolving/hybrid-agent` | When spent tokens reach the budget the loop stops, writes one reflection line to a JSONL file, and returns reason `budget-exhausted`. | `examples/ch16-future-scalable-evolving/hybrid-agent/tests/test_orchestrator.py::TestExhaustionWritesAReflection::test_budget_exhausted` |
| `examples/ch10-team-archetypes/archetype-arena` | The blackboard archetype stops after `MAX_ROUNDS` and returns the tickets nobody claimed. | `examples/ch10-team-archetypes/archetype-arena/tests/test_archetypes.py::test_blackboard_hard_stops_at_max_rounds_and_reports_unclaimed` |

### 9. Unsafe input or action refused

| Example | What the code does | Test |
| --- | --- | --- |
| `examples/ch15-governance/compliance-proxy` | The heuristic firewall matches injection phrases in the messages and the proxy answers 403 before anything is forwarded. | `examples/ch15-governance/compliance-proxy/tests/test_server.py::test_blocks_request_with_prompt_injection` |
| `examples/ch15-governance/compliance-proxy` | The policy engine blocks a request whose content matches a PII pattern; the proxy answers 403 with the violation. | `examples/ch15-governance/compliance-proxy/tests/test_server.py::test_blocks_request_with_pii` |
| `examples/ch15-governance/compliance-proxy` | A request with an invalid JWT is rejected with 401 before the body is evaluated. | `examples/ch15-governance/compliance-proxy/tests/test_server.py::test_rejects_request_with_invalid_jwt` |
| `examples/ch13-advanced-agentic/personal-agent` | A sender that has not paired gets a `pairing_required` failure; the model and the file system are not called. | `examples/ch13-advanced-agentic/personal-agent/tests/test_orchestrator.py::test_a_pairing_gate_blocks_before_any_llm_or_fs_call` |
| `examples/ch13-advanced-agentic/personal-agent` | The file server resolves each path and refuses one outside the workspace (`../`, absolute paths, symlinks) with `Access denied`. | `examples/ch13-advanced-agentic/personal-agent/tests/test_fs_mcp.py::test_escapes_are_refused_over_the_wire_and_never_return_bytes` |
| `examples/ch11-a2a-protocol/concierge-vendor` | The vendor answers 401 to a missing or wrong bearer token. | `examples/ch11-a2a-protocol/concierge-vendor/tests/test_vendor.py::test_a2a_rejects_missing_and_wrong_bearer` |

## Fault injection

A fault stub makes model calls fail on purpose, on a schedule: one entry per call, either `ok` or a fault name (`call_error`, `timeout`, `rate_limit`, `truncated`, `invalid_json`, `wrong_shape`, `empty`, `noisy`). When the schedule is used up, every call is `ok`. The stub lives in `tests/fault_stub.py` of each of the two examples below. In the research loop it stands in for the SDK client behind `SafeAnthropic`; in the validation reasoning loop it stands in for `httpx.AsyncClient.post`, so the real `complete_json` and proposer run. `seeded_schedule(seed, length, rate, faults)` builds a repeatable schedule from a seed. Nothing uses the network, a key, a clock or a sleep. Each fault has one test; the tests send the fault on the first model call only. `uv run python scripts/measure.py` runs 50 seeded runs per fault and writes the recovery counts and run times to `results/<date>.md`; the latest is [`results/2026-12-19.md`](../results/2026-12-19.md). In those counts, "finished with an answer" means a normal result whose answer text is not empty after trimming: a cut-off text still counts, an empty string does not.

| Fault | Example | What the code does | Test |
| --- | --- | --- | --- |
| `call_error` | `examples/ch04-agentic-shift/research-loop` | `SafeAnthropic` catches the error and answers from the offline client, so the loop finishes. The stub is called twice more. | `examples/ch04-agentic-shift/research-loop/tests/test_faults.py::test_a_connection_error_falls_back_to_the_offline_loop_and_finishes` |
| `call_error` | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | `complete_json` returns `None`; the proposer uses scripted plan 1, which the loop rejects, and the next model call gives a valid plan (2 iterations). | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_faults.py::test_a_connection_error_falls_back_to_a_scripted_plan_and_the_loop_converges` |
| `timeout` | `examples/ch04-agentic-shift/research-loop` | Same as a call error: the offline client answers. | `examples/ch04-agentic-shift/research-loop/tests/test_faults.py::test_a_timeout_falls_back_to_the_offline_loop_and_finishes` |
| `timeout` | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | Same as a call error: scripted fallback, then a valid plan. | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_faults.py::test_a_timeout_falls_back_to_a_scripted_plan_and_the_loop_converges` |
| `rate_limit` | `examples/ch04-agentic-shift/research-loop` | Treated as any failed call: the offline client answers. The call is not retried and `retry-after` is not read. | `examples/ch04-agentic-shift/research-loop/tests/test_faults.py::test_a_rate_limit_is_not_retried_but_falls_back_to_the_offline_loop` |
| `rate_limit` | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | A 429 status returns `None`: scripted fallback, no wait, no retry. | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_faults.py::test_a_rate_limit_is_not_retried_but_falls_back_to_a_scripted_plan` |
| `truncated` | `examples/ch04-agentic-shift/research-loop` | The cut-off text is returned as the answer. The stop reason `max_tokens` is not read. | `examples/ch04-agentic-shift/research-loop/tests/test_faults.py::test_a_truncated_reply_is_accepted_as_the_answer` |
| `truncated` | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | The half plan is not valid JSON: scripted fallback, then a valid plan. | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_faults.py::test_a_truncated_reply_is_unparseable_and_falls_back_to_a_scripted_plan` |
| `invalid_json` | `examples/ch04-agentic-shift/research-loop` | A reply with no content blocks ends the loop with an empty answer; no error is raised. | `examples/ch04-agentic-shift/research-loop/tests/test_faults.py::test_a_reply_without_content_blocks_ends_with_an_empty_answer` |
| `invalid_json` | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | `json.loads` fails: scripted fallback, then a valid plan. | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_faults.py::test_a_reply_that_is_not_json_falls_back_to_a_scripted_plan` |
| `wrong_shape` | `examples/ch04-agentic-shift/research-loop` | A tool call without `query` fails `WebSearchInput` validation and the `ValidationError` reaches the caller; the loop does not recover. | `examples/ch04-agentic-shift/research-loop/tests/test_faults.py::test_a_tool_call_with_a_missing_field_raises_a_validation_error` |
| `wrong_shape` | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | The plan has the wrong shape, so the schema gate rejects it and the loop asks again (2 iterations). | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_faults.py::test_json_of_the_wrong_shape_is_rejected_by_the_schema_gate_and_asked_again` |
| `empty` | `examples/ch04-agentic-shift/research-loop` | An empty text reply ends the loop with an empty answer; no error is raised. | `examples/ch04-agentic-shift/research-loop/tests/test_faults.py::test_an_empty_reply_ends_with_an_empty_answer` |
| `empty` | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | Empty text is not valid JSON: scripted fallback, then a valid plan. | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_faults.py::test_an_empty_reply_falls_back_to_a_scripted_plan` |
| `noisy` | `examples/ch04-agentic-shift/research-loop` | The reply is returned as it is, with the prose and the fence. | `examples/ch04-agentic-shift/research-loop/tests/test_faults.py::test_a_reply_wrapped_in_prose_and_a_code_fence_is_returned_as_it_is` |
| `noisy` | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop` | The fence is not stripped, so a valid plan inside it is discarded: scripted fallback, then a valid plan. | `examples/ch07-reasoning-decision-patterns/validation-reasoning-loop/tests/test_faults.py::test_a_reply_wrapped_in_prose_and_a_code_fence_is_not_unwrapped` |

## Local model

A small local model (Ollama, `gemma3:4b`) was used in place of a hosted one for three examples, one live run each. Only what happened in those runs is listed; the full table, with commands and times, is in [`results/local-model-2026-12-19.md`](../results/local-model-2026-12-19.md). Each example reads `OPENROUTER_BASE_URL`, so the local model needs no code change. These runs are not part of the test suite and a second run can differ.

| Example | What went wrong with a small local model | What the code does |
| --- | --- | --- |
| `examples/ch03-agentic-patterns/patterns-sampler` | The server answered HTTP 500 (`token repeat limit reached`) in the reflection demo, in the full run. | The sampler does not catch it: the SDK error ends the whole run with exit 1. The same demo passed when run alone. |
| `examples/ch03-agentic-patterns/patterns-sampler` | The planning demo got a plan with a step name outside the allowed list. | The schema check rejects it and the demo raises `planner returned bad plan`; it does not ask again. |
| `examples/ch03-agentic-patterns/patterns-sampler` | The tool-use demo gave no final answer, and the loop demo used all 10 turns without finishing the task. | Each demo ends at its step or turn limit and reports that it did not finish. |
| `examples/ch10-team-archetypes/archetype-arena` | No reply was invalid. The supervisor's check rejected two of four drafts, and in the blackboard run one specialist claimed all four tickets. | The run finishes and the table counts all four tickets as resolved, whatever the check or the claims said. Blackboard took 436 s of the 654 s run. |
| `examples/ch16-future-scalable-evolving/hybrid-agent` | The model planned only the tool call and left out the second step. | The plan is valid, so it is run as given. Had the call failed, the code would have used the offline plan without saying so in the result. |

## Not covered by a test

- Provider rate limits (429) and retry: no example retries a model call or backs off. A provider 429 is handled like any other failed call (fallback or failure result). The research loop and the validation reasoning loop are tested with an injected 429 (see Fault injection); the other examples are not. Only the proxy's own limit on its callers is tested.
- Truncated model output: only the research loop and the validation reasoning loop are tested with a reply cut off at the token limit or an empty reply (see Fault injection). No other example is.
- Crash during a write: checkpoint and buffer files are written in place. No test kills a run mid-write or loads a corrupt or half-written file, and `CheckpointStore.load` has no handling for one.
- A real process crash and restart: the resume tests load a checkpoint written earlier in the same test run. None stops a running process.
- Model-call timeouts: the medical imaging example has a test for a model-call deadline that uses a stalled local function, and the research loop and the validation reasoning loop are tested with an injected timeout error (see Fault injection). Other examples set HTTP timeouts (for example concierge-vendor and compliance-proxy), but no test triggers them. No test waits for a real deadline to pass.
- Unsafe actions in the sandbox: the local sandbox in the hybrid agent is unhardened on purpose. A test (`test_the_shell_is_unhardened_on_purpose`) records that shell commands run as given; nothing is refused.
- Injection through tool results: the firewall in the compliance proxy scans request messages. No example scans text returned by a tool or a web page before it reaches the model.

## What the tests show

We injected eight kinds of model failure into two examples, 50 seeded runs each, offline: call errors, timeouts, rate limits (429), cut-off replies, invalid JSON, the wrong shape, empty replies and noisy replies (`results/2026-12-19.md`). The TypeScript and PHP companions ran the same faults on the same two examples; the figures quoted for them below come from their own results ([TypeScript](https://github.com/andreibesleaga/agentic-ai-architectures/blob/updates/results/2026-12-19.md), [PHP](https://github.com/andreibesleaga/agentic-ai-php/blob/updates/results/2026-12-19.md)).

- **A deterministic gate around the model is what makes an agent robust.** The validation reasoning loop checks every reply against a schema and falls back to a known plan. In this repository it finished 50 of 50 runs under every fault. The price is one extra model call when a reply is rejected: 2.00 calls per run under each fault, against 1.00 with none.
- **A bare loop that trusts the model is the weak point.** Under 30 % mixed faults the research loop finished 39 of 50 runs here (31 to 39 across the three languages). Invalid JSON, a wrong shape or an empty reply ended every run (0 of 50); the same holds in all three languages.
- **Python's research loop falls back on call errors, timeouts and 429s.** `SafeAnthropic` answers from the offline client, so all three finished 50 of 50, at 3.00 model calls per run. The TypeScript and PHP loops let those errors reach the caller (0 of 50). The fallback is not a retry: nothing waits or reads `retry-after`.
- **"Finished" is not "correct".** Cut-off and noisy replies were returned as answers (50 of 50 "finished"), because the loop does not check why the model stopped.
- **No example retries a rate limit.** Retry with backoff belongs in production code.

The test behind each behaviour is listed above.

## With a small local model

We ran three examples against a free 4-billion-parameter model (`gemma3:4b`, Ollama) on a laptop, one live run each (`results/local-model-2026-12-19.md`).

- Where a plan or contract check caught a bad reply, the run went on: in the patterns sampler's supervisor demo one contract failed and the run still produced its bullet.
- Where a bad plan was not caught, the run crashed: the planning demo raised `planner returned bad plan`, and a provider HTTP 500 in the reflection demo ended the full sampler run with exit 1. The same demo passed alone.
- Several demos ended at their step or turn limit without finishing the task. In the blackboard archetype one specialist claimed all four tickets.
- The hybrid agent planned and acted correctly in 36 s, using 345 tokens against 29 for the offline plan.

Small local models are fine for learning and testing, at no cost. The same gates that protect against a large model's failures matter more with a small one.

## Limits of these tests

- The faults are simulated with seeded stubs at the model boundary: 8 kinds, 2 examples, 50 runs each.
- The local-model runs are single samples of one small model on one laptop.
- Not tested: load, concurrency, real provider latency and cost, network partitions, or adversarial prompt-injection campaigns beyond the existing guardrail tests.

These are teaching examples, not production systems. The tests show behaviour; they do not certify it.
