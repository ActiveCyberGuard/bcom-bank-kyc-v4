import { Activity, AlertTriangle, Ban, CheckCircle2, Clock, Database, FileSearch, FileText, GitBranch, PencilLine, PlusCircle, Send, ShieldAlert, ShieldCheck, ShieldX, XCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Button, Card, ErrorState, PageHeader, RiskBadge, Skeleton, StatusBadge, cn } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import type { AppRow, Kpi } from "../types";
import { fmtDateTime, label } from "../utils/format";

interface Stats {
  scope_note: string; kpis: Kpi[]; drafts: number;
  risk_distribution: Record<string, number>; weekly: { label: string; count: number }[]; monthly: { label: string; count: number }[];
  processing: { decided: number; avg_hours_to_decision: number | null; approval_rate: number | null };
  recent_applications: AppRow[]; recent_audit?: { id: number; timestamp: string; username: string; action: string; result: string; application_id: string | null }[];
}
const RISK_COLORS: Record<string, string> = { low: "#10b981", medium: "#f59e0b", high: "#ef4444" };

const GREEN = "bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10", RED = "bg-red-50 text-red-600 dark:bg-red-500/10", AMBER = "bg-amber-50 text-amber-600 dark:bg-amber-500/10";
const BLUE = "bg-royal-50 text-royal-600 dark:bg-royal-500/15", VIOLET = "bg-violet-50 text-violet-600 dark:bg-violet-500/10", ORANGE = "bg-orange-50 text-orange-600 dark:bg-orange-500/10";
const LOOK: Record<string, { icon: typeof Clock; tone: string }> = {
  total: { icon: FileText, tone: BLUE }, cases: { icon: FileText, tone: BLUE }, drafts: { icon: PencilLine, tone: "bg-slate-100 text-slate-500 dark:bg-white/10" },
  pending: { icon: Clock, tone: AMBER }, awaiting: { icon: Clock, tone: AMBER }, medium_queue: { icon: Clock, tone: AMBER },
  approved: { icon: CheckCircle2, tone: GREEN }, approved_me: { icon: CheckCircle2, tone: GREEN },
  rejected: { icon: XCircle, tone: RED }, rejected_me: { icon: XCircle, tone: RED },
  high_risk: { icon: AlertTriangle, tone: ORANGE }, critical: { icon: AlertTriangle, tone: ORANGE },
  awaiting_compliance: { icon: ShieldAlert, tone: VIOLET }, escalated_me: { icon: Send, tone: VIOLET }, handled: { icon: CheckCircle2, tone: BLUE },
  doc_flags: { icon: FileSearch, tone: ORANGE }, blocked_tx: { icon: Ban, tone: RED },
};

function KpiCard({ k }: { k: Kpi }) {
  const look = LOOK[k.key] ?? { icon: FileText, tone: BLUE };
  return (
    <Link to={k.link}><Card className="group h-full p-5 transition hover:-translate-y-0.5 hover:shadow-glow">
      <div className="flex items-center justify-between"><span className="text-sm font-medium text-slate-500">{k.label}</span><span className={cn("rounded-xl p-2", look.tone)}><look.icon className="h-4 w-4" /></span></div>
      <div className="mt-3 text-3xl font-bold tracking-tight text-navy-900 dark:text-white">{k.value}</div>
      <div className="mt-1 text-xs text-slate-400">{k.hint}</div>
    </Card></Link>
  );
}

type StageStatus = "success" | "failed" | "running" | "queued" | "skipped" | "not_run" | "not_configured";
interface PipelineData { configured: boolean; error: string | null; stages: { id: number; name: string; status: StageStatus }[]; run: null | { number: number; branch: string; status: string; url: string } }
const DOT: Record<StageStatus, string> = { success: "bg-emerald-500", failed: "bg-red-500", running: "bg-royal-500 animate-pulse", queued: "bg-royal-300 animate-pulse", skipped: "bg-slate-300", not_run: "bg-slate-200 dark:bg-white/15", not_configured: "bg-slate-200 dark:bg-white/15" };

