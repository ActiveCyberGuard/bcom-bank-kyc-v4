import { CheckCircle2, Printer } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Logo } from "../components/Logo";
import { Badge, Button, Card, ErrorState, Skeleton } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import { fmtDateTime, label } from "../utils/format";

interface Acct { account_number: string; account_type: string; opened_at: string; application_ref: string; holder: string; notice: string }

export default function AccountSuccess() {
  const { ref = "" } = useParams();
  const { data, error, reload } = useAsync(() => api.get<Acct>(`/api/v1/applications/${ref}/account`), [ref]);
  if (error) return <Card><ErrorState message={error} onRetry={reload} /></Card>;
  if (!data) return <Skeleton className="mx-auto h-96 max-w-2xl" />;
  const n = data.account_number;
  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-6 flex flex-col items-center text-center"><div className="mb-3 rounded-full bg-emerald-100 p-3 dark:bg-emerald-500/15"><CheckCircle2 className="h-10 w-10 text-emerald-500" /></div>
        <h1 className="text-2xl font-bold">Account opened successfully</h1><p className="mt-1 text-sm text-slate-500">Maker-checker approval completed for {data.application_ref}</p></div>
      <Card className="overflow-hidden"><div className="relative bg-gradient-to-br from-royal-600 via-navy-800 to-navy-950 p-7 text-white">
        <div className="absolute -right-10 -top-10 h-40 w-40 rounded-full bg-accent-400/20 blur-2xl" />
        <div className="relative flex items-start justify-between"><Logo light /><Badge tone="amber">DEMO / NON-PRODUCTION</Badge></div>
        <div className="relative mt-10 text-xs uppercase tracking-widest text-slate-300">Account number</div>
        <div className="relative mt-1 font-mono text-3xl font-semibold tracking-[.12em]">{n.slice(0, 4)} {n.slice(4, 8)} {n.slice(8)}</div>
        <div className="relative mt-6 flex justify-between text-sm"><div><div className="text-xs text-slate-300">Account holder</div><div className="font-semibold">{data.holder}</div></div><div className="text-right"><div className="text-xs text-slate-300">Type</div><div className="font-semibold">{label(data.account_type)}</div></div></div></div>
      <div className="space-y-2 p-6 text-sm"><div className="flex justify-between"><span className="text-slate-500">Opened</span><b>{fmtDateTime(data.opened_at)}</b></div>
        <div className="flex justify-between"><span className="text-slate-500">Application</span><b className="font-mono">{data.application_ref}</b></div>
        <p className="mt-4 rounded-xl bg-amber-50 p-3 text-xs text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">{data.notice}</p></div></Card>
      <div className="mt-6 flex justify-center gap-3"><Button variant="secondary" onClick={() => window.print()}><Printer className="h-4 w-4" />Print confirmation</Button><Link to={`/applications/${ref}`}><Button>View application</Button></Link></div>
    </div>
  );
}
