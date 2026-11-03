# 0011 — Mission agents: investigation, triage, onboarding (BE-035, BE-036, BE-037, FE-011)

| | |
|---|---|
| Date | 2026-11-02 |
| Status | Accepted |
| Applies to | JADAssure |
| Builds on | Decision 0009 (assistant, GR-17), decision 0010 (switchable provider) |

**D-1. A mission is a one-shot agent on the assistant's loop.** Each mission (`assistant/missions.py`)
has a goal prompt, a fixed set of the assistant's read-only tools (still filtered by the user's
role), and a `submit_*` tool that ends the run. Up to 10 model calls; if the model stops without
submitting it is asked once, then the run fails with a clear message. Runs use the org's chosen
provider (Claude or OpenAI) and need the same audited opt-in.

**D-2. Results are validated and enriched server-side, never trusted.** Each submission is checked
before it is stored; an invalid one is returned to the model as an error to fix. Triage keeps only
finding ids that are really open in the org and shows values, types and customers read from the
database, not from the model. Onboarding re-runs the dry run itself on the submitted mapping. The
model never supplies a figure the user sees as fact (GR-02).

**D-3. Missions change nothing.** Results are stored as `agent_run` rows: labelled suggestions.
- Investigation: a draft (recommendation, root cause, approver note, reasoning, what was checked).
  **Use this draft** fills the proposal form; the analyst reviews and clicks Propose. On an open
  finding it first takes ownership, the same step as on screen.
- Triage: groups, likely false alarms and a review order, with links. **Dismiss** hides it.
- Onboarding: a tested mapping and its projected result. **Apply this mapping** fills the mapping
  form; the admin saves and commits as usual.
`test_mapping` is a dry run (`build_profile` without saving). GR-17 holds without action cards
because no mission ever reaches a write path.

**D-4. Triage runs on request after a check run, not automatically.** Auto-running would spend
tokens on every scheduled run and require the engine to know about agents (decision 0009 D-7).
The findings queue offers triage; a triage older than the latest check run is marked out of date.

**D-5. New read tools.** `get_customer_activity` (invoices with amounts paid, credits, deliveries by
month), `get_import_profile` and `test_mapping` (admins only). The chat assistant gets them too,
under the same role rules.

**D-6. Audit and privacy.** `agent.<kind>_completed` (tool count) and `agent.run_dismissed` are
audited. Prompts and model messages are not stored; only the validated result and tool names.
