import { AlertTriangle, CheckCircle2, Clock, FileText, PlusCircle, ShieldAlert, XCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button, Card, ErrorState, PageHeader, RiskBadge, Skeleton, StatusBadge } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import type { AppRow } from "../types";
import { fmtDateTime, label } from "../utils/format";

interface Stats {
  total: number; pending: number; approved: number; rejected: number; high_risk: number; awaiting_compliance: number; drafts: number;
  risk_distribution: Record<string, number>; weekly: { label: string; count: number }[]; monthly: { label: string; count: number }[];
  processing: { decided: number; avg_hours_to_decision: number | null; approval_rate: number | null };
  recent_applications: AppRow[]; recent_audit?: { id: number; timestamp: string; username: string; action: string; result: string; application_id: string | null }[];
}
const RISK_COLORS: Record<string, string> = { low: "#10b981", medium: "#f59e0b", high: "#ef4444" };

function Kpi({ icon: Icon, title, value, tone, to }: { icon: typeof Clock; title: string; value: number; tone: string; to: string }) {
  return (
    <Link to={to}><Card className="group p-5 transition hover:-translate-y-0.5 hover:shadow-glow">
      <div className="flex items-center justify-between"><span className="text-sm font-medium text-slate-500">{title}</span><span className={`rounded-xl p-2 ${tone}`}><Icon className="h-4 w-4" /></span></div>
      <div className="mt-3 text-3xl font-bold tracking-tight text-navy-900 dark:text-white">{value}</div>
    </Card></Link>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const { data, error, loading, reload } = useAsync(() => api.get<Stats>("/api/v1/dashboard/stats"), []);
  const [mode, setMode] = useState<"weekly" | "monthly">("weekly");

  const quick = {
    officer: [{ to: "/applications/new", text: "New application", icon: PlusCircle }],
    reviewer: [{ to: "/review", text: "Open approval center", icon: CheckCircle2 }],
    compliance: [{ to: "/compliance", text: "Open compliance center", icon: ShieldAlert }, { to: "/audit", text: "Audit trail", icon: FileText }],
    admin: [{ to: "/system", text: "System health", icon: ShieldAlert }, { to: "/audit", text: "Audit trail", icon: FileText }],
  }[user!.role];

  return (
    <>
      <PageHeader title={`Good day, ${user?.full_name.split(" ")[0]}`} subtitle="Here is what is happening across onboarding today."
        actions={quick.map((q) => <Link key={q.to} to={q.to}><Button variant={q.to === quick[0].to ? "primary" : "secondary"}><q.icon className="h-4 w-4" />{q.text}</Button></Link>)} />
      {error ? <Card><ErrorState message={error} onRetry={reload} /></Card> : loading || !data ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-28" />)}</div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Kpi icon={FileText} title="Total applications" value={data.total} tone="bg-royal-50 text-royal-600 dark:bg-royal-500/15" to="/applications" />
            <Kpi icon={Clock} title="Pending" value={data.pending} tone="bg-amber-50 text-amber-600 dark:bg-amber-500/10" to="/applications" />
            <Kpi icon={CheckCircle2} title="Approved" value={data.approved} tone="bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10" to="/applications" />
            <Kpi icon={XCircle} title="Rejected" value={data.rejected} tone="bg-red-50 text-red-600 dark:bg-red-500/10" to="/applications" />
            <Kpi icon={AlertTriangle} title="High risk" value={data.high_risk} tone="bg-orange-50 text-orange-600 dark:bg-orange-500/10" to="/applications" />
            <Kpi icon={ShieldAlert} title="Awaiting compliance" value={data.awaiting_compliance} tone="bg-violet-50 text-violet-600 dark:bg-violet-500/10" to="/applications" />
          </div>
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
                <div className="flex justify-between"><dt className="text-slate-500">Drafts in progress</dt><dd className="font-semibold">{data.drafts}</dd></div></dl></Card>
            <Card className="p-5 lg:col-span-2"><h3 className="mb-3 font-semibold">Recent applications</h3>
              <div className="divide-y divide-slate-100 dark:divide-white/10">{data.recent_applications.length === 0 && <p className="py-6 text-center text-sm text-slate-400">No applications yet</p>}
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
