import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { createStock, getCategories } from "./api";

const field = "mt-1.5 h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm font-normal outline-none focus:border-brand";

export default function AddStockPage() {
  const nav = useNavigate(); const qc = useQueryClient();
  const cats = useQuery({ queryKey: ["categories"], queryFn: getCategories });
  const [v, setV] = useState({ name: "", category: "", price: "", quantity: "", warehouse: "", status: "Published" });
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });
  const save = useMutation({
    mutationFn: () => createStock({ ...v, price: Number(v.price), quantity: Number(v.quantity) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["stock"] }); qc.invalidateQueries({ queryKey: ["stock-summary"] }); nav("/products/stock"); },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate(); };

  return (
    <section className="rounded-2xl bg-white p-6 shadow-sm">
      <h1 className="text-lg font-bold text-slate-900">Add Stock</h1>
      <form onSubmit={submit} className="mt-6 grid max-w-3xl gap-5 sm:grid-cols-2">
        <label className="text-xs font-semibold sm:col-span-2">Product name<input required value={v.name} onChange={set("name")} className={field} /></label>
        <label className="text-xs font-semibold">Category
          <select required value={v.category} onChange={set("category")} className={field}><option value="">Select category</option>
            {cats.data?.map((c) => <option key={c}>{c}</option>)}</select></label>
        <label className="text-xs font-semibold">Warehouse<input required placeholder="#WR-001" value={v.warehouse} onChange={set("warehouse")} className={field} /></label>
        <label className="text-xs font-semibold">Price ($)<input required type="number" min="0" step="0.01" value={v.price} onChange={set("price")} className={field} /></label>
        <label className="text-xs font-semibold">Quantity (pcs)<input required type="number" min="0" step="1" value={v.quantity} onChange={set("quantity")} className={field} /></label>
        <label className="text-xs font-semibold">Status
          <select value={v.status} onChange={set("status")} className={field}><option>Published</option><option>Draft</option></select></label>
        {save.isError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700 sm:col-span-2">Could not save this stock entry. Check the values and try again.</p>}
        <div className="flex gap-3 sm:col-span-2">
          <button disabled={save.isPending} className="btn-primary disabled:opacity-60">{save.isPending ? "Saving…" : "Add Stock"}</button>
          <Link to="/products/stock" className="btn-outline">Cancel</Link>
        </div>
      </form>
    </section>);
}
