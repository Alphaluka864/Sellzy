import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import DataListPage, { Tag } from "@/components/DataListPage";
import { adjust, getInventory, getWarehouses, type InventoryRow } from "./api";

function Adjust({ row }: { row: InventoryRow }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false); const [qty, setQty] = useState(String(row.on_hand));
  const save = useMutation({ mutationFn: () => adjust(row.id, Number(qty)), onSuccess: () => { qc.invalidateQueries({ queryKey: ["inventory"] }); qc.invalidateQueries({ queryKey: ["stock"] }); qc.invalidateQueries({ queryKey: ["stock-summary"] }); setOpen(false); } });
  if (!open) return <button className="btn-outline !py-1.5" onClick={() => { setQty(String(row.on_hand)); setOpen(true); }}>Adjust</button>;
  return (
    <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }} className="flex items-center gap-1.5">
      <input type="number" min={row.reserved} required autoFocus value={qty} onChange={(e) => setQty(e.target.value)} aria-label="New on-hand quantity" className="h-8 w-20 rounded-full border border-slate-300 px-3 text-sm outline-none focus:border-brand" />
      <button disabled={save.isPending} className="btn-primary !py-1.5">Save</button>
      <button type="button" className="btn-outline !py-1.5" onClick={() => setOpen(false)}>Cancel</button>
      {save.isError && <span role="alert" className="text-xs text-red-700">Failed</span>}
    </form>);
}
const level = (r: InventoryRow) => { const a = r.on_hand - r.reserved; return a <= 0 ? ["Out of Stock", "bg-red-100 text-red-700"] : a <= r.reorder_level ? ["Low", "bg-amber-100 text-amber-800"] : ["Healthy", "bg-brand-soft text-brand-dark"]; };

export default function InventoryPage() {
  const wh = useQuery({ queryKey: ["warehouses"], queryFn: getWarehouses });
  return <DataListPage<InventoryRow> title="Manage Inventory" queryKey="inventory" dateFilter={false} fetcher={getInventory}
    filters={[{ key: "warehouse", label: "Warehouse", options: wh.data ?? [] }]}
    columns={[
      { header: "Product", cell: (r) => r.product }, { header: "SKU", cell: (r) => r.sku }, { header: "Warehouse", cell: (r) => r.warehouse },
      { header: "On hand", cell: (r) => `${r.on_hand} pcs` }, { header: "Reserved", cell: (r) => r.reserved }, { header: "Available", cell: (r) => Math.max(0, r.on_hand - r.reserved) },
      { header: "Reorder level", cell: (r) => r.reorder_level }, { header: "Status", cell: (r) => <Tag text={level(r)[0]} cls={level(r)[1]} /> },
      { header: "Action", cell: (r) => <Adjust row={r} /> },
    ]} />;
}
