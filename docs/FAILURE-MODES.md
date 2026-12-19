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

## Not covered by a test

- Provider rate limits (429) and retry: no example retries a model call or backs off. A provider 429 is handled like any other failed call (fallback or failure result), and no test sends one. Only the proxy's own limit on its callers is tested.
- Truncated model output: no test simulates a reply cut off at the token limit (a stop reason of `max_tokens`) or an empty reply from a reasoning model that spent its budget. Only invalid JSON and wrong shapes are tested.
- Crash during a write: checkpoint and buffer files are written in place. No test kills a run mid-write or loads a corrupt or half-written file, and `CheckpointStore.load` has no handling for one.
- A real process crash and restart: the resume tests load a checkpoint written earlier in the same test run. None stops a running process.
- Model-call timeouts: only the medical imaging example has a test for a model-call deadline, and it uses a stalled local function. Other examples set HTTP timeouts (for example validation-reasoning-loop, concierge-vendor and compliance-proxy), but no test triggers them.
- Unsafe actions in the sandbox: the local sandbox in the hybrid agent is unhardened on purpose. A test (`test_the_shell_is_unhardened_on_purpose`) records that shell commands run as given; nothing is refused.
- Injection through tool results: the firewall in the compliance proxy scans request messages. No example scans text returned by a tool or a web page before it reaches the model.
