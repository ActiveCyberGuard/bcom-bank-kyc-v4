import { Download, ShieldCheck, ShieldX } from "lucide-react";
import { useState } from "react";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, Empty, ErrorState, Input, Modal, PageHeader, Pager, Select, TableSkeleton } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api, qs } from "../services/api";
import type { AuditRow, Page } from "../types";
import { fmtDateTime } from "../utils/format";

const RESULT_TONE: Record<string, "green" | "red" | "amber"> = { SUCCESS: "green", FAILURE: "red", DENIED: "red", BLOCKED: "amber" };

export default function Audit() {
  const toast = useToast();
  const [f, setF] = useState({ q: "", action: "", result: "", date_from: "", date_to: "" });
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<AuditRow | null>(null);
  const [chain, setChain] = useState<{ valid: boolean; checked: number; first_invalid_id: number | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const params = { ...f, date_from: f.date_from ? new Date(f.date_from).toISOString() : "", date_to: f.date_to ? new Date(f.date_to + "T23:59:59").toISOString() : "" };
  const { data, error, loading, reload } = useAsync(() => api.get<Page<AuditRow>>(`/api/v1/audit${qs({ ...params, page, page_size: 15 })}`), [f, page]);
  const set = (k: keyof typeof f, v: string) => { setF({ ...f, [k]: v }); setPage(1); };

  async function verify() { setBusy(true); try { setChain(await api.get("/api/v1/audit/verify")); reload(); } catch (e) { toast((e as Error).message, false); } finally { setBusy(false); } }
  async function exportCsv() {
    try {
      const blob = await api.blob(`/api/v1/audit/export${qs(params)}`);
      const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "audit_report.csv"; a.click(); URL.revokeObjectURL(a.href);
    } catch (e) { toast((e as Error).message, false); }
  }

  return (
    <>
      <PageHeader title="Audit trail" subtitle="Append-only, hash-chained record of every action. Personal data is never stored here."
        actions={<><Button variant="secondary" onClick={verify} loading={busy}><ShieldCheck className="h-4 w-4" />Verify integrity</Button><Button variant="secondary" onClick={exportCsv}><Download className="h-4 w-4" />Export CSV</Button></>} />
      {chain && <Card className={`mb-5 flex items-center gap-3 p-4 ${chain.valid ? "border-emerald-400/40" : "border-red-400/60"}`}>{chain.valid ? <ShieldCheck className="h-6 w-6 text-emerald-500" /> : <ShieldX className="h-6 w-6 text-red-500" />}
        <div className="text-sm">{chain.valid ? <>Chain intact. <b>{chain.checked}</b> records verified, none altered or removed.</> : <b className="text-red-600">Tampering detected at record #{chain.first_invalid_id}.</b>}</div></Card>}
      <Card>
        <div className="grid gap-3 border-b border-slate-100 p-4 sm:grid-cols-2 lg:grid-cols-5 dark:border-white/10">
          <Input placeholder="Search user, action, application" value={f.q} onChange={(e) => set("q", e.target.value)} aria-label="Search" />
          <Input placeholder="Exact action, e.g. LOGIN" value={f.action} onChange={(e) => set("action", e.target.value.toUpperCase())} aria-label="Action" />
          <Select value={f.result} onChange={(e) => set("result", e.target.value)} aria-label="Result"><option value="">All results</option>{["SUCCESS", "FAILURE", "DENIED", "BLOCKED"].map((r) => <option key={r}>{r}</option>)}</Select>
          <Input type="date" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} aria-label="From date" />
          <Input type="date" value={f.date_to} onChange={(e) => set("date_to", e.target.value)} aria-label="To date" /></div>
        {error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <TableSkeleton rows={8} /> : !data || data.items.length === 0 ? <Empty title="No audit events match" /> : (
          <div className="overflow-x-auto"><table className="w-full"><thead className="border-b border-slate-100 dark:border-white/10"><tr><th className="th">#</th><th className="th">Time</th><th className="th">User</th><th className="th">Action</th><th className="th">Application</th><th className="th">Result</th></tr></thead>
            <tbody className="divide-y divide-slate-100 dark:divide-white/5">{data.items.map((r) => (
              <tr key={r.id} onClick={() => setSel(r)} className="cursor-pointer hover:bg-slate-50 dark:hover:bg-white/5"><td className="td font-mono text-xs text-slate-400">{r.id}</td><td className="td whitespace-nowrap">{fmtDateTime(r.timestamp)}</td>
                <td className="td"><b>{r.username}</b> <span className="text-xs text-slate-400">{r.user_role}</span></td><td className="td font-mono text-xs">{r.action}</td><td className="td font-mono text-xs">{r.application_id ?? "—"}</td><td className="td"><Badge tone={RESULT_TONE[r.result] ?? "slate"}>{r.result}</Badge></td></tr>))}</tbody></table></div>)}
        {data && data.total > 0 && <Pager page={page} total={data.total} size={15} onPage={setPage} />}
      </Card>
      <Modal open={!!sel} onClose={() => setSel(null)} title={`Audit event #${sel?.id}`} wide>
        {sel && <dl className="space-y-3 text-sm">{[["Time", fmtDateTime(sel.timestamp)], ["User", `${sel.username} (${sel.user_role})`], ["Action", sel.action], ["Application", sel.application_id ?? "—"], ["Result", sel.result], ["IP address", sel.ip_address ?? "—"]].map(([k, v]) => <div key={k} className="flex justify-between gap-4"><dt className="text-slate-500">{k}</dt><dd className="font-medium">{v}</dd></div>)}
          <div><dt className="mb-1 text-slate-500">Details</dt><pre className="overflow-x-auto rounded-xl bg-slate-100 p-3 text-xs dark:bg-white/5">{JSON.stringify(sel.details, null, 2)}</pre></div>
          <div><dt className="mb-1 text-slate-500">Entry hash (SHA-256 chain)</dt><code className="block break-all rounded-xl bg-slate-100 p-3 text-xs dark:bg-white/5">{sel.entry_hash}</code></div></dl>}
      </Modal>
    </>
  );
}
