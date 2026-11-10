import { clsx, type ClassValue } from "clsx";
import { Inbox, Loader2, X } from "lucide-react";
import { forwardRef, useEffect, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { twMerge } from "tailwind-merge";
import { label } from "../utils/format";

export const cn = (...i: ClassValue[]) => twMerge(clsx(i));

const BTN = {
  primary: "bg-royal-600 text-white shadow-glow hover:bg-royal-500 active:bg-royal-700",
  secondary: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-white/15 dark:bg-white/5 dark:text-slate-200 dark:hover:bg-white/10",
  ghost: "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/10",
  danger: "bg-red-600 text-white hover:bg-red-500",
  success: "bg-emerald-600 text-white hover:bg-emerald-500",
};
interface BtnProps extends ButtonHTMLAttributes<HTMLButtonElement> { variant?: keyof typeof BTN; loading?: boolean; small?: boolean }
export function Button({ variant = "primary", loading, small, className, children, disabled, ...p }: BtnProps) {
  return (
    <button {...p} disabled={disabled || loading}
      className={cn("inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-royal-500/25 disabled:cursor-not-allowed disabled:opacity-50", small ? "px-3 py-1.5 text-xs" : "px-4 py-2.5 text-sm", BTN[variant], className)}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}{children}
    </button>
  );
}

export const Card = ({ className, children }: { className?: string; children: ReactNode }) => <div className={cn("card", className)}>{children}</div>;

const TONES: Record<string, string> = {
  green: "bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-500/10 dark:text-emerald-300",
  amber: "bg-amber-50 text-amber-700 ring-amber-600/20 dark:bg-amber-500/10 dark:text-amber-300",
  red: "bg-red-50 text-red-700 ring-red-600/20 dark:bg-red-500/10 dark:text-red-300",
  blue: "bg-royal-50 text-royal-700 ring-royal-600/20 dark:bg-royal-500/15 dark:text-royal-200",
  slate: "bg-slate-100 text-slate-600 ring-slate-500/20 dark:bg-white/10 dark:text-slate-300",
  violet: "bg-violet-50 text-violet-700 ring-violet-600/20 dark:bg-violet-500/10 dark:text-violet-300",
};
export const Badge = ({ tone = "slate", children }: { tone?: keyof typeof TONES; children: ReactNode }) => (
  <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset", TONES[tone])}>{children}</span>
);
const STATUS_TONE: Record<string, string> = { DRAFT: "slate", SUBMITTED: "blue", KYC_SCREENING: "blue", PENDING_REVIEW: "amber", PENDING_COMPLIANCE: "violet", APPROVED: "green", REJECTED: "red" };
export const StatusBadge = ({ status }: { status: string }) => <Badge tone={STATUS_TONE[status] ?? "slate"}>{label(status)}</Badge>;
const RISK_TONE: Record<string, string> = { low: "green", medium: "amber", high: "red" };
export const RiskBadge = ({ level, critical }: { level: string | null; critical?: boolean }) =>
  level ? <Badge tone={RISK_TONE[level]}>{critical ? "Critical" : label(level)}</Badge> : <span className="text-slate-400">—</span>;
const CHECK_TONE: Record<string, string> = { PASSED: "green", POTENTIAL_MATCH: "amber", FLAGGED: "red", MANUAL_REVIEW: "violet" };
export const CheckBadge = ({ status }: { status: string }) => <Badge tone={CHECK_TONE[status]}>{label(status)}</Badge>;

interface FieldProps { label: string; error?: string; hint?: string; children: ReactNode }
export const Field = ({ label: l, error, hint, children }: FieldProps) => (
  <div>
    <label className="label">{l}</label>
    {children}
    {error ? <p className="mt-1 text-xs font-medium text-red-600 dark:text-red-400" role="alert">{error}</p> : hint ? <p className="mt-1 text-xs text-slate-400">{hint}</p> : null}
  </div>
);
export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, ref) => <input ref={ref} {...p} className={cn("input", className)} />);
export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(({ className, ...p }, ref) => <select ref={ref} {...p} className={cn("input", className)} />);
export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(({ className, ...p }, ref) => <textarea ref={ref} {...p} className={cn("input min-h-[90px]", className)} />);

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-navy-950/60 p-0 backdrop-blur-sm sm:items-center sm:p-4" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} onMouseDown={(e) => e.stopPropagation()}
        className={cn("card max-h-[92vh] w-full animate-rise overflow-y-auto rounded-b-none p-6 sm:rounded-b-2xl", wide ? "sm:max-w-3xl" : "sm:max-w-lg")}>
        <div className="mb-4 flex items-center justify-between"><h3 className="text-lg font-semibold">{title}</h3>
          <button onClick={onClose} aria-label="Close" className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-white/10"><X className="h-5 w-5" /></button></div>
        {children}
      </div>
    </div>
  );
}

export const Skeleton = ({ className }: { className?: string }) => <div className={cn("animate-pulse rounded-lg bg-slate-200/70 dark:bg-white/10", className)} />;
export const TableSkeleton = ({ rows = 5 }: { rows?: number }) => <div className="space-y-3 p-4">{Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-9 w-full" />)}</div>;
export const Empty = ({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) => (
  <div className="flex flex-col items-center gap-2 px-6 py-14 text-center">
    <div className="rounded-2xl bg-slate-100 p-3 dark:bg-white/10"><Inbox className="h-6 w-6 text-slate-400" /></div>
    <p className="font-semibold text-slate-700 dark:text-slate-200">{title}</p>
    {hint && <p className="max-w-sm text-sm text-slate-400">{hint}</p>}
    {action}
  </div>
);
export const ErrorState = ({ message, onRetry }: { message: string; onRetry?: () => void }) => (
  <div className="flex flex-col items-center gap-3 px-6 py-12 text-center">
    <p className="font-semibold text-red-600 dark:text-red-400">Something went wrong</p>
    <p className="text-sm text-slate-500">{message}</p>
    {onRetry && <Button variant="secondary" small onClick={onRetry}>Try again</Button>}
  </div>
);
export const PageHeader = ({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
    <div><h1 className="text-2xl font-bold tracking-tight">{title}</h1>{subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}</div>
    <div className="flex flex-wrap gap-2">{actions}</div>
  </div>
);
export function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size));
  return (
    <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm dark:border-white/10">
      <span className="text-slate-500">{total} record{total === 1 ? "" : "s"}</span>
      <div className="flex items-center gap-2">
        <Button variant="secondary" small disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</Button>
        <span className="text-xs text-slate-500">Page {page} / {pages}</span>
        <Button variant="secondary" small disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Button>
      </div>
    </div>
  );
}
export const Spinner = () => <Loader2 className="h-5 w-5 animate-spin text-royal-500" />;
