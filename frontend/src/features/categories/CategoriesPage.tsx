import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import DataListPage, { Tag } from "@/components/DataListPage";
import { create, list, remove, type Attribute, type Category, type Kind } from "./api";

function useRefresh() { const qc = useQueryClient(); return () => { qc.invalidateQueries({ queryKey: ["catalog"] }); qc.invalidateQueries({ queryKey: ["categories"] }); }; }

function AddForm({ kind }: { kind: Kind }) {
  const [open, setOpen] = useState(false); const [name, setName] = useState(""); const [values, setValues] = useState("");
  const refresh = useRefresh();
  const add = useMutation({ mutationFn: () => create(kind, name.trim(), values.split(",").map((v) => v.trim()).filter(Boolean)), onSuccess: () => { refresh(); setName(""); setValues(""); setOpen(false); } });
  const label = kind === "categories" ? "Add Category" : "Add Attribute";
  const box = "h-9 rounded-full border border-slate-300 px-3 text-sm outline-none focus:border-brand";
  if (!open) return <button className="btn-primary" onClick={() => setOpen(true)}>{label}</button>;
  return (
    <form onSubmit={(e: FormEvent) => { e.preventDefault(); add.mutate(); }} className="flex items-center gap-2">
      <input required autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Name" aria-label="Name" className={box} />
      {kind === "attributes" && <input value={values} onChange={(e) => setValues(e.target.value)} placeholder="Values, comma separated" aria-label="Values" className={`${box} w-52`} />}
      <button disabled={add.isPending} className="btn-primary disabled:opacity-60">{add.isPending ? "Saving…" : "Save"}</button>
      <button type="button" className="btn-outline" onClick={() => setOpen(false)}>Cancel</button>
      {add.isError && <span role="alert" className="text-xs text-red-700">Could not save.</span>}
    </form>);
}
function Delete({ kind, id, name }: { kind: Kind; id: number; name: string }) {
  const refresh = useRefresh();
  const del = useMutation({ mutationFn: () => remove(kind, id), onSuccess: refresh });
  return <button className="btn-outline !py-1.5 !text-red-700" disabled={del.isPending} onClick={() => confirm(`Delete "${name}"? This cannot be undone.`) && del.mutate()}>{del.isError ? "Failed, retry" : "Delete"}</button>;
}

export default function CategoriesPage() {
  const [tab, setTab] = useState<Kind>("categories");
  const tabBtn = (k: Kind, l: string) => <button role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
    className={`rounded-full px-4 py-1.5 text-sm font-semibold ${tab === k ? "bg-brand text-white" : "bg-white text-slate-700 hover:bg-slate-100"}`}>{l}</button>;
  return (
    <div className="space-y-4">
      <div role="tablist" className="flex gap-2">{tabBtn("categories", "Categories")}{tabBtn("attributes", "Attributes")}</div>
      {tab === "categories"
        ? <DataListPage<Category> key="c" title="Categories" queryKey="catalog" dateFilter={false} fetcher={(p) => list<Category>("categories", p)} actions={<AddForm kind="categories" />}
            columns={[{ header: "Name", cell: (c) => c.name }, { header: "Products", cell: (c) => c.products_count }, { header: "Status", cell: (c) => <Tag text={c.status} cls="bg-brand-soft text-brand-dark" /> },
              { header: "Action", cell: (c) => <Delete kind="categories" id={c.id} name={c.name} /> }]} />
        : <DataListPage<Attribute> key="a" title="Attributes" queryKey="catalog" dateFilter={false} fetcher={(p) => list<Attribute>("attributes", p)} actions={<AddForm kind="attributes" />}
            columns={[{ header: "Name", cell: (a) => a.name }, { header: "Values", cell: (a) => a.values.join(", ") },
              { header: "Action", cell: (a) => <Delete kind="attributes" id={a.id} name={a.name} /> }]} />}
    </div>);
}
