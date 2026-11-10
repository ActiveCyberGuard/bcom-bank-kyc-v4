import { useState } from "react";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, ErrorState, Input, PageHeader, TableSkeleton } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";

interface Rule { key: string; label: string; points: number; enabled: boolean; description: string }

export default function RiskRules() {
  const { user } = useAuth();
  const toast = useToast();
  const canEdit = user?.role === "admin";
  const { data, error, loading, reload } = useAsync(() => api.get<Rule[]>("/api/v1/risk-rules"), []);
  const [edits, setEdits] = useState<Record<string, number>>({});

  async function save(key: string, body: { points?: number; enabled?: boolean }) {
    try { await api.put(`/api/v1/risk-rules/${key}`, body); toast("Rule updated and audited"); setEdits((e) => { const n = { ...e }; delete n[key]; return n; }); reload(); }
    catch (e) { toast((e as Error).message, false); }
  }

  return (
    <>
      <PageHeader title="Risk rule configuration" subtitle={canEdit ? "Changes apply to every application screened from now on." : "Read-only view. Only administrators can change rules."} />
      <Card>{error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <TableSkeleton /> : (
        <div className="overflow-x-auto"><table className="w-full"><thead className="border-b border-slate-100 dark:border-white/10"><tr><th className="th">Rule</th><th className="th">Description</th><th className="th">Points / threshold</th><th className="th">Enabled</th><th className="th" /></tr></thead>
          <tbody className="divide-y divide-slate-100 dark:divide-white/5">{data?.map((r) => {
            const isThreshold = r.key.startsWith("threshold_");
            const val = edits[r.key] ?? r.points;
            return (<tr key={r.key}><td className="td font-semibold text-navy-900 dark:text-white">{r.label}{isThreshold && <Badge tone="blue">threshold</Badge>}</td><td className="td text-slate-500">{r.description}</td>
              <td className="td"><Input type="number" min={0} max={100} className="w-24 !py-1.5" value={val} disabled={!canEdit} aria-label={`Points for ${r.label}`} onChange={(e) => setEdits({ ...edits, [r.key]: Number(e.target.value) })} /></td>
              <td className="td">{isThreshold ? <span className="text-xs text-slate-400">always on</span> : <input type="checkbox" className="h-4 w-4" checked={r.enabled} disabled={!canEdit} aria-label={`Enable ${r.label}`} onChange={(e) => save(r.key, { enabled: e.target.checked })} />}</td>
              <td className="td text-right">{canEdit && edits[r.key] !== undefined && edits[r.key] !== r.points && <Button small onClick={() => save(r.key, { points: edits[r.key] })}>Save</Button>}</td></tr>);
          })}</tbody></table></div>)}</Card>
    </>
  );
}
