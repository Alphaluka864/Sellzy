import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { addStaff, ROLES } from "./api";

const field = "mt-1.5 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm font-normal outline-none focus:border-brand";
export default function AddStaffPage() {
  const nav = useNavigate(); const qc = useQueryClient();
  const [v, setV] = useState({ name: "", email: "", role: ROLES[0], password: "" });
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  const save = useMutation({ mutationFn: () => addStaff(v), onSuccess: () => { qc.invalidateQueries({ queryKey: ["staff"] }); nav("/staff"); } });
  const status = (save.error as any)?.response?.status;
  return (
    <section className="rounded-2xl bg-white p-6 shadow-sm">
      <h1 className="text-lg font-bold text-slate-900">Add Staff</h1>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }} className="mt-6 grid max-w-3xl gap-5 sm:grid-cols-2">
        <label className="text-xs font-semibold">Full name<input required value={v.name} onChange={set("name")} className={field} /></label>
        <label className="text-xs font-semibold">Email<input required type="email" value={v.email} onChange={set("email")} className={field} /></label>
        <label className="text-xs font-semibold">Role<select value={v.role} onChange={set("role")} className={field}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select></label>
        <label className="text-xs font-semibold">Temporary password<input required type="password" minLength={10} value={v.password} onChange={set("password")} className={field} /></label>
        {save.isError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700 sm:col-span-2">{status === 409 ? "A staff user with this email already exists." : "Could not add this staff user. Check the details and try again."}</p>}
        <div className="flex gap-3 sm:col-span-2"><button disabled={save.isPending} className="btn-primary disabled:opacity-60">{save.isPending ? "Saving…" : "Add Staff"}</button><Link to="/staff" className="btn-outline">Cancel</Link></div>
      </form>
    </section>);
}
