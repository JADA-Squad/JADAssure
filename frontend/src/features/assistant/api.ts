import { api } from "../../api/client";

export interface Action {
  id: string;
  tool: string;
  summary: string;
  status: "proposed" | "confirmed" | "cancelled" | "failed";
  result: string | null;
  created_at: string;
  decided_at: string | null;
}

export type Item =
  | { kind: "user"; text: string }
  | { kind: "assistant"; text: string }
  | { kind: "lookup"; text: string }
  | { kind: "action"; action: Action };

export interface Conversation {
  id: string;
  title: string;
  items: Item[];
  notice?: string | null;
}

export interface AssistantStatus {
  available: boolean;
  reason: string | null;
  provider: string | null;
  can_change: string[];
  can_look_up: string[];
}

export const assistantApi = {
  status: () => api<AssistantStatus>("/assistant/status"),
  conversations: () => api<{ id: string; title: string; updated_at: string }[]>("/assistant/conversations"),
  conversation: (id: string) => api<Conversation>(`/assistant/conversations/${id}`),
  create: () => api<Conversation>("/assistant/conversations", { method: "POST" }),
  send: (id: string, text: string) =>
    api<Conversation>(`/assistant/conversations/${id}/messages`, { method: "POST", body: JSON.stringify({ text }) }),
  decide: (id: string, how: "confirm" | "cancel") => api<Action>(`/assistant/actions/${id}/${how}`, { method: "POST" }),
};

// Mission agents (BE-035..BE-037): one-shot runs whose results are labelled suggestions.
export interface FindingRef {
  id: string;
  value: string;
  currency: string;
  check_type: string;
  customer: string | null;
  status: string;
}

export interface AgentRun<R = Record<string, unknown>> {
  id: string;
  kind: "investigation" | "triage" | "onboarding";
  subject_id: string | null;
  provider: string;
  result: R;
  tools_used: string[];
  created_at: string;
  stale: boolean;
}

export interface InvestigationResult {
  recommendation: "propose" | "reject" | "needs_more_information";
  root_cause_category: string;
  root_cause: string;
  approver_note: string;
  reasoning: string;
  checked: string[];
}

export interface TriageResult {
  summary: string;
  groups: { title: string; reason: string; findings: FindingRef[] }[];
  likely_false_alarms: { finding: FindingRef; reason: string }[];
  review_order: FindingRef[];
}

export interface OnboardingResult {
  mapping: Record<string, string>;
  notes: string;
  remaining_issues: string[];
  projected: {
    can_commit: boolean;
    rows: number;
    rows_with_invalid_values: number;
    missing_required_fields: string[];
    unmapped_columns: string[];
    new_records: number;
    existing_records: number;
  };
}

export const agentsApi = {
  investigate: (findingId: string) =>
    api<AgentRun<InvestigationResult>>(`/agents/investigation/${findingId}`, { method: "POST" }),
  investigation: (findingId: string) => api<AgentRun<InvestigationResult> | null>(`/agents/investigation/${findingId}`),
  triage: () => api<AgentRun<TriageResult>>("/agents/triage", { method: "POST" }),
  latestTriage: () => api<AgentRun<TriageResult> | null>("/agents/triage"),
  onboard: (importId: string) => api<AgentRun<OnboardingResult>>(`/agents/onboarding/${importId}`, { method: "POST" }),
  onboarding: (importId: string) => api<AgentRun<OnboardingResult> | null>(`/agents/onboarding/${importId}`),
  dismiss: (runId: string) => api<void>(`/agents/runs/${runId}/dismiss`, { method: "POST" }),
};