/** Admin-only: compact pipeline strip. The full view lives at /pipeline. */
function PipelineSummary() {
  const { data, error } = useAsync(() => api.get<PipelineData>("/api/v1/system/pipeline"), []);
  const failed = data?.stages.find((s) => s.status === "failed");
  return (
    <Card className="p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h3 className="flex items-center gap-2 font-semibold"><GitBranch className="h-4 w-4 text-royal-500" />DevSecOps pipeline</h3>
        <div className="flex items-center gap-3 text-sm">
          {data?.run && <Badge tone={data.run.status === "success" ? "green" : data.run.status === "failed" ? "red" : "blue"}>Run #{data.run.number} · {data.run.branch}</Badge>}
          <Link to="/pipeline" className="font-semibold text-royal-600">Open pipeline</Link>
        </div>
      </div>
      {error ? <p className="text-sm text-red-600">{error}</p> : !data ? <Skeleton className="h-10" /> : (
        <>
          <ol className="grid grid-cols-4 gap-2 sm:grid-cols-6 lg:grid-cols-11" aria-label="Pipeline stages">
            {data.stages.map((s) => (
              <li key={s.id} title={`${s.name}: ${label(s.status)}`} className="rounded-xl border border-slate-200 p-2 text-center dark:border-white/10">
                <span className={cn("mx-auto mb-1 block h-2.5 w-2.5 rounded-full", DOT[s.status])} /><span className="text-[11px] font-bold text-slate-500">S{s.id}</span>
              </li>))}
          </ol>
          <p className={cn("mt-3 text-xs", failed ? "font-semibold text-red-600" : "text-slate-400")}>
            {failed ? `Stage S${failed.id} (${failed.name}) failed. Deployment is blocked.` : data.configured ? "Live from GitHub Actions." : "Not connected: set GITHUB_REPOSITORY in the backend environment."}
          </p>
        </>)}
    </Card>
  );
}

function BusinessDashboard() {
  const { user } = useAuth();
  const { data, error, loading, reload } = useAsync(() => api.get<Stats>("/api/v1/dashboard/stats"), []);
  const [mode, setMode] = useState<"weekly" | "monthly">("weekly");

  const quick = {
    officer: [{ to: "/applications/new", text: "New application", icon: PlusCircle }],
    reviewer: [{ to: "/review", text: "Open approval center", icon: CheckCircle2 }],
    compliance: [{ to: "/compliance", text: "Open compliance center", icon: ShieldAlert }, { to: "/audit", text: "Audit trail", icon: FileText }],
    admin: [{ to: "/system", text: "System health", icon: ShieldAlert }, { to: "/audit", text: "Audit trail", icon: FileText }],
    maintainer: [],
  }[user!.role];

  return (
    <>
      <PageHeader title={`Good day, ${user?.full_name.split(" ")[0]}`} subtitle={data ? `Showing: ${data.scope_note}.` : "Loading your numbers…"}
        actions={quick.map((q) => <Link key={q.to} to={q.to}><Button variant={q.to === quick[0].to ? "primary" : "secondary"}><q.icon className="h-4 w-4" />{q.text}</Button></Link>)} />
      {error ? <Card><ErrorState message={error} onRetry={reload} /></Card> : loading || !data ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-28" />)}</div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{data.kpis.map((k) => <KpiCard key={k.key} k={k} />)}</div>
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="p-5 lg:col-span-2">
              <div className="mb-4 flex items-center justify-between"><h3 className="font-semibold">Application trend</h3>
                <div className="flex rounded-xl bg-slate-100 p-1 text-xs font-semibold dark:bg-white/10">
                  {(["weekly", "monthly"] as const).map((m) => <button key={m} onClick={() => setMode(m)} className={`rounded-lg px-3 py-1 capitalize ${mode === m ? "bg-white shadow dark:bg-royal-600" : "text-slate-500"}`}>{m}</button>)}</div></div>
              <div className="h-64"><ResponsiveContainer>
                {mode === "weekly" ? (
                  <AreaChart data={data.weekly}><defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#3562f5" stopOpacity={0.4} /><stop offset="1" stopColor="#3562f5" stopOpacity={0} /></linearGradient></defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} /><XAxis dataKey="label" fontSize={12} /><YAxis allowDecimals={false} fontSize={12} /><Tooltip />
                    <Area type="monotone" dataKey="count" name="Applications" stroke="#3562f5" strokeWidth={2.5} fill="url(#a)" /></AreaChart>
                ) : (
                  <BarChart data={data.monthly}><CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} /><XAxis dataKey="label" fontSize={12} /><YAxis allowDecimals={false} fontSize={12} /><Tooltip />
                    <Bar dataKey="count" name="Applications" fill="#22d3ee" radius={[8, 8, 0, 0]} /></BarChart>
                )}</ResponsiveContainer></div>
            </Card>
            <Card className="p-5"><h3 className="mb-2 font-semibold">Risk distribution</h3>
              <div className="h-48"><ResponsiveContainer><PieChart><Pie data={Object.entries(data.risk_distribution).map(([k, v]) => ({ name: label(k), key: k, value: v }))} dataKey="value" innerRadius={48} outerRadius={78} paddingAngle={3}>
                {Object.keys(data.risk_distribution).map((k) => <Cell key={k} fill={RISK_COLORS[k]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer></div>
              <div className="mt-2 flex justify-center gap-4 text-xs">{Object.entries(data.risk_distribution).map(([k, v]) => <span key={k} className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-full" style={{ background: RISK_COLORS[k] }} />{label(k)} {v}</span>)}</div>
            </Card>
          </div>
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="p-5"><h3 className="mb-4 font-semibold">Processing statistics</h3>
              <dl className="space-y-4 text-sm">
                <div className="flex justify-between"><dt className="text-slate-500">Decisions made</dt><dd className="font-semibold">{data.processing.decided}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500">Avg. time to decision</dt><dd className="font-semibold">{data.processing.avg_hours_to_decision != null ? `${data.processing.avg_hours_to_decision} h` : "—"}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500">Approval rate</dt><dd className="font-semibold">{data.processing.approval_rate != null ? `${data.processing.approval_rate}%` : "—"}</dd></div>
                {user!.role === "officer" && <div className="flex justify-between"><dt className="text-slate-500">Drafts in progress</dt><dd className="font-semibold">{data.drafts}</dd></div>}</dl></Card>
            <Card className="p-5 lg:col-span-2"><h3 className="mb-3 font-semibold">Recent applications</h3>
              <div className="divide-y divide-slate-100 dark:divide-white/10">{data.recent_applications.length === 0 && <p className="py-6 text-center text-sm text-slate-400">No applications in your scope yet</p>}
                {data.recent_applications.map((a) => (
                  <Link key={a.id} to={`/applications/${a.ref}`} className="flex items-center justify-between gap-3 py-3 hover:opacity-80">
                    <div><div className="text-sm font-semibold text-navy-900 dark:text-white">{a.full_name ?? "Untitled draft"}</div><div className="text-xs text-slate-400">{a.ref} · {fmtDateTime(a.created_at)}</div></div>
                    <div className="flex items-center gap-2"><RiskBadge level={a.risk_level} critical={a.risk_critical} /><StatusBadge status={a.status} /></div></Link>))}</div></Card>
          </div>
          {data.recent_audit && (
            <Card className="p-5"><div className="mb-3 flex items-center justify-between"><h3 className="font-semibold">Recent audit events</h3><Link to="/audit" className="text-sm font-semibold text-royal-600">View all</Link></div>
              <div className="divide-y divide-slate-100 text-sm dark:divide-white/10">{data.recent_audit.map((e) => (
                <div key={e.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5"><span><b>{e.username}</b> · {label(e.action)}{e.application_id && <span className="text-slate-400"> · {e.application_id}</span>}</span>
                  <span className="text-xs text-slate-400">{fmtDateTime(e.timestamp)} · {e.result}</span></div>))}</div></Card>)}
        </div>
      )}
    </>
  );
}

interface Health { status: string; uptime_seconds: number; database: string; audit_chain: { valid: boolean; checked: number }; security_today: { failed_logins: number; blocked_logins: number; access_denied: number } }
const uptime = (s: number) => `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;

/** Home for the people who maintain the platform: pipeline and infrastructure health, no customer data. */
function MaintainerHome() {
  const { user } = useAuth();
  const { data, error, reload } = useAsync(() => api.get<Health>("/api/v1/system/health"), []);
  return (
    <>
      <PageHeader title={`System operations, ${user?.full_name.split(" ")[0]}`}
        subtitle="Pipeline and platform health. This role cannot see customer applications, documents, transactions or audit data."
        actions={<><Link to="/pipeline"><Button><GitBranch className="h-4 w-4" />Open pipeline</Button></Link><Link to="/system"><Button variant="secondary"><Activity className="h-4 w-4" />System health</Button></Link></>} />
      <div className="space-y-6">
        <PipelineSummary />
        {error ? <Card><ErrorState message={error} onRetry={reload} /></Card> : !data ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-5"><Activity className="mb-2 h-5 w-5 text-emerald-500" /><div className="text-sm text-slate-500">API status</div><div className="text-xl font-bold capitalize">{data.status}</div><div className="text-xs text-slate-400">uptime {uptime(data.uptime_seconds)}</div></Card>
            <Card className="p-5"><Database className="mb-2 h-5 w-5 text-royal-500" /><div className="text-sm text-slate-500">Database</div><div className="text-xl font-bold uppercase">{data.database}</div></Card>
            <Card className="p-5">{data.audit_chain.valid ? <ShieldCheck className="mb-2 h-5 w-5 text-emerald-500" /> : <ShieldX className="mb-2 h-5 w-5 text-red-500" />}<div className="text-sm text-slate-500">Audit chain</div><div className="text-xl font-bold">{data.audit_chain.valid ? "Intact" : "TAMPERED"}</div></Card>
            <Card className="p-5"><div className="text-sm text-slate-500">Security events today</div><div className="mt-1 space-y-1 text-sm"><div className="flex justify-between">Failed logins<b>{data.security_today.failed_logins}</b></div><div className="flex justify-between">Blocked<b>{data.security_today.blocked_logins}</b></div><div className="flex justify-between">Access denied<b>{data.security_today.access_denied}</b></div></div></Card>
          </div>)}
      </div>
    </>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  return user?.role === "maintainer" ? <MaintainerHome /> : <BusinessDashboard />;
}
