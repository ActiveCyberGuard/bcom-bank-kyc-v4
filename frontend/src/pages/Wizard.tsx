import { zodResolver } from "@hookform/resolvers/zod";
import { Check, FileUp, Loader2, Save, UploadCloud } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate, useParams } from "react-router-dom";
import { z } from "zod";
import { useToast } from "../components/Toast";
import { OcrBanner } from "../components/OcrBanner";
import { Badge, Button, Card, Field, Input, PageHeader, Select, Skeleton, cn } from "../components/ui";
import { api } from "../services/api";
import type { AppDetail, OcrResult } from "../types";
import { bytes } from "../utils/format";

const req = (m: string) => z.string().trim().min(2, m).max(250);
const schema = z.object({
  full_name: req("Enter the full legal name").max(120),
  date_of_birth: z.string().min(1, "Select the date of birth").refine((d) => new Date(d) < new Date(), "Date must be in the past"),
  gender: z.enum(["male", "female", "other"], { message: "Select a gender" }),
  nationality: req("Enter the nationality"),
  national_id: z.string().regex(/^(\d{10}|\d{13}|\d{17})$/, "National ID must be 10, 13 or 17 digits"),
  email: z.string().email("Enter a valid email address"),
  phone: z.string().regex(/^(\+8801|01)[3-9]\d{8}$/, "Use a Bangladesh mobile number, e.g. 01712345678"),
  present_address: req("Enter the present address"),
  permanent_address: req("Enter the permanent address"),
  district: req("Enter the district"),
  postal_code: z.string().regex(/^\d{4}$/, "Postal code must be 4 digits"),
  account_type: z.enum(["savings", "current", "student", "salary"], { message: "Select an account type" }),
  occupation: req("Enter the occupation"),
  source_of_funds: z.enum(["salary", "business", "remittance", "savings", "investment", "pension", "other_unverified"], { message: "Select the source of funds" }),
  monthly_income: z.string().regex(/^\d{1,9}$/, "Enter a whole number in BDT"),
  employer: z.string().max(120).optional(),
  nominee_name: req("Enter the nominee name").max(120),
  nominee_relationship: req("Enter the relationship"),
  nominee_contact: req("Enter the nominee contact"),
});
type Form = z.infer<typeof schema>;
type Key = keyof Form;

interface Def { name: Key; label: string; type?: "text" | "date" | "select" | "email" | "tel"; options?: [string, string][]; wide?: boolean; hint?: string }
const STEPS: { title: string; fields: Def[] }[] = [
  { title: "Personal", fields: [
    { name: "full_name", label: "Full name", wide: true }, { name: "date_of_birth", label: "Date of birth", type: "date" },
    { name: "gender", label: "Gender", type: "select", options: [["male", "Male"], ["female", "Female"], ["other", "Other"]] },
    { name: "nationality", label: "Nationality" }, { name: "national_id", label: "National ID number", hint: "10, 13 or 17 digits (synthetic)" },
    { name: "email", label: "Email", type: "email" }, { name: "phone", label: "Phone number", type: "tel", hint: "01XXXXXXXXX" }] },
  { title: "Address", fields: [
    { name: "present_address", label: "Present address", wide: true }, { name: "permanent_address", label: "Permanent address", wide: true },
    { name: "district", label: "District" }, { name: "postal_code", label: "Postal code" }] },
  { title: "Account", fields: [
    { name: "account_type", label: "Account type", type: "select", options: [["savings", "Savings"], ["current", "Current"], ["student", "Student"], ["salary", "Salary"]] },
    { name: "occupation", label: "Occupation" },
    { name: "source_of_funds", label: "Source of funds", type: "select", options: [["salary", "Salary"], ["business", "Business"], ["remittance", "Remittance"], ["savings", "Savings"], ["investment", "Investment"], ["pension", "Pension"], ["other_unverified", "Other (unverified)"]] },
    { name: "monthly_income", label: "Estimated monthly income (BDT)" }, { name: "employer", label: "Employer / business", wide: true }] },
  { title: "Nominee", fields: [{ name: "nominee_name", label: "Nominee name", wide: true }, { name: "nominee_relationship", label: "Relationship" }, { name: "nominee_contact", label: "Contact information" }] },
];
const DOCS = [
  { type: "nid_copy", label: "National ID copy (synthetic)", accept: ["image/png", "image/jpeg", "application/pdf"] },
  { type: "photo", label: "Applicant photograph", accept: ["image/png", "image/jpeg"] },
  { type: "address_proof", label: "Address verification document", accept: ["image/png", "image/jpeg", "application/pdf"] },
];
const NAMES = ["Personal", "Address", "Account", "Nominee", "Documents", "Review"];

function toPayload(v: Partial<Record<Key, string>>) {
  const out: Record<string, string | number> = {};
  (Object.keys(schema.shape) as Key[]).forEach((k) => {
    const val = v[k];
    if (val === undefined || val === "") return;
    if (!schema.shape[k].safeParse(val).success) return; // only send fields that already pass validation
    out[k] = k === "monthly_income" ? Number(val) : val;
  });
  return out;
}

