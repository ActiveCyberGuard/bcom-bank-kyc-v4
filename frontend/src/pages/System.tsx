import { Activity, Database, ShieldCheck, ShieldX } from "lucide-react";
import { Badge, Card, ErrorState, PageHeader, Skeleton } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { fmtDateTime } from "../utils/format";

interface Health {
  status: string; uptime_seconds: number; database: string; counts: { users: number; applications: number; audit_records: number };
  audit_chain: { valid: boolean; checked: number }; security_today: { failed_logins: number; blocked_logins: number; access_denied: number };
  recent_security_events: { id: number; timestamp: string; username: string; action: string; result: string; ip_address: string | null }[];
}
const uptime = (s: number) => `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;

export default function System() {
  const { data, error, reload } = useAsync(() => api.get<Health>("/api/v1/system/health"), []);
  if (error) return <Card><ErrorState message={error} onRetry={reload} /></Card>;
  if (!data) return <div className="grid gap-4 sm:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-28" />)}</div>;
  return (
    <>
      <PageHeader title="System health & security" subtitle="Live status from the running API." />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-5"><Activity className="mb-2 h-5 w-5 text-emerald-500" /><div className="text-sm text-slate-500">API status</div><div className="text-xl font-bold capitalize">{data.status}</div><div className="text-xs text-slate-400">uptime {uptime(data.uptime_seconds)}</div></Card>
        <Card className="p-5"><Database className="mb-2 h-5 w-5 text-royal-500" /><div className="text-sm text-slate-500">Database</div><div className="text-xl font-bold uppercase">{data.database}</div><div className="text-xs text-slate-400">{data.counts.users} users · {data.counts.applications} applications</div></Card>
        <Card className="p-5">{data.audit_chain.valid ? <ShieldCheck className="mb-2 h-5 w-5 text-emerald-500" /> : <ShieldX className="mb-2 h-5 w-5 text-red-500" />}<div className="text-sm text-slate-500">Audit chain</div><div className="text-xl font-bold">{data.audit_chain.valid ? "Intact" : "TAMPERED"}</div><div className="text-xs text-slate-400">{data.audit_chain.checked} of {data.counts.audit_records} records verified</div></Card>
        <Card className="p-5"><div className="text-sm text-slate-500">Security events today</div><div className="mt-1 space-y-1 text-sm"><div className="flex justify-between">Failed logins<b>{data.security_today.failed_logins}</b></div><div className="flex justify-between">Blocked (locked)<b>{data.security_today.blocked_logins}</b></div><div className="flex justify-between">Access denied<b>{data.security_today.access_denied}</b></div></div></Card>
      </div>
      <Card className="p-5"><h3 className="mb-3 font-semibold">Recent security events</h3>
        {data.recent_security_events.length === 0 ? <p className="py-6 text-center text-sm text-slate-400">No suspicious events recorded</p> : (
          <div className="divide-y divide-slate-100 text-sm dark:divide-white/10">{data.recent_security_events.map((e) => (
            <div key={e.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5"><span><b>{e.username}</b> · <span className="font-mono text-xs">{e.action}</span> {e.ip_address && <span className="text-xs text-slate-400">from {e.ip_address}</span>}</span>
              <span className="flex items-center gap-2 text-xs text-slate-400">{fmtDateTime(e.timestamp)}<Badge tone={e.result === "BLOCKED" ? "amber" : "red"}>{e.result}</Badge></span></div>))}</div>)}</Card>
    </>
  );
}
