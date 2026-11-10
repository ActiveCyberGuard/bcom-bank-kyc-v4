import { zodResolver } from "@hookform/resolvers/zod";
import { Lock, ShieldCheck, User as UserIcon } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate } from "react-router-dom";
import { z } from "zod";
import { Logo } from "../components/Logo";
import { Button, Field, Input } from "../components/ui";
import { useAuth } from "../hooks/useAuth";

const schema = z.object({ username: z.string().min(1, "Enter your username"), password: z.string().min(1, "Enter your password") });

export default function Login() {
  const { user, login } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  if (user) return <Navigate to="/" replace />;

  const onSubmit = handleSubmit(async (v) => {
    setError(null);
    try { await login(v.username, v.password); } catch (e) { setError((e as Error).message); }
  });

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden overflow-hidden bg-gradient-to-br from-navy-900 via-navy-950 to-royal-900 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-royal-500/30 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-32 -left-16 h-96 w-96 rounded-full bg-accent-500/20 blur-3xl" />
        <Logo size={44} light />
        <div className="relative max-w-md">
          <h2 className="text-4xl font-bold leading-tight text-white">Onboard customers with confidence.</h2>
          <p className="mt-4 text-slate-300">Digital KYC, AML screening and maker-checker approvals with a tamper-evident audit trail.</p>
          <ul className="mt-8 space-y-3 text-sm text-slate-200">
            {["Automated sanctions, PEP and duplicate screening", "Explainable rule-based risk scoring", "Encrypted personal data and hash-chained audit log"].map((t) => (
              <li key={t} className="flex items-center gap-3"><ShieldCheck className="h-5 w-5 text-accent-400" />{t}</li>))}
          </ul>
        </div>
        <div className="relative rounded-2xl border border-white/15 bg-white/10 p-4 text-xs text-slate-200 backdrop-blur-xl">DEMO / NON-PRODUCTION · synthetic data only · Banking on Trust. Secured by Technology.</div>
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={onSubmit} className="card w-full max-w-md animate-rise space-y-5 p-8" noValidate>
          <div className="lg:hidden"><Logo /></div>
          <div><h1 className="text-2xl font-bold">Welcome back</h1><p className="mt-1 text-sm text-slate-500">Sign in to BCom Digital KYC</p></div>
          {error && <div role="alert" className="rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700 dark:bg-red-500/10 dark:text-red-300">{error}</div>}
          <Field label="Username" error={errors.username?.message}>
            <div className="relative"><UserIcon className="absolute left-3 top-3 h-4 w-4 text-slate-400" /><Input className="pl-10" autoComplete="username" autoFocus {...register("username")} /></div>
          </Field>
          <Field label="Password" error={errors.password?.message}>
            <div className="relative"><Lock className="absolute left-3 top-3 h-4 w-4 text-slate-400" /><Input className="pl-10" type="password" autoComplete="current-password" {...register("password")} /></div>
          </Field>
          <Button type="submit" className="w-full" loading={isSubmitting}>Sign in</Button>
          <p className="text-center text-xs text-slate-400">Accounts lock for 15 minutes after 5 failed attempts.</p>
        </form>
      </div>
    </div>
  );
}
