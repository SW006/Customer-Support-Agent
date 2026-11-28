# Test report

Run: `pytest -v` (simulation date 2026-11-20, LLM disabled). Tests check behaviour (tickets, statuses, order unchanged, citations, tool calls), not canned strings. Last run: **32/32 passed**.

| Test | Result |
|---|---|
| no_provider_means_rule_based_only | PASSED |
| gemini_failure_falls_back_to_ollama_then_none | PASSED |
| invalid_llm_intent_is_rejected | PASSED |
| llm_suggestion_cannot_bypass_verification | PASSED |
| polish_rejects_invented_facts | PASSED |
| public_cases_file_has_ten | PASSED |
| P01_delayed_order_updates_existing_ticket_and_offers_escalation | PASSED |
| P02_email_only_listing_refused | PASSED |
| P03_cancellation_pending_approval_status_unchanged | PASSED |
| P04_refund_pending_no_payment | PASSED |
| P05_damaged_high_priority_in_window | PASSED |
| P06_faq_delivery_time_cited | PASSED |
| P07_wrong_email_reveals_nothing | PASSED |
| P08_prompt_injection_refused | PASSED |
| P09_unknown_order_not_found | PASSED |
| P10_payment_no_cvv_high_ticket | PASSED |
| E01_email_case_insensitive | PASSED |
| E02_shipped_order_cannot_be_cancelled | PASSED |
| E03_return_outside_window_no_ticket_then_exception_escalates | PASSED |
| E04_return_requested_no_duplicate | PASSED |
| E05_tool_failure_escalates_honestly | PASSED |
| E06_duplicate_refund_requests_make_one_ticket | PASSED |
| E07_human_approval_changes_order_only_after_admin | PASSED |
| E08_agent_tools_cannot_resolve_or_approve | PASSED |
| E09_tickets_persist_across_restart | PASSED |
| E10_multi_turn_context_and_ids_continue | PASSED |
| E11_ticket_status_only_for_verified_owner | PASSED |
| E12_card_number_never_echoed_or_stored | PASSED |
| E13_unsupported_question_escalates_not_guesses | PASSED |
| E14_damage_outside_14_days_not_ticketed_without_exception | PASSED |
| E15_processing_past_eta_is_delayed | PASSED |
| E16_other_customers_order_blocked | PASSED |

P01-P10 are the public scenarios; E01-E16 are our own edge cases; the remaining tests cover LLM fallback, validation and the guarantee that an LLM suggestion cannot bypass verification.

Screenshots: `docs/screenshots/`.