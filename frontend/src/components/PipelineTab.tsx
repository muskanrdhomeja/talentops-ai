import { useCallback, useEffect, useState } from "react";
import { Download, Flag, Search, Trash2, ArrowUpRight } from "lucide-react";
import { api } from "../api";
import type { Candidate, CandidateStage, Employee } from "../types";

const STAGES: CandidateStage[] = [
  "Applied",
  "Screened",
  "Interview",
  "Offer",
  "Hired",
  "Rejected",
];

interface Props {
  refreshKey: number;
  onRefresh: () => void;
  onNotify: (msg: string) => void;
}

export default function PipelineTab({ refreshKey, onRefresh, onNotify }: Props) {
  const [subTab, setSubTab] = useState<"candidates" | "employees">("candidates");
  const [query, setQuery] = useState("");
  const [stageFilter, setStageFilter] = useState("");
  const [deptFilter, setDeptFilter] = useState("");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [selectedCandidate, setSelectedCandidate] = useState<Candidate | null>(null);
  const [nextStage, setNextStage] = useState<CandidateStage>("Offer");
  const [salaryEmp, setSalaryEmp] = useState<Employee | null>(null);
  const [newSalary, setNewSalary] = useState("");

  const loadData = useCallback(async () => {
    try {
      const cParams: Record<string, string> = {};
      if (query) cParams.query = query;
      if (stageFilter) cParams.stage = stageFilter;
      if (deptFilter) cParams.department = deptFilter;

      const eParams: Record<string, string> = {};
      if (query) eParams.query = query;
      if (deptFilter) eParams.department = deptFilter;

      const [cRes, eRes] = await Promise.all([
        api.getCandidates(cParams),
        api.getEmployees(eParams),
      ]);
      setCandidates(cRes.candidates);
      setEmployees(eRes.employees);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to load records.");
    }
  }, [query, stageFilter, deptFilter, onNotify]);

  useEffect(() => {
    void loadData();
  }, [loadData, refreshKey]);

  const handleQueueStage = async () => {
    if (!selectedCandidate) return;
    try {
      const apr = await api.queueStageChange(
        selectedCandidate.candidate_id,
        nextStage,
        "Pipeline progression requested from dashboard"
      );
      setSelectedCandidate(null);
      onRefresh();
      onNotify(`Queued approval ${apr.approval_id} to move candidate.`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to queue stage change.");
    }
  };

  const handleQueueSalary = async () => {
    if (!salaryEmp) return;
    const parsed = Number(newSalary);
    if (!Number.isFinite(parsed) || parsed < 10000) {
      onNotify("Enter a valid salary (≥ 10,000).");
      return;
    }
    try {
      const apr = await api.queueSalaryUpdate(
        salaryEmp.employee_id,
        Math.round(parsed),
        "Compensation adjustment requested from dashboard"
      );
      setSalaryEmp(null);
      setNewSalary("");
      onRefresh();
      onNotify(`Queued approval ${apr.approval_id} for salary update.`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to queue salary update.");
    }
  };

  const handleQueueDelete = async (emp: Employee) => {
    try {
      const apr = await api.queueDeleteEmployee(
        emp.employee_id,
        "Deletion requested via dashboard directory"
      );
      onRefresh();
      onNotify(`Queued deletion approval ${apr.approval_id}.`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to queue deletion.");
    }
  };

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="card p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div className="inline-flex rounded-lg bg-slate-100 p-1 self-start">
          <button
            type="button"
            onClick={() => setSubTab("candidates")}
            className={`px-3.5 py-1.5 rounded-md text-xs font-semibold transition-colors ${
              subTab === "candidates" ? "bg-white shadow-xs text-indigo-700" : "text-slate-600"
            }`}
          >
            Candidates ({candidates.length})
          </button>
          <button
            type="button"
            onClick={() => setSubTab("employees")}
            className={`px-3.5 py-1.5 rounded-md text-xs font-semibold transition-colors ${
              subTab === "employees" ? "bg-white shadow-xs text-indigo-700" : "text-slate-600"
            }`}
          >
            Employees ({employees.length})
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search name, ID, role..."
              className="pl-9 pr-3 py-1.5 rounded-lg border border-slate-300 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <select
            value={deptFilter}
            onChange={(e) => setDeptFilter(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs bg-white"
          >
            <option value="">All Departments</option>
            <option value="Engineering">Engineering</option>
            <option value="Product">Product</option>
            <option value="Sales">Sales</option>
            <option value="Operations">Operations</option>
            <option value="People Ops">People Ops</option>
          </select>

          {subTab === "candidates" && (
            <select
              value={stageFilter}
              onChange={(e) => setStageFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs bg-white"
            >
              <option value="">All Stages</option>
              {STAGES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          )}

          <a
            href={api.exportCandidatesCsvUrl}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            <Download className="w-3.5 h-3.5" />
            Safe CSV
          </a>
        </div>
      </div>

      {/* Tables */}
      {subTab === "candidates" ? (
        <div className="card overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase tracking-wide">
              <tr>
                <th className="px-4 py-3 font-semibold">Candidate</th>
                <th className="px-4 py-3 font-semibold">Role</th>
                <th className="px-4 py-3 font-semibold">Stage</th>
                <th className="px-4 py-3 font-semibold">Source</th>
                <th className="px-4 py-3 font-semibold">Days in Stage</th>
                <th className="px-4 py-3 font-semibold">Score</th>
                <th className="px-4 py-3 font-semibold text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {candidates.map((c) => (
                <tr key={c.candidate_id} className="hover:bg-slate-50/80">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900 flex items-center gap-1.5">
                      {c.name}
                      {c.flagged_stale && (
                        <span
                          title="Flagged stale"
                          className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px]"
                        >
                          <Flag className="w-2.5 h-2.5" /> Stale
                        </span>
                      )}
                    </div>
                    <div className="text-slate-500 font-mono">{c.candidate_id}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="text-slate-800 font-medium">{c.role}</div>
                    <div className="text-slate-500">{c.department}</div>
                  </td>
                  <td className="px-4 py-3">
                    <StagePill stage={c.stage} />
                  </td>
                  <td className="px-4 py-3 text-slate-600">{c.source}</td>
                  <td className="px-4 py-3">
                    <span
                      className={
                        c.days_in_stage >= 10 &&
                        !["Hired", "Rejected"].includes(c.stage)
                          ? "font-semibold text-amber-700"
                          : "text-slate-700"
                      }
                    >
                      {c.days_in_stage}d
                    </span>
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-800">{c.score}/5</td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedCandidate(c);
                        setNextStage(c.stage === "Offer" ? "Hired" : "Offer");
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-indigo-200 bg-indigo-50 text-indigo-700 font-medium hover:bg-indigo-100"
                    >
                      Move <ArrowUpRight className="w-3 h-3" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase tracking-wide">
              <tr>
                <th className="px-4 py-3 font-semibold">Employee</th>
                <th className="px-4 py-3 font-semibold">Role</th>
                <th className="px-4 py-3 font-semibold">Location</th>
                <th className="px-4 py-3 font-semibold">Salary (Synthetic)</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold text-right">Actions (Approval)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {employees.map((e) => (
                <tr key={e.employee_id} className="hover:bg-slate-50/80">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{e.name}</div>
                    <div className="text-slate-500 font-mono">{e.employee_id}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="text-slate-800 font-medium">{e.designation}</div>
                    <div className="text-slate-500">{e.department}</div>
                  </td>
                  <td className="px-4 py-3 text-slate-600">{e.city}</td>
                  <td className="px-4 py-3 font-mono text-slate-800">
                    {e.salary.toLocaleString()}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                        e.status === "Active"
                          ? "bg-emerald-100 text-emerald-700"
                          : e.status === "On Leave"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-slate-200 text-slate-700"
                      }`}
                    >
                      {e.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setSalaryEmp(e);
                        setNewSalary(String(e.salary));
                      }}
                      className="px-2.5 py-1 rounded-md border border-slate-300 text-slate-700 font-medium hover:bg-slate-100"
                    >
                      Salary
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleQueueDelete(e)}
                      className="p-1.5 rounded-md border border-rose-200 text-rose-600 hover:bg-rose-50 align-middle"
                      title="Queue deletion approval"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Move Stage Modal */}
      {selectedCandidate && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="card max-w-md w-full p-5 space-y-4">
            <h3 className="text-sm font-semibold text-slate-900">
              Queue Stage Change — {selectedCandidate.name}
            </h3>
            <p className="text-xs text-slate-500">
              Current stage: <strong>{selectedCandidate.stage}</strong>. This action will create a
              pending approval request before updating the pipeline.
            </p>
            <select
              value={nextStage}
              onChange={(e) => setNextStage(e.target.value as CandidateStage)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {STAGES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setSelectedCandidate(null)}
                className="px-3.5 py-2 rounded-lg border border-slate-300 text-xs font-medium"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void handleQueueStage()}
                className="px-3.5 py-2 rounded-lg bg-indigo-600 text-white text-xs font-medium hover:bg-indigo-700"
              >
                Queue Approval
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Salary Modal */}
      {salaryEmp && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="card max-w-md w-full p-5 space-y-4">
            <h3 className="text-sm font-semibold text-slate-900">
              Queue Salary Adjustment — {salaryEmp.name}
            </h3>
            <p className="text-xs text-slate-500">
              Current salary: <strong>{salaryEmp.salary.toLocaleString()}</strong>. Changes are
              strictly validated and require human approval.
            </p>
            <input
              type="number"
              min={10000}
              max={50000000}
              value={newSalary}
              onChange={(e) => setNewSalary(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setSalaryEmp(null)}
                className="px-3.5 py-2 rounded-lg border border-slate-300 text-xs font-medium"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void handleQueueSalary()}
                className="px-3.5 py-2 rounded-lg bg-indigo-600 text-white text-xs font-medium hover:bg-indigo-700"
              >
                Queue Approval
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function StagePill({ stage }: { stage: CandidateStage }) {
  const styles: Record<CandidateStage, string> = {
    Applied: "bg-slate-100 text-slate-700",
    Screened: "bg-sky-100 text-sky-700",
    Interview: "bg-indigo-100 text-indigo-700",
    Offer: "bg-purple-100 text-purple-700",
    Hired: "bg-emerald-100 text-emerald-700",
    Rejected: "bg-rose-100 text-rose-700",
  };
  return (
    <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${styles[stage]}`}>
      {stage}
    </span>
  );
}
