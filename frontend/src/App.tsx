import { useCallback, useEffect, useState } from "react";
import {
  BarChart3,
  Bot,
  Cpu,
  FileText,
  Menu,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { api } from "./api";
import type { OverviewResponse } from "./types";
import OverviewTab from "./components/OverviewTab";
import AssistantTab from "./components/AssistantTab";
import PipelineTab from "./components/PipelineTab";
import ApprovalsTab from "./components/ApprovalsTab";
import ReportsTab from "./components/ReportsTab";
import SystemTab from "./components/SystemTab";

type TabId = "overview" | "assistant" | "pipeline" | "approvals" | "reports" | "system";

const NAV_ITEMS: Array<{ id: TabId; label: string; icon: typeof BarChart3 }> = [
  { id: "overview", label: "Overview", icon: BarChart3 },
  { id: "assistant", label: "AI Assistant", icon: Bot },
  { id: "pipeline", label: "Pipeline & Directory", icon: Users },
  { id: "approvals", label: "Approvals", icon: ShieldCheck },
  { id: "reports", label: "Reports", icon: FileText },
  { id: "system", label: "MCP & Evals", icon: Cpu },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [toast, setToast] = useState<string | null>(null);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3500);
  }, []);

  const refreshOverview = useCallback(async () => {
    try {
      const data = await api.getOverview(10);
      setOverview(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard data.");
    }
  }, []);

  useEffect(() => {
    void refreshOverview();
  }, [refreshOverview, refreshKey]);

  const handleGlobalRefresh = useCallback(() => {
    setRefreshKey((k) => k + 1);
  }, []);

  const handleResetDemo = async () => {
    try {
      await api.resetDemo();
      handleGlobalRefresh();
      showToast("Synthetic demo workspace reset.");
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Reset failed.");
    }
  };

  const pendingCount = overview?.pending_approvals_count ?? 0;

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-white border-r border-slate-200 flex flex-col transition-transform duration-200 lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="h-16 px-5 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center shadow-xs">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <div className="font-semibold text-sm leading-tight text-slate-900">TalentOps AI</div>
              <div className="text-[11px] text-slate-500">HR & Recruitment Agent</div>
            </div>
          </div>
          <button
            type="button"
            className="lg:hidden p-1 text-slate-500 hover:text-slate-800"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setActiveTab(item.id);
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="w-4 h-4" />
                  {item.label}
                </span>
                {item.id === "approvals" && pendingCount > 0 && (
                  <span className="px-2 py-0.5 text-xs font-semibold rounded-full bg-amber-100 text-amber-800">
                    {pendingCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-200 space-y-2.5">
          <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5 text-xs text-slate-600 space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-medium text-slate-700">LLM Engine</span>
              <span
                className={`px-1.5 py-0.5 rounded font-medium ${
                  overview?.groq_mode === "groq_live"
                    ? "bg-emerald-100 text-emerald-700"
                    : error
                      ? "bg-rose-100 text-rose-700"
                      : overview
                        ? "bg-slate-200 text-slate-700"
                        : "bg-slate-100 text-slate-500"
                }`}
              >
                {overview?.groq_mode === "groq_live"
                  ? "Groq Live"
                  : error
                    ? "Auth Error"
                    : overview
                      ? "Local Demo"
                      : "Connecting…"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="font-medium text-slate-700">Dataset</span>
              <span className="text-slate-600">Synthetic</span>
            </div>
          </div>

          <button
            type="button"
            onClick={handleResetDemo}
            className="w-full flex items-center justify-center gap-1.5 px-3 py-2 text-xs font-medium rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-100 transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset Demo Data
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-slate-200 px-4 lg:px-8 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="lg:hidden p-1.5 rounded-lg text-slate-600 hover:bg-slate-100"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <h1 className="text-base sm:text-lg font-semibold text-slate-900">
              {NAV_ITEMS.find((n) => n.id === activeTab)?.label}
            </h1>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 font-medium border border-indigo-100">
              <ShieldCheck className="w-3.5 h-3.5" />
              Human Approval Enabled
            </span>
            <span className="inline-flex items-center px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 font-medium">
              Synthetic Data Only
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-7xl w-full mx-auto">
          {error && (
            <div className="mb-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 px-4 py-3 text-sm">
              {error}
            </div>
          )}

          {activeTab === "overview" && (
            <OverviewTab
              overview={overview}
              onRefresh={handleGlobalRefresh}
              onNotify={showToast}
              onNavigate={(tab) => setActiveTab(tab)}
            />
          )}
          {activeTab === "assistant" && (
            <AssistantTab
              onRefresh={handleGlobalRefresh}
              onNotify={showToast}
              onGoApprovals={() => setActiveTab("approvals")}
            />
          )}
          {activeTab === "pipeline" && (
            <PipelineTab
              refreshKey={refreshKey}
              onRefresh={handleGlobalRefresh}
              onNotify={showToast}
            />
          )}
          {activeTab === "approvals" && (
            <ApprovalsTab
              refreshKey={refreshKey}
              onRefresh={handleGlobalRefresh}
              onNotify={showToast}
            />
          )}
          {activeTab === "reports" && <ReportsTab refreshKey={refreshKey} />}
          {activeTab === "system" && <SystemTab refreshKey={refreshKey} />}
        </main>
      </div>

      {toast && (
        <div className="fixed bottom-5 right-5 z-50 bg-slate-900 text-white text-sm px-4 py-2.5 rounded-lg shadow-lg border border-slate-700">
          {toast}
        </div>
      )}
    </div>
  );
}
