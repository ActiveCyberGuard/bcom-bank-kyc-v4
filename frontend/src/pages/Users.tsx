import { zodResolver } from "@hookform/resolvers/zod";
import { LockOpen, UserPlus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, ErrorState, Field, Input, Modal, PageHeader, Select, TableSkeleton } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import type { Role, User } from "../types";
import { fmtDateTime, label } from "../utils/format";

const ROLES: Role[] = ["officer", "reviewer", "compliance", "admin", "maintainer"];
const schema = z.object({
  username: z.string().regex(/^[a-zA-Z0-9._-]{3,64}$/, "3-64 letters, digits, . _ -"), email: z.string().email("Enter a valid email"),
  full_name: z.string().min(2, "Enter the full name"), role: z.enum(["officer", "reviewer", "compliance", "admin", "maintainer"]),
  password: z.string().min(12, "At least 12 characters").regex(/[a-z]/, "Add a lowercase letter").regex(/[A-Z]/, "Add an uppercase letter").regex(/\d/, "Add a digit").regex(/[^\w\s]/, "Add a symbol"),
});

export default function Users() {
  const { user: me } = useAuth();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const { data, error, loading, reload } = useAsync(() => api.get<User[]>("/api/v1/users"), []);
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), defaultValues: { role: "officer" } });

  const act = async (fn: () => Promise<unknown>, ok: string) => { try { await fn(); toast(ok); reload(); } catch (e) { toast((e as Error).message, false); } };
  const create = handleSubmit(async (v) => { try { await api.post("/api/v1/users", v); toast("User created"); setOpen(false); reset(); reload(); } catch (e) { toast((e as Error).message, false); } });

  return (
    <>
      <PageHeader title="User administration" subtitle="Manage staff accounts and roles. Every change is audited." actions={<Button onClick={() => setOpen(true)}><UserPlus className="h-4 w-4" />Add user</Button>} />
      <Card>{error ? <ErrorState message={error} onRetry={reload} /> : loading && !data ? <TableSkeleton /> : (
        <div className="overflow-x-auto"><table className="w-full"><thead className="border-b border-slate-100 dark:border-white/10"><tr><th className="th">User</th><th className="th">Role</th><th className="th">Status</th><th className="th">Last login</th><th className="th" /></tr></thead>
          <tbody className="divide-y divide-slate-100 dark:divide-white/5">{data?.map((u) => (
            <tr key={u.id}><td className="td"><div className="font-semibold text-navy-900 dark:text-white">{u.full_name}</div><div className="text-xs text-slate-400">{u.username} · {u.email}</div></td>
              <td className="td"><Select className="w-40 !py-1.5" value={u.role} disabled={u.id === me?.id} aria-label={`Role for ${u.username}`} onChange={(e) => act(() => api.patch(`/api/v1/users/${u.id}`, { role: e.target.value }), "Role updated")}>{ROLES.map((r) => <option key={r} value={r}>{label(r)}</option>)}</Select></td>
              <td className="td"><Badge tone={u.is_active ? "green" : "slate"}>{u.is_active ? "Active" : "Disabled"}</Badge></td><td className="td text-slate-500">{fmtDateTime(u.last_login_at)}</td>
              <td className="td"><div className="flex justify-end gap-2"><Button variant="secondary" small onClick={() => act(() => api.post(`/api/v1/users/${u.id}/unlock`), "Account unlocked")}><LockOpen className="h-3.5 w-3.5" />Unlock</Button>
                {u.id !== me?.id && <Button variant={u.is_active ? "danger" : "success"} small onClick={() => act(() => api.patch(`/api/v1/users/${u.id}`, { is_active: !u.is_active }), u.is_active ? "User disabled" : "User enabled")}>{u.is_active ? "Disable" : "Enable"}</Button>}</div></td></tr>))}</tbody></table></div>)}</Card>
      <Modal open={open} onClose={() => setOpen(false)} title="Add user">
        <form onSubmit={create} className="space-y-4" noValidate>
          <Field label="Full name" error={errors.full_name?.message}><Input {...register("full_name")} /></Field>
          <div className="grid gap-4 sm:grid-cols-2"><Field label="Username" error={errors.username?.message}><Input {...register("username")} /></Field>
            <Field label="Role"><Select {...register("role")}>{ROLES.map((r) => <option key={r} value={r}>{label(r)}</option>)}</Select></Field></div>
          <Field label="Email" error={errors.email?.message}><Input type="email" {...register("email")} /></Field>
          <Field label="Initial password" error={errors.password?.message} hint="12+ chars with upper, lower, digit and symbol"><Input type="password" autoComplete="new-password" {...register("password")} /></Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" loading={isSubmitting}>Create user</Button></div></form>
      </Modal>
    </>
  );
}
