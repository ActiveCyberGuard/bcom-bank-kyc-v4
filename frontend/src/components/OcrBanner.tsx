import { AlertTriangle, CheckCircle2, FileSearch, XCircle } from "lucide-react";
import type { OcrResult } from "../types";
import { cn } from "./ui";

/** Result of the automatic NID-copy reading (OCR). Shows flags only, never the personal values. */
export function OcrBanner({ ocr, reviewer = false }: { ocr: OcrResult; reviewer?: boolean }) {
  const fields = (l: string[]) => l.join(" and ");
  const look = {
    match: { Icon: CheckCircle2, box: "border-emerald-400/40 bg-emerald-50 text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-200", title: "Document check passed",
      text: "The national ID number and date of birth read from the NID copy match the entered values." },
    mismatch: { Icon: XCircle, box: "border-red-400/50 bg-red-50 text-red-800 dark:bg-red-500/10 dark:text-red-200", title: "Document does not match",
      text: reviewer
        ? `The ${fields(ocr.mismatched)} read from the NID copy differs from the entered value. Compare the document manually before deciding.`
        : `The ${fields(ocr.mismatched)} on the document differs from what was entered. Correct the entered value or upload the right document. If submitted as is, the application is marked and sent to Compliance for a manual document check.` },
    unverified: { Icon: AlertTriangle, box: "border-amber-400/50 bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-200", title: "Document could not be fully read",
      text: reviewer
        ? `The ${fields(ocr.unread)} could not be read automatically (blurry, cropped or unsupported layout). Verify it manually in the Documents tab.`
        : `The ${fields(ocr.unread)} could not be read from the document. Upload a sharper image or PDF. If submitted as is, the application is sent to Compliance for a manual document check.` },
    missing: { Icon: FileSearch, box: "border-slate-300 bg-slate-50 text-slate-600 dark:bg-white/5 dark:text-slate-300", title: "No NID copy yet",
      text: "Upload the national ID copy. The system reads the ID number and date of birth automatically and compares them with the form." },
  }[ocr.result];
  return (
    <div role="status" className={cn("mt-5 flex items-start gap-3 rounded-2xl border p-4 text-sm", look.box)}>
      <look.Icon className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
      <div><div className="font-semibold">{look.title}</div><p className="mt-0.5 opacity-90">{look.text}</p></div>
    </div>
  );
}
