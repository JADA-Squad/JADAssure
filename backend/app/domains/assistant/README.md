# assistant

**Built:** BE-034 (decision 0009) and the mission agents BE-035, BE-036, BE-037 (decision 0011).
Status: Built, awaiting owner checkpoint.

An agentic chat assistant. The org's AI provider (Claude or OpenAI) runs a bounded tool-use loop on the user's behalf. Read tools
answer from live data. Write tools only **prepare** an action; the change happens when the same
user clicks Confirm (GR-17).

- `tools.py`: the tool registry. Each tool needs a capability, so the user's role decides what the
  assistant can do. Write tools have `prepare` (validate, describe) and `execute` (call the
  existing workflow/service code with the user's own context).
- `agent.py`: the loop (max 8 model calls per message), the system prompt, and availability (the
  org's audited provider opt-in plus that provider's key). Model calls go through the provider's
  `converse` in the `ai` domain (decisions 0009, 0010).
- `service.py`: conversations (one user's only), the transcript the panel shows, and
  confirm/cancel, which re-check role and record state at the moment of the click.
- `router.py`: `/api/assistant/status`, `/conversations`, `/conversations/{id}/messages`,
  `/actions/{id}/confirm`, `/actions/{id}/cancel`.
- `missions.py` + `agents_router.py` (BE-035..037): one-shot agents on the same loop and tools that end
  by submitting a result, validated and enriched server-side and stored as an `AgentRun` suggestion:
  investigation drafts (`/api/agents/investigation/{finding_id}`), triage of open findings
  (`/api/agents/triage`) and file mapping with dry runs (`/api/agents/onboarding/{import_id}`). They
  change nothing; a person uses the draft, works the queue, or applies and commits the mapping.
- Audit: `assistant.message` (counts only, no text), `assistant.action_prepared`,
  `assistant.action_confirmed|cancelled|failed`, plus the underlying action's own events.

## Scope
Agentic assistance on top of the existing domains. It may import them; the engine domains must
never import this package (test-enforced, decision 0009 D-7).

## Task IDs
BE-034, BE-035, BE-036, BE-037

Read each task's exact Acceptance Criteria in `docs/jadassure-task-board.csv` before implementing. Don't infer them from this README.
