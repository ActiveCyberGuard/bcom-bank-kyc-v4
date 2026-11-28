import { ArrowRight, Eye, EyeOff, FileText, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useToast } from "../components/Toast";
import { OcrBanner } from "../components/OcrBanner";
import { Badge, Button, Card, CheckBadge, ErrorState, Field, Modal, PageHeader, RiskBadge, Skeleton, StatusBadge, Textarea, cn } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import type { AppDetail, OcrResult } from "../types";
import { bdt, bytes, fmtDateTime, label } from "../utils/format";

const TABS = ["Profile", "Screening", "Risk", "Documents", "History"] as const;
const DOC_LABEL: Record<string, string> = { nid_copy: "National ID copy", photo: "Applicant photograph", address_proof: "Address proof" };

function KV({ k, v }: { k: string; v?: string | number | null }) {
  return <div><dt className="label !mb-0.5">{k}</dt><dd className="text-sm font-medium text-navy-900 dark:text-slate-100">{v === undefined || v === null || v === "" ? "—" : v}</dd></div>;
}

function DocViewer({ refId, doc }: { refId: string; doc: AppDetail["documents"][number] }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let u: string | null = null;
    api.blob(`/api/v1/applications/${refId}/documents/${doc.id}`).then((b) => { u = URL.createObjectURL(b); setUrl(u); }).catch(() => setUrl(null));
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [refId, doc.id]);
  return (
    <Card className="overflow-hidden"><div className="flex h-40 items-center justify-center bg-slate-100 dark:bg-white/5">
      {!url ? <Skeleton className="h-full w-full" /> : doc.content_type.startsWith("image/") ? <img src={url} alt={doc.name} className="max-h-full max-w-full object-contain" /> : <a href={url} target="_blank" rel="noreferrer" className="flex flex-col items-center gap-2 text-royal-600"><FileText className="h-9 w-9" /><span className="text-sm font-semibold">Open PDF</span></a>}</div>
      <div className="p-3 text-sm"><div className="font-semibold">{DOC_LABEL[doc.doc_type]}</div><div className="truncate text-xs text-slate-400">{doc.name} · {bytes(doc.size)}</div></div></Card>
  );
}

function DocCheck({ refId }: { refId: string }) {
  const { data } = useAsync(() => api.get<OcrResult>(`/api/v1/applications/${refId}/document-check`), [refId]);
  return data ? <OcrBanner ocr={data} reviewer /> : null;
}

