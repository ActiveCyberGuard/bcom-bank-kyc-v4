import { CheckCircle2, CircleDashed, ExternalLink, Loader2, MinusCircle, PlugZap, XCircle } from "lucide-react";
import { useEffect } from "react";
import { Badge, Card, ErrorState, PageHeader, Skeleton, cn } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { fmtDateTime } from "../utils/format";

type StageStatus = "success" | "failed" | "running" | "queued" | "skipped" | "not_run" | "not_configured";
interface Stage { id: number; name: string; description: string; status: StageStatus; jobs: { name: string; state: string }[] }
interface Pipeline { configured: boolean; error: string | null; stages: Stage[]; run: null | { number: number; branch: string; sha: string; event: string; status: string; url: string; started_at: string } }

const LOOK: Record<StageStatus, { icon: typeof CheckCircle2; ring: string; text: string; label: string; spin?: boolean }> = {
  success: { icon: CheckCircle2, ring: "border-emerald-400/50 bg-emerald-50 dark:bg-emerald-500/10", text: "text-emerald-600 dark:text-emerald-300", label: "Passed" },
  failed: { icon: XCircle, ring: "border-red-400/60 bg-red-50 dark:bg-red-500/10", text: "text-red-600 dark:text-red-300", label: "Failed, blocks deploy" },
  running: { icon: Loader2, ring: "border-royal-400/60 bg-royal-50 dark:bg-royal-500/10", text: "text-royal-600 dark:text-royal-300", label: "Running", spin: true },
  queued: { icon: Loader2, ring: "border-royal-300/50 bg-royal-50 dark:bg-royal-500/10", text: "text-royal-600", label: "Queued", spin: true },
  skipped: { icon: MinusCircle, ring: "border-slate-300 bg-slate-50 dark:border-white/15 dark:bg-white/5", text: "text-slate-500", label: "Standby / skipped" },
  not_run: { icon: CircleDashed, ring: "border-dashed border-slate-300 dark:border-white/15", text: "text-slate-400", label: "Not run" },
  not_configured: { icon: PlugZap, ring: "border-dashed border-slate-300 dark:border-white/15", text: "text-slate-400", label: "Not connected" },
};

export default function Pipeline() {
  const { data, error, loading, reload } = useAsync(() => api.get<Pipeline>("/api/v1/system/pipeline"), []);
  const active = data?.stages.some((s) => s.status === "running" || s.status === "queued");
  useEffect(() => { if (!data?.configured) return; const t = setInterval(reload, active ? 10000 : 60000); return () => clearInterval(t); }, [data?.configured, active, reload]);

  if (error) return <Card><ErrorState message={error} onRetry={reload} /></Card>;
  if (loading && !data) return <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-28" />)}</div>;
  if (!data) return null;
  const failed = data.stages.find((s) => s.status === "failed");

  return (
    <>
      <PageHeader title="DevSecOps pipeline" subtitle="Live status of the latest pipeline run, read from GitHub Actions." />
      {!data.configured && (
        <Card className="mb-6 border-amber-400/40 bg-amber-50 p-5 text-sm dark:bg-amber-500/10">
          <b>Not connected yet.</b> Set <code className="rounded bg-white/60 px-1.5 py-0.5 dark:bg-white/10">GITHUB_REPOSITORY=owner/repo</code> (and <code className="rounded bg-white/60 px-1.5 py-0.5 dark:bg-white/10">GITHUB_TOKEN</code> for a private repository) in the backend environment, then restart. The 11 stages below are the pipeline definition.
          {data.error && <p className="mt-2 text-red-600">{data.error}</p>}
        </Card>
      )}
      {data.configured && data.error && <Card className="mb-6 p-4 text-sm text-red-600">{data.error}</Card>}
      {data.run && (
        <Card className={cn("mb-6 flex flex-wrap items-center justify-between gap-4 p-5", failed && "border-red-400/50")}>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <Badge tone={data.run.status === "success" ? "green" : data.run.status === "failed" ? "red" : "blue"}>Run #{data.run.number} · {data.run.status}</Badge>
            <span>branch <b>{data.run.branch}</b></span><span>commit <code>{data.run.sha}</code></span><span className="text-slate-400">{data.run.event} · {fmtDateTime(data.run.started_at)}</span>
          </div>
          <a href={data.run.url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1.5 text-sm font-semibold text-royal-600">Open in GitHub <ExternalLink className="h-4 w-4" /></a>
        </Card>
      )}
      {failed && <Card className="mb-6 border-red-400/50 bg-red-50 p-4 text-sm font-medium text-red-700 dark:bg-red-500/10 dark:text-red-300">Stage S{failed.id} ({failed.name}) failed. Deployment is blocked until it passes.</Card>}

      <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {data.stages.map((s) => {
          const l = LOOK[s.status]; const Icon = l.icon;
          return (
            <li key={s.id}><Card className={cn("h-full border p-5", l.ring)}>
              <div className="flex items-start justify-between gap-3">
                <div><div className="text-xs font-bold uppercase tracking-wider text-slate-400">Stage {s.id}</div><h3 className="mt-0.5 font-semibold">{s.name}</h3></div>
                <Icon className={cn("h-6 w-6 shrink-0", l.text, l.spin && "animate-spin")} aria-hidden />
              </div>
              <p className="mt-2 text-sm text-slate-500">{s.description}</p>
              <div className={cn("mt-3 text-xs font-semibold", l.text)}>{l.label}</div>
              {s.jobs.length > 0 && <ul className="mt-2 space-y-0.5 text-xs text-slate-400">{s.jobs.slice(0, 4).map((j, i) => <li key={i} className="truncate">· {j.name}</li>)}</ul>}
            </Card></li>
          );
        })}
      </ol>
    </>
  );
}
