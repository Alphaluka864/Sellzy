import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { getEarningSummary } from "./earningApi";
import { METHODS, requestWithdraw } from "./withdrawApi";

const field = "mt-1.5 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm font-normal outline-none focus:border-brand";
export default function RequestWithdrawPage() {
  const nav = useNavigate(); const qc = useQueryClient();
  const bal = useQuery({ queryKey: ["earning-summary"], queryFn: getEarningSummary });
  const [v, setV] = useState({ amount: "", method: METHODS[0], account: "" });
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  const available = bal.data?.available;
  const over = available !== undefined && Number(v.amount) > available;
  const save = useMutation({ mutationFn: () => requestWithdraw({ amount: Number(v.amount), method: v.method, account: v.account }),
    onSuccess: () => { ["withdraws", "earning-summary"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); nav("/finance/withdraws"); } });
  return (
    <section className="rounded-2xl bg-white p-6 shadow-sm">
      <h1 className="text-lg font-bold text-slate-900">Request Withdrawal</h1>
      <p className="mt-2 text-sm text-slate-600">Available balance: <span className="font-semibold text-slate-900">{available === undefined ? "—" : `$${available.toLocaleString("en-US")}`}</span></p>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); if (!over) save.mutate(); }} className="mt-6 grid max-w-3xl gap-5 sm:grid-cols-2">
        <label className="text-xs font-semibold">Amount ($)<input required type="number" min="1" step="0.01" value={v.amount} onChange={set("amount")} aria-invalid={over} className={field} />
          {over && <span role="alert" className="mt-1 block text-xs font-normal text-red-700">This is more than your available balance.</span>}</label>
        <label className="text-xs font-semibold">Method<select value={v.method} onChange={set("method")} className={field}>{METHODS.map((m) => <option key={m}>{m}</option>)}</select></label>
        <label className="text-xs font-semibold sm:col-span-2">{v.method === "Bank Transfer" ? "Bank account number" : "Mobile money number"}<input required value={v.account} onChange={set("account")} inputMode="numeric" className={field} /></label>
        {save.isError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700 sm:col-span-2">Could not submit this request. Check the details and try again.</p>}
        <div className="flex gap-3 sm:col-span-2"><button disabled={save.isPending || over} className="btn-primary disabled:opacity-60">{save.isPending ? "Submitting…" : "Submit Request"}</button><Link to="/finance/withdraws" className="btn-outline">Cancel</Link></div>
      </form>
    </section>);
}
