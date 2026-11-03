import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { ApiError } from "../../api/client";
import { CHECK_LABELS, formatMoney, ROOT_CAUSE_LABELS } from "../../components/format";
import {
  agentsApi,
  assistantApi,
  type AgentRun,
  type FindingRef,
  type InvestigationResult,
  type OnboardingResult,
} from "./api";

// Mission agents (BE-035..BE-037, decision 0011). Each box runs one agent and shows its result as a
// labelled suggestion. Nothing here changes a finding, a mapping or an import: the person does that.

function useAiStatus() {
  return useQuery({ queryKey: ["assistant-status"], queryFn: assistantApi.status, staleTime: 60_000 });
}

function errorText(e: unknown): string {
  return e instanceof ApiError ? e.message : "The agent failed";
}

function AgentHeader({ title, run, busy, onRun, label }: {
  title: string;
  run: AgentRun<unknown> | null | undefined;
  busy: boolean;
  onRun: () => void;
  label: string;
}) {
  return (
    <div className="row spread">
      <span className="badge info">
        {title} · AI agent{run ? ` (${run.provider})` : ""} · a suggestion, nothing is changed
      </span>
      <button className="btn small" disabled={busy} onClick={onRun}>
        {busy ? "Working… (up to a minute)" : run ? "Run again" : label}
      </button>
    </div>
  );
}

function Unavailable({ reason }: { reason: string | null | undefined }) {
  return <p className="muted" style={{ margin: "6px 0 0" }}>{reason ?? "AI agents aren't available."}</p>;
}

function FindingLink({ f }: { f: FindingRef }) {
  return (
    <Link to={`/findings/${f.id}`}>
      {formatMoney(f.value, f.currency)} · {CHECK_LABELS[f.check_type] ?? f.check_type}
      {f.customer ? ` · ${f.customer}` : ""}
    </Link>
  );
}

const RECOMMENDATION: Record<InvestigationResult["recommendation"], string> = {
  propose: "Looks like real leakage: propose it",
  reject: "Looks like a false alarm: consider rejecting",
  needs_more_information: "Needs more information before deciding",
};

