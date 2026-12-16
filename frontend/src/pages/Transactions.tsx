import { zodResolver } from "@hookform/resolvers/zod";
import { AlertTriangle, ArrowLeftRight, Ban, CheckCircle2, Search } from "lucide-react";
import { Fragment, useState } from "react";
import { useForm } from "react-hook-form";
import { useSearchParams } from "react-router-dom";
import { z } from "zod";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, Empty, ErrorState, Field, Input, PageHeader, Pager, Select, TableSkeleton, cn } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import { ApiError, api, qs } from "../services/api";
import type { AccountSummary, Page, TxItem } from "../types";
import { fmtDateTime, label, taka } from "../utils/format";

const ACCOUNT = /^\d{12}$/;
const schema = z.object({
  tx_type: z.enum(["transfer", "withdrawal", "deposit"]),
  from_account: z.string().regex(ACCOUNT, "Account numbers have 12 digits"),
  to_account: z.string().optional(),
  amount: z.string().regex(/^[1-9]\d{0,9}$/, "Enter a whole amount in taka").refine((v) => Number(v) <= 1_000_000_000, "Maximum is ৳ 100 crore"),
  note: z.string().max(140, "At most 140 characters").optional(),
}).superRefine((v, ctx) => {
  if (v.tx_type !== "transfer") return;
  if (!ACCOUNT.test(v.to_account ?? "")) ctx.addIssue({ code: "custom", path: ["to_account"], message: "Enter the 12-digit destination account" });
  else if (v.to_account === v.from_account) ctx.addIssue({ code: "custom", path: ["to_account"], message: "Destination must differ from the source" });
});
type Values = z.infer<typeof schema>;
type Outcome = { ok: boolean; text: string; reference?: string };

function AccountLookup({ number, found, onFound }: { number: string; found: AccountSummary | null; onFound: (a: AccountSummary | null) => void }) {
  const toast = useToast();
  const find = async () => {
    if (!ACCOUNT.test(number)) return toast("Enter a 12-digit account number first", false);
    try { onFound(await api.get<AccountSummary>(`/api/v1/transactions/account/${number}`)); } catch (e) { onFound(null); toast((e as Error).message, false); }
  };
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
      <Button type="button" variant="secondary" small onClick={find}><Search className="h-3.5 w-3.5" />Look up</Button>
      {found && <span className="text-slate-500">{found.holder} · {label(found.account_type)} · balance <b className="text-navy-900 dark:text-white">{taka(found.balance)}</b></span>}
    </div>
  );
}

