import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { changePassword } from "./api";

const field = "mt-1.5 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm font-normal outline-none focus:border-brand";
export default function ChangePasswordPage() {
  const [v, setV] = useState({ current: "", next: "", confirm: "" });
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  const mismatch = v.confirm !== "" && v.next !== v.confirm;
  const save = useMutation({ mutationFn: () => changePassword(v.current, v.next), onSuccess: () => setV({ current: "", next: "", confirm: "" }) });
  const status = (save.error as any)?.response?.status;
  return (
    <section className="rounded-2xl bg-white p-6 shadow-sm">
      <h1 className="text-lg font-bold text-slate-900">Change password</h1>
      <p className="mt-2 text-sm text-slate-600">After changing it, you stay signed in here and every other device is signed out.</p>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); if (!mismatch) save.mutate(); }} className="mt-6 grid max-w-md gap-5">
        <label className="text-xs font-semibold">Current password<input required type="password" autoComplete="current-password" value={v.current} onChange={set("current")} className={field} /></label>
        <label className="text-xs font-semibold">New password (at least 10 characters)<input required type="password" autoComplete="new-password" minLength={10} maxLength={128} value={v.next} onChange={set("next")} className={field} /></label>
        <label className="text-xs font-semibold">Repeat new password<input required type="password" autoComplete="new-password" value={v.confirm} onChange={set("confirm")} aria-invalid={mismatch} className={field} />
          {mismatch && <span role="alert" className="mt-1 block text-xs font-normal text-red-700">The two passwords do not match.</span>}</label>
        {save.isSuccess && <p role="status" className="rounded-lg bg-brand-soft p-3 text-sm text-brand-dark">Password changed.</p>}
        {save.isError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{status === 400 ? "The current password is incorrect." : status === 429 ? "Too many attempts. Wait a few minutes and try again." : status === 422 ? "Choose a new password of at least 10 characters that differs from the current one." : "Could not change the password. Try again."}</p>}
        <div><button disabled={save.isPending || mismatch} className="btn-primary disabled:opacity-60">{save.isPending ? "Saving…" : "Change password"}</button></div>
      </form>
    </section>);
}
