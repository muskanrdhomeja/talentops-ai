import { useEffect, useState } from "react";
import { CheckCircle2, Cpu, Play, ShieldCheck, XCircle } from "lucide-react";
import { api } from "../api";
import type {
  EvalSuiteResult,
  McpToolsResponse,
  PublicConfig,
  TelemetrySnapshot,
} from "../types";

export default function SystemTab({ refreshKey }: { refreshKey: number }) {
  const [mcp, setMcp] = useState<McpToolsResponse | null>(null);
  const [telemetry, setTelemetry] = useState<TelemetrySnapshot | null>(null);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [evalResult, setEvalResult] = useState<EvalSuiteResult | null>(null);
  const [runningEvals, setRunningEvals] = useState(false);

  useEffect(() => {
    void Promise.all([api.getMcpTools(), api.getTelemetry(), api.getConfig()]).then(
      ([m, t, c]) => {
        setMcp(m);
        setTelemetry(t);
        setConfig(c);
      }
    );
  }, [refreshKey]);

  const handleRunEvals = async () => {
    setRunningEvals(true);
    try {
      const res = await api.runEvals();
      setEvalResult(res);
    } finally {
      setRunningEvals(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Telemetry & Public Config */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Cpu className="w-4 h-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">Telemetry & Token Budget</h2>
          </div>
          {telemetry && (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
              <Metric label="Requests" value={telemetry.total_requests} />
              <Metric label="Security Blocks" value={telemetry.security_blocks} />
              <Metric label="Errors" value={telemetry.error_count} />
              <Metric label="Avg Latency" value={`${telemetry.avg_latency_ms}ms`} />
              <Metric label="P95 Latency" value={`${telemetry.p95_latency_ms}ms`} />
              <Metric
                label="Tokens Used"
                value={`${telemetry.total_tokens} (${telemetry.budget_used_pct}%)`}
              />
            </div>
          )}
        </div>

        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">Runtime Model Configuration</h2>
          {config && (
            <div className="grid grid-cols-2 gap-2 text-xs text-slate-700">
              <ConfigRow label="Environment" value={config.app_env} />
              <ConfigRow label="Data Backend" value={config.data_backend} />
              <ConfigRow label="Primary Model" value={config.groq_model} />
              <ConfigRow label="Fallback Model" value={config.groq_fallback_model} />
              <ConfigRow
                label="Rate Limit"
                value={`${
                  config.public_demo_mode
                    ? (config.public_chat_rate_limit_per_minute ?? 8)
                    : config.rate_limit_requests_per_minute
                } req/min`}
              />
              <ConfigRow
                label="Access Mode"
                value={
                  config.public_demo_mode
                    ? "Public Sandbox (Admin Key Protected)"
                    : config.auth_required
                      ? "API Key Required"
                      : "Dev Optional"
                }
              />
            </div>
          )}
        </div>
      </div>

      {/* Systematic LLM Eval Suite */}
      <div className="card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Systematic Evaluation Suite</h2>
            <p className="text-xs text-slate-500">
              Tests tool selection, structured outputs, human approvals, grounding, prompt injection, and regression (offline sandbox)
            </p>
          </div>
          <button
            type="button"
            disabled={runningEvals}
            onClick={() => void handleRunEvals()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" />
            {runningEvals ? "Running Evals…" : "Run Evaluation Suite"}
          </button>
        </div>

        {evalResult && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <Metric label="Pass Rate" value={`${evalResult.pass_rate_pct}%`} />
              <Metric label="Passed" value={evalResult.passed_cases} />
              <Metric label="Failed" value={evalResult.failed_cases} />
              <Metric label="Mode" value={evalResult.evaluation_mode} />
            </div>

            <div className="overflow-x-auto border border-slate-200 rounded-lg">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="px-3 py-2">Case</th>
                    <th className="px-3 py-2">Category</th>
                    <th className="px-3 py-2">Prompt</th>
                    <th className="px-3 py-2">Tools Called</th>
                    <th className="px-3 py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {evalResult.results.map((r) => (
                    <tr key={r.case_id}>
                      <td className="px-3 py-2 font-mono font-semibold">{r.case_id}</td>
                      <td className="px-3 py-2 text-slate-600">{r.category}</td>
                      <td className="px-3 py-2 text-slate-800 max-w-xs truncate">{r.prompt}</td>
                      <td className="px-3 py-2 font-mono text-[11px] text-slate-600">
                        {r.tools_called.join(", ") || (r.security_blocked ? "security_guard" : "—")}
                      </td>
                      <td className="px-3 py-2">
                        {r.passed ? (
                          <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                            <CheckCircle2 className="w-3.5 h-3.5" /> Pass
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-rose-700 font-semibold">
                            <XCircle className="w-3.5 h-3.5" /> Fail
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Live FastMCP Catalog */}
      <div className="card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Official FastMCP Server Tool Catalog
            </h2>
            <p className="text-xs text-slate-500">
              {mcp?.sdk} · Transports: {mcp?.transports.join(" | ")}
            </p>
          </div>
          <span className="px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 text-xs font-semibold">
            {mcp?.count ?? 0} tools registered
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {mcp?.tools.map((t) => (
            <div key={t.name} className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs font-semibold text-slate-900">{t.name}</span>
                {t.requires_human_approval ? (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[10px] font-semibold">
                    <ShieldCheck className="w-3 h-3" /> Approval Required
                  </span>
                ) : (
                  <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 text-[10px] font-semibold">
                    Read-Only
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">{t.description}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div className="text-sm font-bold text-slate-900 mt-0.5 truncate">{value}</div>
    </div>
  );
}

function ConfigRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-slate-50 border border-slate-200 px-3 py-2 flex flex-col gap-0.5">
      <span className="text-[11px] text-slate-500">{label}</span>
      <span className="font-mono text-xs font-medium text-slate-800 break-all">{value}</span>
    </div>
  );
}