export default function ApplicationDetail() {
  const { ref = "" } = useParams();
  const { user } = useAuth();
  const nav = useNavigate();
  const toast = useToast();
  const [reveal, setReveal] = useState(false);
  const [tab, setTab] = useState<(typeof TABS)[number]>("Profile");
  const [modal, setModal] = useState<null | "approve" | "reject" | "escalate">(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const { data: a, error, loading, reload } = useAsync(() => api.get<AppDetail>(`/api/v1/applications/${ref}?reveal=${reveal}`), [ref, reveal]);

  const canReveal = !!a && (user!.role === "reviewer" || user!.role === "compliance" || a.history[0]?.by === user!.username);
  const canDecide = !!a && ((a.status === "PENDING_REVIEW" && user!.role === "reviewer") || (a.status === "PENDING_COMPLIANCE" && user!.role === "compliance"));

  async function decide() {
    if (!modal) return;
    setBusy(true);
    try {
      await api.post(`/api/v1/applications/${ref}/decision`, { action: modal, reason });
      toast(modal === "approve" ? "Application approved. Demo account opened." : modal === "reject" ? "Application rejected." : "Escalated to Compliance.");
      setModal(null); setReason("");
      if (modal === "approve") nav(`/applications/${ref}/account`); else reload();
    } catch (e) { toast((e as Error).message, false); } finally { setBusy(false); }
  }

  if (error) return <Card><ErrorState message={error} onRetry={reload} /></Card>;
  if (!a) return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-64" /></div>;

  return (
    <>
      <PageHeader title={a.full_name ?? "Untitled application"} subtitle={`${a.ref} · created ${fmtDateTime(a.created_at)}`}
        actions={<>
          {canReveal && <Button variant="secondary" onClick={() => setReveal((r) => !r)} loading={loading}>{reveal ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}{reveal ? "Mask personal data" : "Reveal personal data"}</Button>}
          {a.account && <Link to={`/applications/${ref}/account`}><Button variant="success"><ShieldCheck className="h-4 w-4" />Account confirmation</Button></Link>}
        </>} />
      <div className="mb-6 flex flex-wrap items-center gap-3"><StatusBadge status={a.status} /><RiskBadge level={a.risk_level} critical={a.risk_critical} />
        {a.risk_score != null && <span className="text-sm text-slate-500">Risk score <b>{a.risk_score}</b>/100</span>}{a.revealed && <Badge tone="amber">Personal data unmasked (audited)</Badge>}</div>

      {canDecide && (
        <Card className="mb-6 border-royal-500/30 bg-gradient-to-r from-royal-50 to-white p-5 dark:from-royal-900/30 dark:to-navy-900/60">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div><h3 className="font-semibold">{a.status === "PENDING_COMPLIANCE" ? "Compliance decision required" : "Review decision required"}</h3>
              <p className="mt-1 text-sm text-slate-500">Recommended: <b>{a.recommended_path}</b></p></div>
            <div className="flex flex-wrap gap-2">
              {a.status === "PENDING_REVIEW" && <Button variant="secondary" onClick={() => setModal("escalate")}>Escalate</Button>}
              <Button variant="danger" onClick={() => setModal("reject")}>Reject</Button><Button variant="success" onClick={() => setModal("approve")}>Approve</Button></div></div></Card>)}
      {a.status === "REJECTED" && a.decision_reason && <Card className="mb-6 border-red-500/30 bg-red-50 p-4 text-sm dark:bg-red-500/10"><b>Rejected:</b> {a.decision_reason}</Card>}

      <div className="mb-4 flex gap-1 overflow-x-auto rounded-2xl bg-slate-100 p-1 dark:bg-white/5" role="tablist">
        {TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={cn("whitespace-nowrap rounded-xl px-4 py-2 text-sm font-semibold transition", tab === t ? "bg-white text-royal-700 shadow dark:bg-royal-600 dark:text-white" : "text-slate-500")}>{t}</button>)}</div>

      {tab === "Profile" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="p-5"><h3 className="mb-4 font-semibold">Personal information</h3><dl className="grid grid-cols-2 gap-4">
            <KV k="Full name" v={a.full_name} /><KV k="Date of birth" v={a.date_of_birth} /><KV k="Gender" v={label(a.gender)} /><KV k="Nationality" v={a.nationality} />
            <KV k="National ID" v={a.national_id} /><KV k="Email" v={a.email} /><KV k="Phone" v={a.phone} /></dl></Card>
          <Card className="p-5"><h3 className="mb-4 font-semibold">Address</h3><dl className="grid grid-cols-2 gap-4">
            <div className="col-span-2"><KV k="Present address" v={a.present_address} /></div><div className="col-span-2"><KV k="Permanent address" v={a.permanent_address} /></div>
            <KV k="District" v={a.district} /><KV k="Postal code" v={a.postal_code} /></dl></Card>
          <Card className="p-5"><h3 className="mb-4 font-semibold">Account &amp; financial</h3><dl className="grid grid-cols-2 gap-4">
            <KV k="Account type" v={label(a.account_type)} /><KV k="Occupation" v={a.occupation} /><KV k="Source of funds" v={label(a.source_of_funds)} />
            <KV k="Monthly income" v={bdt(a.monthly_income)} /><KV k="Employer" v={a.employer} /></dl></Card>
          <Card className="p-5"><h3 className="mb-4 font-semibold">Nominee</h3><dl className="grid grid-cols-2 gap-4"><KV k="Name" v={a.nominee_name} /><KV k="Relationship" v={a.nominee_relationship} /><KV k="Contact" v={a.nominee_contact} /></dl></Card>
        </div>)}

      {tab === "Screening" && (!a.screening ? <Card className="p-8 text-center text-sm text-slate-400">Screening runs automatically when the application is submitted.</Card> : (
        <Card><div className="flex items-center justify-between border-b border-slate-100 p-5 dark:border-white/10"><h3 className="font-semibold">Screening results</h3><CheckBadge status={a.screening.overall} /></div>
          <ul className="divide-y divide-slate-100 dark:divide-white/10">{a.screening.checks.map((c) => (
            <li key={c.check} className="flex flex-wrap items-start justify-between gap-3 p-5"><div><div className="font-semibold text-navy-900 dark:text-white">{c.label}</div><p className="mt-0.5 text-sm text-slate-500">{c.detail}</p></div><CheckBadge status={c.status} /></li>))}</ul></Card>))}

      {tab === "Risk" && (!a.risk_level ? <Card className="p-8 text-center text-sm text-slate-400">No risk assessment yet.</Card> : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="p-6 text-center"><div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Risk score</div>
            <div className={cn("my-3 text-6xl font-bold", a.risk_level === "high" ? "text-red-500" : a.risk_level === "medium" ? "text-amber-500" : "text-emerald-500")}>{a.risk_score}</div>
            <RiskBadge level={a.risk_level} critical={a.risk_critical} /><div className="mx-auto mt-5 h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-white/10"><div className={cn("h-full rounded-full", a.risk_level === "high" ? "bg-red-500" : a.risk_level === "medium" ? "bg-amber-500" : "bg-emerald-500")} style={{ width: `${Math.max(a.risk_score ?? 0, 4)}%` }} /></div></Card>
          <Card className="p-6 lg:col-span-2"><h3 className="mb-1 font-semibold">Risk factors</h3><p className="mb-4 text-sm text-slate-500">Recommended path: <b>{a.recommended_path}</b></p>
            {a.risk_factors?.length ? <ul className="space-y-3">{a.risk_factors.map((f) => (<li key={f.key} className="flex items-start justify-between gap-4 rounded-xl bg-slate-50 p-3.5 dark:bg-white/5"><div><div className="text-sm font-semibold">{f.label}</div><div className="text-xs text-slate-500">{f.explanation}</div></div><Badge tone="red">+{f.points}</Badge></li>))}</ul>
              : <p className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">No risk factors triggered. This is a normal verified application.</p>}</Card></div>))}

      {tab === "Documents" && (a.documents.length === 0 ? <Card className="p-8 text-center text-sm text-slate-400">No documents uploaded.</Card> : <><DocCheck refId={ref} /><div className="mt-5 grid gap-4 sm:grid-cols-3">{a.documents.map((d) => <DocViewer key={d.id} refId={ref} doc={d} />)}</div></>)}

      {tab === "History" && (
        <Card className="p-6"><ol className="relative space-y-6 border-l-2 border-slate-200 pl-6 dark:border-white/10">{a.history.map((h, i) => (
          <li key={i} className="relative"><span className="absolute -left-[33px] top-1 h-4 w-4 rounded-full border-4 border-white bg-royal-500 dark:border-navy-900" />
            <div className="flex flex-wrap items-center gap-2 text-sm">{h.from && <><StatusBadge status={h.from} /><ArrowRight className="h-3.5 w-3.5 text-slate-400" /></>}<StatusBadge status={h.to} /></div>
            <div className="mt-1 text-xs text-slate-500">{h.by} ({label(h.role)}) · {fmtDateTime(h.at)}</div>{h.reason && <p className="mt-1 text-sm">{h.reason}</p>}</li>))}</ol></Card>)}

      <Modal open={!!modal} onClose={() => setModal(null)} title={modal === "approve" ? "Approve application" : modal === "reject" ? "Reject application" : "Escalate to Compliance"}>
        <div className="space-y-4">
          {modal === "approve" && a.risk_critical && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">This is a critical-risk case. A written justification (10+ characters) is required.</p>}
          <Field label={modal === "approve" ? "Justification (optional unless critical)" : "Reason (required)"}><Textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></Field>
          <div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button>
            <Button variant={modal === "approve" ? "success" : modal === "reject" ? "danger" : "primary"} loading={busy} onClick={decide}>Confirm {modal}</Button></div></div>
      </Modal>
    </>
  );
}
