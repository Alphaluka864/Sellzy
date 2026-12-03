import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { createCoupon } from "./api";

const field = "mt-1.5 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm font-normal outline-none focus:border-brand";
export default function CreateCouponPage() {
  const nav = useNavigate(); const qc = useQueryClient();
  const [v, setV] = useState({ code: "", type: "Percentage" as "Percentage" | "Fixed", value: "", min_order: "0", usage_limit: "", expires_at: "" });
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  const bad = v.type === "Percentage" && (Number(v.value) < 1 || Number(v.value) > 100);
  const save = useMutation({ mutationFn: () => createCoupon({ code: v.code.trim().toUpperCase(), type: v.type, value: Number(v.value), min_order: Number(v.min_order),
    usage_limit: v.usage_limit ? Number(v.usage_limit) : null, expires_at: v.expires_at || null }), onSuccess: () => { qc.invalidateQueries({ queryKey: ["coupons"] }); nav("/coupons"); } });
  const status = (save.error as any)?.response?.status;
  return (
    <section className="rounded-2xl bg-white p-6 shadow-sm">
      <h1 className="text-lg font-bold text-slate-900">Create Coupon</h1>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); if (!bad) save.mutate(); }} className="mt-6 grid max-w-3xl gap-5 sm:grid-cols-2">
        <label className="text-xs font-semibold">Coupon code<input required pattern="[A-Za-z0-9]+" title="Letters and numbers only" value={v.code} onChange={set("code")} className={`${field} uppercase`} /></label>
        <label className="text-xs font-semibold">Discount type<select value={v.type} onChange={set("type")} className={field}><option>Percentage</option><option>Fixed</option></select></label>
        <label className="text-xs font-semibold">{v.type === "Percentage" ? "Discount (%)" : "Discount ($)"}<input required type="number" min="1" step="any" value={v.value} onChange={set("value")} aria-invalid={bad} className={field} />
          {bad && <span role="alert" className="mt-1 block text-xs font-normal text-red-700">Enter a percentage between 1 and 100.</span>}</label>
        <label className="text-xs font-semibold">Minimum order ($)<input type="number" min="0" step="any" value={v.min_order} onChange={set("min_order")} className={field} /></label>
        <label className="text-xs font-semibold">Usage limit (blank = unlimited)<input type="number" min="1" step="1" value={v.usage_limit} onChange={set("usage_limit")} className={field} /></label>
        <label className="text-xs font-semibold">Expiry date (blank = never)<input type="date" value={v.expires_at} onChange={set("expires_at")} className={field} /></label>
        {save.isError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700 sm:col-span-2">{status === 409 ? "A coupon with this code already exists." : "Could not create this coupon. Check the details and try again."}</p>}
        <div className="flex gap-3 sm:col-span-2"><button disabled={save.isPending || bad} className="btn-primary disabled:opacity-60">{save.isPending ? "Saving…" : "Create Coupon"}</button><Link to="/coupons" className="btn-outline">Cancel</Link></div>
      </form>
    </section>);
}