function DropZone({ def, uploaded, onFile, busy }: { def: (typeof DOCS)[number]; uploaded?: { name: string; size: number; preview?: string }; onFile: (f: File) => void; busy: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const pick = (f?: File) => f && onFile(f);
  return (
    <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }}
      className={cn("relative rounded-2xl border-2 border-dashed p-5 text-center transition", over ? "border-royal-500 bg-royal-50 dark:bg-royal-500/10" : "border-slate-300 dark:border-white/15", uploaded && "border-emerald-400/60")}>
      <input ref={input} type="file" hidden accept={def.accept.join(",")} onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} aria-label={def.label} />
      <div className="mb-3 text-sm font-semibold">{def.label}</div>
      {uploaded?.preview ? <img src={uploaded.preview} alt="Preview" className="mx-auto mb-3 h-28 rounded-lg object-contain" /> : uploaded ? <FileUp className="mx-auto mb-3 h-10 w-10 text-emerald-500" /> : <UploadCloud className="mx-auto mb-3 h-10 w-10 text-slate-300" />}
      {uploaded ? <p className="mb-3 truncate text-xs text-slate-500">{uploaded.name} · {bytes(uploaded.size)}</p> : <p className="mb-3 text-xs text-slate-400">Drag &amp; drop, or browse. PNG, JPG{def.accept.includes("application/pdf") ? " or PDF" : ""}, max 5 MB</p>}
      <Button variant="secondary" small loading={busy} onClick={() => input.current?.click()}>{uploaded ? "Replace" : "Browse files"}</Button>
    </div>
  );
}

