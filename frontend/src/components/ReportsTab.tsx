import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { api } from "../api";
import type { RecruitmentReport } from "../types";

export default function ReportsTab({ refreshKey }: { refreshKey: number }) {
  const [report, setReport] = useState<RecruitmentReport | null>(null);
  const [threshold, setThreshold] = useState(10);

  useEffect(() => {
    void api.getReport(threshold).then(setReport);
  }, [threshold, refreshKey]);

  if (!report) {
    return <div className="card p-8 text-sm text-slate-500">Generating structured report…</div>;
  }

  return (
    <div className="space-y-6">
      <div className="card p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
            Structured Recruitment Report
          </div>
          <h2 className="text-lg font-bold text-slate-900 mt-0.5">
            Pipeline Health & Operational Bottlenecks
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Source: {report.data_source} · Generated {new Date(report.generated_at).toLocaleString()}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label className="text-xs text-slate-600 flex items-center gap-1.5">
            SLA (days):
            <select
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
              className="rounded-lg border border-slate-300 px-2 py-1 text-xs bg-white"
            >
              <option value={5}>5</option>
              <option value={7}>7</option>
              <option value={10}>10</option>
              <option value={14}>14</option>
            </select>
          </label>
          <a
            href={api.exportCandidatesCsvUrl}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-medium hover:bg-indigo-700"
          >
            <Download className="w-3.5 h-3.5" />
            Export Safe CSV
          </a>
        </div>
      </div>

      <div className="card p-5 space-y-2">
        <h3 className="text-sm font-semibold text-slate-900">Executive Summary</h3>
        <p className="text-sm text-slate-700 leading-relaxed">{report.executive_summary}</p>
      </div>

      {/* Funnel Table */}
      <div className="card overflow-x-auto">
        <div className="px-5 py-3.5 border-b border-slate-200 font-semibold text-sm text-slate-900">
          Stage-by-Stage Funnel Conversion
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
            <tr>
              <th className="px-5 py-2.5">Stage</th>
              <th className="px-5 py-2.5">Transition</th>
              <th className="px-5 py-2.5">Currently In Stage</th>
              <th className="px-5 py-2.5">Reached Stage</th>
              <th className="px-5 py-2.5">Conversion</th>
              <th className="px-5 py-2.5">Drop-Off</th>
              <th className="px-5 py-2.5">Avg Days in Stage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {report.funnel.map((s) => (
              <tr key={s.stage}>
                <td className="px-5 py-2.5 font-semibold text-slate-900">{s.stage}</td>
                <td className="px-5 py-2.5 text-slate-600">{s.transition}</td>
                <td className="px-5 py-2.5">{s.count}</td>
                <td className="px-5 py-2.5">{s.reached_count}</td>
                <td className="px-5 py-2.5 font-medium text-indigo-700">
                  {s.conversion_from_previous_pct}%
                </td>
                <td className="px-5 py-2.5 text-slate-600">
                  {s.drop_count > 0 ? `-${s.drop_count} (${s.drop_pct}%)` : "—"}
                </td>
                <td className="px-5 py-2.5">{s.avg_days_in_stage}d</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Departments */}
        <div className="card overflow-x-auto">
          <div className="px-5 py-3.5 border-b border-slate-200 font-semibold text-sm text-slate-900">
            Department Breakdown
          </div>
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-4 py-2.5">Department</th>
                <th className="px-4 py-2.5">Open</th>
                <th className="px-4 py-2.5">Hired</th>
                <th className="px-4 py-2.5">Avg Cycle</th>
                <th className="px-4 py-2.5">Headcount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report.departments.map((d) => (
                <tr key={d.department}>
                  <td className="px-4 py-2.5 font-medium text-slate-900">{d.department}</td>
                  <td className="px-4 py-2.5">{d.open_candidates}</td>
                  <td className="px-4 py-2.5 text-emerald-700 font-medium">{d.hired}</td>
                  <td className="px-4 py-2.5">{d.avg_days_in_pipeline}d</td>
                  <td className="px-4 py-2.5">{d.headcount}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Recommended Actions */}
        <div className="card p-5 space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Recommended Actions</h3>
          <ol className="list-decimal list-inside space-y-2 text-xs text-slate-700 leading-relaxed">
            {report.recommended_actions.map((act, idx) => (
              <li key={idx}>{act}</li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}
