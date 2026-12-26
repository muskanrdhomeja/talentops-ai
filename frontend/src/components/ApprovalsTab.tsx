import { useCallback, useEffect, useState } from "react";
import { Check, ShieldCheck, X } from "lucide-react";
import { api } from "../api";
import type { ApprovalRequest } from "../types";

interface Props {
  refreshKey: number;
  onRefresh: () => void;
  onNotify: (msg: string) => void;
}

export default function ApprovalsTab({ refreshKey, onRefresh, onNotify }: Props) {
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [filter, setFilter] = useState<"all" | "pending" | "approved" | "rejected">("all");
  const [reviewer, setReviewer] = useState("HR Ops Lead");

  const loadApprovals = useCallback(async () => {
    try {
      const res = await api.getApprovals(filter === "all" ? undefined : filter);
      setApprovals(res.approvals);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to load approvals.");
    }
  }, [filter, onNotify]);

  useEffect(() => {
    void loadApprovals();
  }, [loadApprovals, refreshKey]);

  const handleDecision = async (apr: ApprovalRequest, approve: boolean) => {
    try {
      if (approve) {
        const res = await api.approveRequest(apr.approval_id, reviewer, "Approved via dashboard");
        onNotify(res.execution.message);
      } else {
        await api.rejectRequest(apr.approval_id, reviewer, "Rejected via dashboard");
        onNotify(`Rejected ${apr.approval_id}.`);
      }
      onRefresh();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Decision failed.");
    }
  };

  return (
    <div className="space-y-4">
      <div className="card p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-indigo-600" />
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Human-in-the-Loop Approval Queue</h2>
            <p className="text-xs text-slate-500">
              All record edits, salary updates, deletions, and batch workflows require sign-off
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={reviewer}
            onChange={(e) => setReviewer(e.target.value)}
            placeholder="Reviewer name"
            className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs w-36"
          />
          <div className="inline-flex rounded-lg bg-slate-100 p-1">
            {(["all", "pending", "approved", "rejected"] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                className={`px-2.5 py-1 rounded-md text-xs font-medium capitalize ${
                  filter === f ? "bg-white shadow-xs text-indigo-700" : "text-slate-600"
                }`}
              >
                {f}
              </button>
            ))}
          </div>
        </div>
      </div>

      {approvals.length === 0 ? (
        <div className="card p-10 text-center text-sm text-slate-500">
          No approval requests in this view. Try queueing a stale-pipeline flag or asking the AI
          Assistant to update a candidate stage or salary.
        </div>
      ) : (
        <div className="space-y-3">
          {approvals.map((apr) => (
            <div key={apr.approval_id} className="card p-5 space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-xs font-semibold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded">
                      {apr.approval_id}
                    </span>
                    <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                      {apr.action_type}
                    </span>
                    <StatusPill status={apr.status} />
                  </div>
                  <div className="text-sm font-semibold text-slate-900">{apr.summary}</div>
                  <div className="text-xs text-slate-500">
                    Reason: {apr.reason} · Requested by {apr.requested_by}
                  </div>
                </div>

                {apr.status === "pending" && (
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => void handleDecision(apr, false)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-rose-200 text-rose-700 text-xs font-medium hover:bg-rose-50"
                    >
                      <X className="w-3.5 h-3.5" />
                      Reject
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDecision(apr, true)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
                    >
                      <Check className="w-3.5 h-3.5" />
                      Approve & Apply
                    </button>
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[11px]">
                <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
                  <div className="font-semibold text-slate-600 mb-1">Before State</div>
                  <pre className="font-mono text-slate-700 whitespace-pre-wrap break-all">
                    {apr.before_state ? JSON.stringify(apr.before_state, null, 2) : "New record"}
                  </pre>
                </div>
                <div className="rounded-lg bg-indigo-50/50 border border-indigo-100 p-3">
                  <div className="font-semibold text-indigo-700 mb-1">Proposed Payload</div>
                  <pre className="font-mono text-slate-800 whitespace-pre-wrap break-all">
                    {JSON.stringify(apr.proposed_payload, null, 2)}
                  </pre>
                </div>
              </div>

              {apr.resolved_at && (
                <div className="text-[11px] text-slate-500">
                  Resolved by <strong>{apr.resolved_by}</strong> · {apr.resolution_note}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function StatusPill({ status }: { status: "pending" | "approved" | "rejected" }) {
  const styles = {
    pending: "bg-amber-100 text-amber-800",
    approved: "bg-emerald-100 text-emerald-700",
    rejected: "bg-rose-100 text-rose-700",
  };
  return (
    <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold capitalize ${styles[status]}`}>
      {status}
    </span>
  );
}