export default function Transactions() {
  const { user } = useAuth();
  const toast = useToast();
  const isOfficer = user?.role === "officer";
  const [params, setParams] = useSearchParams();
  const [page, setPage] = useState(1);
  const status = params.get("status") ?? "", txType = params.get("tx_type") ?? "";
  const setParam = (k: string, v: string) => { const p = new URLSearchParams(params); if (v) p.set(k, v); else p.delete(k); setParams(p, { replace: true }); setPage(1); };
  const cfg = useAsync(() => api.get<{ high_value_threshold: number }>("/api/v1/transactions/config"), []);
  const list = useAsync(() => api.get<Page<TxItem>>(`/api/v1/transactions${qs({ status, tx_type: txType, page, page_size: 10 })}`), [status, txType, page]);
  const { register, handleSubmit, reset, watch, formState: { errors, isSubmitting } } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { tx_type: "transfer" } });
  const [from, setFrom] = useState<AccountSummary | null>(null);
  const [to, setTo] = useState<AccountSummary | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  const type = watch("tx_type"), amount = Number(watch("amount") || 0);
  const threshold = cfg.data?.high_value_threshold ?? 5_000_000;
  const screened = type !== "deposit" && amount >= threshold;

  const submit = handleSubmit(async (v) => {
    setOutcome(null);
    try {
      const r = await api.post<{ reference: string; screened: boolean }>("/api/v1/transactions", {
        tx_type: v.tx_type, from_account: v.from_account, to_account: v.tx_type === "transfer" ? v.to_account : undefined,
        amount: Number(v.amount), note: v.note || undefined,
      });
      setOutcome({ ok: true, reference: r.reference, text: r.screened ? "Completed. The account holder passed the sanctions and PEP screening." : "Completed." });
      reset({ tx_type: v.tx_type }); setFrom(null); setTo(null);
    } catch (e) {
      const err = e as ApiError;
      setOutcome({ ok: false, text: err.message });
      if (err.status !== 403) toast(err.message, false);
    }
    list.reload();
  });

  return (
    <>
      <PageHeader title="Transactions" subtitle={isOfficer ? "Deposit, withdraw or transfer on a customer account. Large amounts are screened first." : "Read-only view for review. Only officers operate accounts."} />

      {isOfficer && (
        <Card className="mb-6 p-6">
          <form onSubmit={submit} noValidate className="space-y-5">
            <div className="grid gap-5 sm:grid-cols-3">
              <Field label="Operation"><Select {...register("tx_type")}><option value="transfer">Transfer to another account</option><option value="withdrawal">Withdrawal</option><option value="deposit">Deposit</option></Select></Field>
              <div className="sm:col-span-2"><Field label={type === "deposit" ? "Account to credit" : "From account"} error={errors.from_account?.message} hint="12-digit demo account number">
                <Input inputMode="numeric" maxLength={12} {...register("from_account", { onChange: () => setFrom(null) })} /></Field>
                <AccountLookup number={watch("from_account") ?? ""} found={from} onFound={setFrom} /></div>
            </div>
            {type === "transfer" && (
              <div className="sm:w-2/3"><Field label="To account" error={errors.to_account?.message}><Input inputMode="numeric" maxLength={12} {...register("to_account", { onChange: () => setTo(null) })} /></Field>
                <AccountLookup number={watch("to_account") ?? ""} found={to} onFound={setTo} /></div>)}
            <div className="grid gap-5 sm:grid-cols-3">
              <Field label="Amount (BDT)" error={errors.amount?.message} hint={amount > 0 ? taka(amount) : "Whole taka"}><Input inputMode="numeric" {...register("amount")} /></Field>
              <div className="sm:col-span-2"><Field label="Note (optional)" error={errors.note?.message}><Input maxLength={140} {...register("note")} /></Field></div>
            </div>
            {screened && (
              <div role="status" className="flex items-start gap-3 rounded-2xl border border-amber-400/50 bg-amber-50 p-4 text-sm text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
                <div><b>High-value operation ({taka(threshold)} or more).</b> The account holder is screened against the sanctions and PEP lists first. If the holder is listed, the operation is blocked and nothing moves.</div></div>)}
            <div className="flex justify-end"><Button type="submit" loading={isSubmitting}><ArrowLeftRight className="h-4 w-4" />Submit {label(type).toLowerCase()}</Button></div>
          </form>
          {outcome && (
            <div role="status" className={cn("mt-5 flex items-start gap-3 rounded-2xl border p-4 text-sm", outcome.ok ? "border-emerald-400/40 bg-emerald-50 text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-200" : "border-red-400/50 bg-red-50 text-red-800 dark:bg-red-500/10 dark:text-red-200")}>
              {outcome.ok ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" /> : <Ban className="mt-0.5 h-5 w-5 shrink-0" />}
              <div><div className="font-semibold">{outcome.ok ? "Transaction completed" : "Operation not allowed"}</div><p className="mt-0.5">{outcome.text}{outcome.reference && <> Reference <span className="font-mono">{outcome.reference}</span>.</>}</p></div></div>)}
        </Card>)}

      <Card>
        <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4 dark:border-white/10">
          <Select className="w-44" value={status} onChange={(e) => setParam("status", e.target.value)} aria-label="Status filter"><option value="">All statuses</option><option value="COMPLETED">Completed</option><option value="BLOCKED">Blocked</option></Select>
          <Select className="w-44" value={txType} onChange={(e) => setParam("tx_type", e.target.value)} aria-label="Type filter"><option value="">All operations</option><option value="transfer">Transfer</option><option value="withdrawal">Withdrawal</option><option value="deposit">Deposit</option></Select>
        </div>
        {list.error ? <ErrorState message={list.error} onRetry={list.reload} /> : list.loading && !list.data ? <TableSkeleton /> : !list.data || list.data.items.length === 0 ? (
          <Empty title="No transactions" hint={status === "BLOCKED" ? "Nothing has been blocked." : "Operations you perform will appear here."} />
        ) : (
          <div className="overflow-x-auto"><table className="w-full">
            <thead className="border-b border-slate-100 dark:border-white/10"><tr><th className="th">Reference</th><th className="th">Operation</th><th className="th">From</th><th className="th">To</th><th className="th text-right">Amount</th><th className="th">Status</th><th className="th">By</th><th className="th">Time</th></tr></thead>
            <tbody className="divide-y divide-slate-100 dark:divide-white/5">{list.data.items.map((t) => (
              <Fragment key={t.reference}>
                <tr className={cn(t.status === "BLOCKED" && "bg-red-50/50 dark:bg-red-500/5")}>
                  <td className="td font-mono text-xs">{t.reference}</td><td className="td">{label(t.tx_type)}</td>
                  <td className="td font-mono text-xs">{t.from_account ?? "—"}</td><td className="td font-mono text-xs">{t.to_account ?? "—"}</td>
                  <td className="td text-right font-semibold">{taka(t.amount)}</td>
                  <td className="td"><Badge tone={t.status === "BLOCKED" ? "red" : "green"}>{label(t.status)}</Badge>{t.screening?.checked && <span className="ml-2 text-[11px] text-slate-400">screened</span>}</td>
                  <td className="td text-slate-500">{t.by}</td><td className="td whitespace-nowrap text-slate-500">{fmtDateTime(t.created_at)}</td></tr>
                {t.block_reason && <tr className="bg-red-50/50 dark:bg-red-500/5"><td colSpan={8} className="px-4 pb-3 text-xs text-red-700 dark:text-red-300">{t.block_reason}</td></tr>}
              </Fragment>))}</tbody></table></div>)}
        {list.data && list.data.total > 0 && <Pager page={page} total={list.data.total} size={10} onPage={setPage} />}
      </Card>
    </>
  );
}
