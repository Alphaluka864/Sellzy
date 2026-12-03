import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";

type Supplier = { id: number | string; name: string };
async function getSuppliers(): Promise<Supplier[]> {
  const { data } = await api.get("/suppliers", { params: { page_size: 100 } });
  return data.items ?? data;
}
async function createPO(body: object) { await api.post("/purchase-orders", body); }

const field = "mt-1.5 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm font-normal outline-none focus:border-brand";
export default function NewPurchaseOrderPage() {
  const nav = useNavigate(); const qc = useQueryClient();
  const product = useSearchParams()[0].get("product") ?? "";
  const sup = useQuery({ queryKey: ["suppliers"], queryFn: getSuppliers });
  const [v, setV] = useState({ product, supplier: "", quantity: "", expected_date: "", notes: "" });
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  const save = useMutation({
    mutationFn: () => createPO({ supplier: v.supplier, items: [{ product: v.product, quantity: Number(v.quantity) }], expected_date: v.expected_date || null, notes: v.notes }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["stock"] }); nav("/products/stock"); },
  });
  return (
    <section className="rounded-2xl bg-white p-6 shadow-sm">
      <h1 className="text-lg font-bold text-slate-900">Order Stock from Supplier</h1>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }} className="mt-6 grid max-w-3xl gap-5 sm:grid-cols-2">
        <label className="text-xs font-semibold">Product ID<input required value={v.product} onChange={set("product")} className={field} /></label>
        <label className="text-xs font-semibold">Supplier<select required value={v.supplier} onChange={set("supplier")} className={field}><option value="">Select supplier</option>
          {sup.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
        <label className="text-xs font-semibold">Quantity (pcs)<input required type="number" min="1" step="1" value={v.quantity} onChange={set("quantity")} className={field} /></label>
        <label className="text-xs font-semibold">Expected delivery<input type="date" value={v.expected_date} onChange={set("expected_date")} className={field} /></label>
        <label className="text-xs font-semibold sm:col-span-2">Notes<textarea rows={3} value={v.notes} onChange={set("notes")} className={`${field} h-auto py-2`} /></label>
        {sup.isError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700 sm:col-span-2">Could not load suppliers.</p>}
        {save.isError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700 sm:col-span-2">Could not place this order. Check the details and try again.</p>}
        <div className="flex gap-3 sm:col-span-2"><button disabled={save.isPending} className="btn-primary disabled:opacity-60">{save.isPending ? "Placing…" : "Place Order"}</button><Link to="/products/stock" className="btn-outline">Cancel</Link></div>
      </form>
    </section>);
}