export default function Wizard() {
  const { ref: editRef } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const [step, setStep] = useState(0);
  const [ref, setRef] = useState<string | undefined>(editRef);
  const [loading, setLoading] = useState(!!editRef);
  const [saving, setSaving] = useState(false);
  const [upBusy, setUpBusy] = useState<string | null>(null);
  const [docs, setDocs] = useState<Record<string, { name: string; size: number; preview?: string }>>({});
  const [agree, setAgree] = useState(false);
  const [ocr, setOcr] = useState<OcrResult | null>(null);

  useEffect(() => {   // re-compare the NID copy with the (possibly edited) form values on the review step
    if (step !== 5 || !ref || !docs.nid_copy) return;
    api.get<OcrResult>(`/api/v1/applications/${ref}/document-check`).then(setOcr).catch(() => undefined);
  }, [step, ref, docs.nid_copy]);
  const { register, trigger, getValues, reset, formState: { errors } } = useForm<Form>({ resolver: zodResolver(schema), mode: "onTouched", defaultValues: { nationality: "Bangladeshi" } });

  useEffect(() => {
    if (!editRef) return;
    api.get<AppDetail>(`/api/v1/applications/${editRef}?reveal=true`).then((a) => {
      const v: Record<string, string> = {};
      (Object.keys(schema.shape) as Key[]).forEach((k) => { const x = (a as unknown as Record<string, unknown>)[k]; if (x != null) v[k] = String(x); });
      reset(v as Partial<Form> as Form);
      setDocs(Object.fromEntries(a.documents.map((d) => [d.doc_type, { name: d.name, size: d.size }])));
    }).catch((e: Error) => toast(e.message, false)).finally(() => setLoading(false));
  }, [editRef, reset, toast]);

  async function saveDraft(silent = false): Promise<string | undefined> {
    setSaving(true);
    try {
      const payload = toPayload(getValues());
      const r = ref ? await api.put<AppDetail>(`/api/v1/applications/${ref}`, payload) : await api.post<AppDetail>("/api/v1/applications", payload);
      setRef(r.ref);
      if (!silent) toast("Draft saved");
      return r.ref;
    } catch (e) { toast((e as Error).message, false); return undefined; } finally { setSaving(false); }
  }

  async function next() {
    if (step < 4) {
      const ok = await trigger(STEPS[step < 4 ? Math.min(step, 3) : 3].fields.map((f) => f.name));
      if (!ok) return;
      if (step === 3 && !(await saveDraft(true))) return;
    }
    setStep((s) => Math.min(s + 1, 5));
  }

  async function upload(type: string, file: File, accept: string[]) {
    if (!accept.includes(file.type)) return toast("Unsupported file type for this document", false);
    if (file.size > 5 * 1024 * 1024) return toast("File is larger than 5 MB", false);
    const r = ref ?? (await saveDraft(true));
    if (!r) return;
    setUpBusy(type);
    try {
      const fd = new FormData(); fd.append("doc_type", type); fd.append("file", file);
      const res = await api.upload<{ ocr?: OcrResult }>(`/api/v1/applications/${r}/documents`, fd);
      if (type === "nid_copy") setOcr(res.ocr ?? null);
      setDocs((d) => ({ ...d, [type]: { name: file.name, size: file.size, preview: file.type.startsWith("image/") ? URL.createObjectURL(file) : undefined } }));
      toast("Document uploaded and encrypted");
    } catch (e) { toast((e as Error).message, false); } finally { setUpBusy(null); }
  }

  async function submit() {
    if (!(await trigger())) { toast("Some fields need attention. Go back and fix the highlighted errors.", false); return; }
    const r = await saveDraft(true);
    if (!r) return;
    setSaving(true);
    try { await api.post(`/api/v1/applications/${r}/submit`); toast("Application submitted. KYC screening complete."); nav(`/applications/${r}`); }
    catch (e) { toast((e as Error).message, false); } finally { setSaving(false); }
  }

  if (loading) return <Skeleton className="h-96" />;
  const values = getValues();

  return (
    <>
      <PageHeader title={editRef ? "Continue draft" : "New applicant registration"} subtitle="Complete each step. Your progress can be saved as a draft at any time."
        actions={<Button variant="secondary" onClick={() => saveDraft()} loading={saving}><Save className="h-4 w-4" />Save draft</Button>} />
      <ol className="mb-6 flex items-center gap-2 overflow-x-auto pb-1" aria-label="Progress">
        {NAMES.map((n, i) => (
          <li key={n} className="flex flex-1 items-center gap-2 whitespace-nowrap">
            <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-bold", i < step ? "bg-emerald-500 text-white" : i === step ? "bg-royal-600 text-white shadow-glow" : "bg-slate-200 text-slate-500 dark:bg-white/10")}>{i < step ? <Check className="h-4 w-4" /> : i + 1}</span>
            <span className={cn("hidden text-sm font-semibold md:block", i === step ? "text-navy-900 dark:text-white" : "text-slate-400")}>{n}</span>
            {i < NAMES.length - 1 && <span className={cn("h-0.5 flex-1 rounded", i < step ? "bg-emerald-400" : "bg-slate-200 dark:bg-white/10")} />}</li>))}
      </ol>

      <Card className="p-6 sm:p-8">
        {step < 4 && <div className="grid gap-5 sm:grid-cols-2">{STEPS[step].fields.map((f) => (
          <div key={f.name} className={f.wide ? "sm:col-span-2" : ""}><Field label={f.label} error={errors[f.name]?.message as string | undefined} hint={f.hint}>
            {f.type === "select" ? <Select {...register(f.name)} defaultValue=""><option value="" disabled>Select…</option>{f.options!.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>
              : <Input type={f.type ?? "text"} {...register(f.name)} />}</Field></div>))}</div>}

        {step === 4 && (<div><p className="mb-5 text-sm text-slate-500">Documents are validated by content, encrypted at rest and stored outside the web root.</p>
          <div className="grid gap-5 md:grid-cols-3">{DOCS.map((d) => <DropZone key={d.type} def={d} uploaded={docs[d.type]} busy={upBusy === d.type} onFile={(f) => upload(d.type, f, d.accept)} />)}</div>
          <p className="mt-4 text-xs text-slate-400">The national ID number and date of birth are read from the NID copy automatically (OCR) and compared with what you typed. Nothing leaves the server.</p>
          {ocr && <OcrBanner ocr={ocr} />}</div>)}

        {step === 5 && (<div className="space-y-6"><h3 className="text-lg font-semibold">Final review</h3>
          <div className="grid gap-x-8 gap-y-3 sm:grid-cols-2">{STEPS.flatMap((s) => s.fields).map((f) => (
            <div key={f.name} className="flex justify-between gap-4 border-b border-slate-100 pb-2 text-sm dark:border-white/10"><span className="text-slate-500">{f.label}</span>
              <span className="text-right font-medium">{f.name === "national_id" || f.name === "phone" ? (values[f.name] ?? "—").toString().replace(/.(?=.{3})/g, "•") : values[f.name] || "—"}</span></div>))}</div>
          <div className="flex flex-wrap gap-2">{DOCS.map((d) => <Badge key={d.type} tone={docs[d.type] ? "green" : "amber"}>{d.label}: {docs[d.type] ? "uploaded" : "missing"}</Badge>)}</div>
          {ocr && <OcrBanner ocr={ocr} />}
          {DOCS.some((d) => !docs[d.type]) && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">Missing documents will be flagged during KYC screening and raise the application risk.</p>}
          <label className="flex items-start gap-3 text-sm"><input type="checkbox" className="mt-1 h-4 w-4 rounded" checked={agree} onChange={(e) => setAgree(e.target.checked)} />I confirm that this applicant&apos;s information is accurate and was collected with their consent.</label></div>)}

        <div className="mt-8 flex justify-between border-t border-slate-100 pt-5 dark:border-white/10">
          <Button variant="secondary" disabled={step === 0} onClick={() => setStep((s) => s - 1)}>Back</Button>
          {step < 5 ? <Button onClick={next} loading={saving && step === 3}>{step === 4 ? "Review" : "Continue"}</Button>
            : <Button variant="success" disabled={!agree} onClick={submit} loading={saving}>{saving && <Loader2 className="h-4 w-4 animate-spin" />}Submit for KYC screening</Button>}</div>
      </Card>
    </>
  );
}
