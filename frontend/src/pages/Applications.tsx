import { Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Button, Card, Empty, ErrorState, Input, PageHeader, Pager, RiskBadge, Select, StatusBadge, TableSkeleton } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import { api, qs } from "../services/api";
import type { AppRow, Page, Status } from "../types";
import { fmtDate, label } from "../utils/format";

const STATUSES: Status[] = ["DRAFT", "PENDING_REVIEW", "PENDING_COMPLIANCE", "APPROVED", "REJECTED"];

/** Applicant management table. `fixedStatus` turns it into a work queue (Approval / Compliance centers). */
export default function Applications({ fixedStatus, title, subtitle }: { fixedStatus?: Status; title?: string; subtitle?: string }) {
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [risk, setRisk] = useState("");
  const [page, setPage] = useState(1);
  const size = 10;
  const { data, error, loading, reload } = useAsync(
    () => api.get<Page<AppRow>>(`/api/v1/applications${qs({ q, status: fixedStatus ?? status, risk_level: risk, page, page_size: size })}`),
    [q, status, risk, page, fixedStatus],
  );

  return (
    <>
      <PageHeader title={title ?? "Applications"} subtitle={subtitle ?? "Search, filter and open any application you are allowed to see."}
        actions={user?.role === "officer" && !fixedStatus ? <Link to="/applications/new"><Button>New application</Button></Link> : undefined} />
      <Card>
        <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4 dark:border-white/10">
          <div className="relative min-w-[200px] flex-1"><Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <Input className="pl-9" placeholder="Search by reference or district" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} aria-label="Search" /></div>
          {!fixedStatus && <Select className="w-48" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Status filter"><option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</Select>}
          <Select className="w-40" value={risk} onChange={(e) => { setRisk(e.target.value); setPage(1); }} aria-label="Risk filter"><option value="">All risk levels</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></Select>
        </div>
        {error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <TableSkeleton /> : data && data.items.length === 0 ? (
          <Empty title="No applications found" hint="Try different filters, or nothing is waiting in this queue." />
        ) : (
          <div className="overflow-x-auto"><table className="w-full">
            <thead className="border-b border-slate-100 dark:border-white/10"><tr><th className="th">Reference</th><th className="th">Applicant</th><th className="th">National ID</th><th className="th">Account</th><th className="th">Risk</th><th className="th">Status</th><th className="th">Created</th><th className="th" /></tr></thead>
            <tbody className="divide-y divide-slate-100 dark:divide-white/5">{data?.items.map((a) => (
              <tr key={a.id} className="hover:bg-slate-50/70 dark:hover:bg-white/5">
                <td className="td font-mono text-xs">{a.ref}</td><td className="td font-semibold text-navy-900 dark:text-white">{a.full_name ?? "—"}</td>
                <td className="td font-mono text-xs">{a.national_id ?? "—"}</td><td className="td">{label(a.account_type)}</td>
                <td className="td"><RiskBadge level={a.risk_level} critical={a.risk_critical} />{a.risk_score != null && <span className="ml-2 text-xs text-slate-400">{a.risk_score}</span>}</td>
                <td className="td"><StatusBadge status={a.status} /></td><td className="td text-slate-500">{fmtDate(a.created_at)}</td>
                <td className="td text-right"><Link to={a.status === "DRAFT" && user?.role === "officer" ? `/applications/${a.ref}/edit` : `/applications/${a.ref}`}><Button variant="secondary" small>{a.status === "DRAFT" ? "Continue" : fixedStatus ? "Review" : "Open"}</Button></Link></td></tr>))}</tbody>
          </table></div>)}
        {data && data.total > 0 && <Pager page={page} total={data.total} size={size} onPage={setPage} />}
      </Card>
    </>
  );
}