/** BE-035 on the finding page: a drafted root cause and approver note the analyst can use or ignore. */
export function InvestigationBox({ findingId, onUseDraft }: {
  findingId: string;
  onUseDraft?: (draft: InvestigationResult) => void;
}) {
  const qc = useQueryClient();
  const status = useAiStatus();
  const key = ["agents", "investigation", findingId];
  const latest = useQuery({ queryKey: key, queryFn: () => agentsApi.investigation(findingId), enabled: !!status.data?.available });
  const run = useMutation({ mutationFn: () => agentsApi.investigate(findingId), onSuccess: (r) => qc.setQueryData(key, r) });
  const r = latest.data;
  return (
    <div className="ai-box">
      <AgentHeader title="Investigation" run={r} busy={run.isPending} onRun={() => run.mutate()} label="Investigate with AI" />
      {status.data && !status.data.available && <Unavailable reason={status.data.reason} />}
      {run.isError && <p className="error" role="alert">{errorText(run.error)}</p>}
      {r && (
        <div className="stack" style={{ gap: 6, marginTop: 8 }}>
          <strong>{RECOMMENDATION[r.result.recommendation]}</strong>
          <div>
            <span className="muted">Root cause: </span>
            {ROOT_CAUSE_LABELS[r.result.root_cause_category] ?? r.result.root_cause_category}. {r.result.root_cause}
          </div>
          {r.result.approver_note && (
            <div>
              <span className="muted">Note for the approver: </span>
              {r.result.approver_note}
            </div>
          )}
          <details>
            <summary className="muted">Why, and what the agent checked</summary>
            <p style={{ margin: "6px 0" }}>{r.result.reasoning}</p>
            <ul style={{ margin: 0 }}>
              {r.result.checked.map((c, i) => (
                <li key={i}>{c}</li>
              ))}
            </ul>
          </details>
          {onUseDraft && r.result.recommendation !== "reject" && (
            <div>
              <button className="btn small primary" onClick={() => onUseDraft(r.result)}>
                Use this draft
              </button>{" "}
              <span className="muted">Fills the proposal form. You review it and click Propose.</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** BE-036 on the findings queue: groups, likely false alarms and a suggested review order. */
export function TriagePanel() {
  const qc = useQueryClient();
  const status = useAiStatus();
  const key = ["agents", "triage"];
  const latest = useQuery({ queryKey: key, queryFn: agentsApi.latestTriage, enabled: !!status.data?.available });
  const run = useMutation({ mutationFn: agentsApi.triage, onSuccess: (r) => qc.setQueryData(key, r) });
  const dismiss = useMutation({
    mutationFn: (id: string) => agentsApi.dismiss(id),
    onSuccess: () => qc.setQueryData(key, null),
  });
  if (status.data && !status.data.available) return null; // the queue works as before without AI
  const r = latest.data;
  return (
    <section className="card ai-box stack" aria-label="AI triage" style={{ gap: 8 }}>
      <AgentHeader title="Triage" run={r} busy={run.isPending} onRun={() => run.mutate()} label="Triage open findings with AI" />
      {run.isError && <p className="error" role="alert">{errorText(run.error)}</p>}
      {r?.stale && <div className="notice">These suggestions are from an earlier check run. Run again to update them.</div>}
      {r && (
        <>
          {r.result.summary && <p style={{ margin: 0 }}>{r.result.summary}</p>}
          <div className="triage-grid">
            <div>
              <h3>Suggested review order</h3>
              <ol style={{ margin: 0, paddingLeft: 20 }}>
                {r.result.review_order.map((f) => (
                  <li key={f.id}>
                    <FindingLink f={f} />
                  </li>
                ))}
              </ol>
            </div>
            <div>
              <h3>Related findings</h3>
              {r.result.groups.length === 0 && <p className="muted">No related groups.</p>}
              {r.result.groups.map((g, i) => (
                <div key={i} style={{ marginBottom: 8 }}>
                  <strong>{g.title}</strong>
                  <div className="muted">{g.reason}</div>
                  <ul style={{ margin: "2px 0 0", paddingLeft: 20 }}>
                    {g.findings.map((f) => (
                      <li key={f.id}>
                        <FindingLink f={f} />
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
            <div>
              <h3>Possible false alarms</h3>
              {r.result.likely_false_alarms.length === 0 && <p className="muted">None flagged.</p>}
              {r.result.likely_false_alarms.map((a) => (
                <div key={a.finding.id} style={{ marginBottom: 8 }}>
                  <FindingLink f={a.finding} />
                  <div className="muted">{a.reason}</div>
                </div>
              ))}
            </div>
          </div>
          <div>
            <button className="btn small" disabled={dismiss.isPending} onClick={() => dismiss.mutate(r.id)}>
              Dismiss
            </button>
          </div>
        </>
      )}
    </section>
  );
}

/** BE-037 on import review: the agent maps the file, dry-runs it and iterates; the admin applies and commits. */
export function OnboardingBox({ importId, onApply }: { importId: string; onApply: (mapping: Record<string, string>) => void }) {
  const qc = useQueryClient();
  const status = useAiStatus();
  const key = ["agents", "onboarding", importId];
  const latest = useQuery({ queryKey: key, queryFn: () => agentsApi.onboarding(importId), enabled: !!status.data?.available });
  const run = useMutation({ mutationFn: () => agentsApi.onboard(importId), onSuccess: (r) => qc.setQueryData(key, r) });
  if (status.data && !status.data.available) return null;
  const r = latest.data as AgentRun<OnboardingResult> | null | undefined;
  const p = r?.result.projected;
  return (
    <div className="ai-box">
      <AgentHeader title="Mapping" run={r} busy={run.isPending} onRun={() => run.mutate()} label="Map this file with AI" />
      {run.isError && <p className="error" role="alert">{errorText(run.error)}</p>}
      {r && p && (
        <div className="stack" style={{ gap: 6, marginTop: 8 }}>
          <p style={{ margin: 0 }}>{r.result.notes}</p>
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Column</th>
                  <th>Field</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(r.result.mapping).map(([col, field]) => (
                  <tr key={col}>
                    <td className="mono">{col}</td>
                    <td className="mono">{field}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className={p.can_commit ? "notice ok" : "notice error"}>
            Tested on {p.rows} rows: {p.rows - p.rows_with_invalid_values} would import and {p.rows_with_invalid_values}{" "}
            would be rejected.{p.existing_records > 0 && ` ${p.existing_records} of the records already exist and would be updated.`}
            {p.missing_required_fields.length > 0 && ` Still missing: ${p.missing_required_fields.join(", ")}.`}
          </div>
          {r.result.remaining_issues.length > 0 && (
            <ul style={{ margin: 0 }}>
              {r.result.remaining_issues.map((x, i) => (
                <li key={i}>{x}</li>
              ))}
            </ul>
          )}
          <div>
            <button className="btn small primary" onClick={() => onApply(r.result.mapping)}>
              Apply this mapping
            </button>{" "}
            <span className="muted">Then save it and commit yourself.</span>
          </div>
        </div>
      )}
    </div>
  );
}
