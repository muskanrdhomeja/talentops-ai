import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Flag,
  TrendingUp,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import type { OverviewResponse } from "../types";

interface Props {
  overview: OverviewResponse | null;
  onRefresh: () => void;
  onNotify: (msg: string) => void;
  onNavigate: (tab: "assistant" | "approvals" | "reports") => void;
}

const FUNNEL_COLORS = ["#4f46e5", "#6366f1", "#818cf8", "#10b981", "#059669"];

export default function OverviewTab({ overview, onRefresh, onNotify, onNavigate }: Props) {
  if (!overview) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 animate-pulse">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="card h-28 bg-slate-100" />
        ))}
      </div>
    );
  }

  const { report, funnel, sources, bottlenecks, pending_approvals_count } = overview;

  const handleFlagStaleWorkflow = async () => {
    try {
      const apr = await api.queueFlagStale(10);
      onRefresh();
      onNotify(`Queued approval ${apr.approval_id} to flag stale candidates.`);
      onNavigate("approvals");
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to queue workflow.");
    }
  };

  return (
    <div className="space-y-6">
      {/* Executive Welcome Banner */}
      <div className="card p-5 bg-gradient-to-r from-indigo-600 to-indigo-700 text-white border-0 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="space-y-1 max-w-2xl">
          <div className="text-xs uppercase tracking-wider text-indigo-200 font-semibold">
            Executive Snapshot · Synthetic Workspace
          </div>
          <p className="text-sm md:text-base leading-relaxed text-white/95">
            {report.executive_summary}
          </p>
        </div>
        <div className="flex flex-wrap gap-2 shrink-0">
          <button
            type="button"
            onClick={() => onNavigate("assistant")}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-white text-indigo-700 text-sm font-medium hover:bg-indigo-50 transition-colors"
          >
            Ask AI Assistant
            <ArrowRight className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={handleFlagStaleWorkflow}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-500/40 text-white border border-white/25 text-sm font-medium hover:bg-indigo-500/60 transition-colors"
          >
            <Flag className="w-4 h-4" />
            Flag Stale Pipeline
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Active Candidates"
          value={report.active_candidates}
          sub={`${report.total_candidates} total · ${report.hired_count} hired`}
          icon={Users}
          tone="indigo"
        />
        <KpiCard
          label="Avg Time in Pipeline"
          value={`${report.avg_time_in_pipeline_days}d`}
          sub={`${report.offer_acceptance_proxy_pct}% hired/(hired+offer)`}
          icon={Clock}
          tone="slate"
        />
        <KpiCard
          label="Past Stage SLA (≥10d)"
          value={report.stale_candidates_count}
          sub="Needs recruiter / HM triage"
          icon={AlertTriangle}
          tone={report.stale_candidates_count > 0 ? "amber" : "emerald"}
        />
        <KpiCard
          label="Pending Approvals"
          value={pending_approvals_count}
          sub={`${report.total_employees} employees in directory`}
          icon={CheckCircle2}
          tone={pending_approvals_count > 0 ? "amber" : "emerald"}
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Recruitment Funnel (Reached)</h2>
              <p className="text-xs text-slate-500">Cumulative candidates progressing through each stage</p>
            </div>
            <TrendingUp className="w-4 h-4 text-indigo-600" />
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={funnel} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="stage" tick={{ fontSize: 12, fill: "#475569" }} />
                <YAxis tick={{ fontSize: 12, fill: "#475569" }} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    borderRadius: 10,
                    border: "1px solid #e2e8f0",
                    fontSize: 12,
                  }}
                />
                <Bar
                  dataKey="reached_count"
                  name="Reached Stage"
                  radius={[6, 6, 0, 0]}
                  isAnimationActive={false}
                >
                  {funnel.map((entry, idx) => (
                    <Cell key={entry.stage} fill={FUNNEL_COLORS[idx % FUNNEL_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Source Effectiveness</h2>
            <p className="text-xs text-slate-500">Hire rate % across sourcing channels</p>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={sources}
                layout="vertical"
                margin={{ top: 4, right: 20, left: 16, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                <XAxis type="number" unit="%" tick={{ fontSize: 12, fill: "#475569" }} />
                <YAxis dataKey="source" type="category" width={100} tick={{ fontSize: 12, fill: "#475569" }} />
                <Tooltip
                  contentStyle={{
                    borderRadius: 10,
                    border: "1px solid #e2e8f0",
                    fontSize: 12,
                  }}
                />
                <Bar
                  dataKey="hire_rate_pct"
                  name="Hire Rate %"
                  fill="#10b981"
                  radius={[0, 6, 6, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Bottlenecks Panel */}
      <div className="card p-5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Operational Bottlenecks</h2>
            <p className="text-xs text-slate-500">
              Objective SLA, role stall, drop-off, and source quality alerts
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate("reports")}
            className="text-xs font-medium text-indigo-600 hover:text-indigo-800"
          >
            View full structured report →
          </button>
        </div>

        {bottlenecks.length === 0 ? (
          <p className="text-sm text-slate-500">No bottlenecks detected at current thresholds.</p>
        ) : (
          <div className="space-y-3">
            {bottlenecks.map((item, idx) => (
              <div
                key={`${item.title}-${idx}`}
                className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 flex flex-col md:flex-row md:items-center md:justify-between gap-3"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <SeverityBadge severity={item.severity} />
                    <span className="text-sm font-semibold text-slate-900">{item.title}</span>
                  </div>
                  <p className="text-xs text-slate-600">{item.evidence}</p>
                  <p className="text-xs text-indigo-700 font-medium">
                    Recommendation: {item.recommendation}
                  </p>
                </div>
                <div className="shrink-0 text-right">
                  <div className="text-lg font-bold text-slate-800">{item.affected_count}</div>
                  <div className="text-[11px] text-slate-500">affected</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  icon: Icon,
  tone,
}: {
  label: string;
  value: string | number;
  sub: string;
  icon: typeof Users;
  tone: "indigo" | "slate" | "amber" | "emerald";
}) {
  const toneClasses = {
    indigo: "bg-indigo-50 text-indigo-600",
    slate: "bg-slate-100 text-slate-600",
    amber: "bg-amber-50 text-amber-600",
    emerald: "bg-emerald-50 text-emerald-600",
  };
  return (
    <div className="card p-5 flex items-start justify-between gap-3">
      <div>
        <div className="text-xs font-medium text-slate-500">{label}</div>
        <div className="text-2xl font-bold text-slate-900 mt-1">{value}</div>
        <div className="text-xs text-slate-500 mt-1">{sub}</div>
      </div>
      <div className={`w-10 h-10 rounded-lg flex items-center justify-center shrink-0 ${toneClasses[tone]}`}>
        <Icon className="w-5 h-5" />
      </div>
    </div>
  );
}

function SeverityBadge({ severity }: { severity: "high" | "medium" | "low" }) {
  const styles = {
    high: "bg-rose-100 text-rose-700 border-rose-200",
    medium: "bg-amber-100 text-amber-800 border-amber-200",
    low: "bg-slate-200 text-slate-700 border-slate-300",
  };
  return (
    <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold uppercase border ${styles[severity]}`}>
      {severity}
    </span>
  );
}
