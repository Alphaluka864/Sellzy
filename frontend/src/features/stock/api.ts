import { api } from "@/lib/api";
import type { InventoryStatus } from "../inventory/api";

export type StockLevel = "available" | "low" | "out" | "unavailable";
export type StockRow = {
  id: string; name: string; image?: string | null; category: string; price: number; quantity: number | null;
  stock_level: StockLevel; inventory_status: InventoryStatus; warehouse: string; seller: string; updated_at: string; status: string;
};
export type Summary = {
  total: number;
  in_stock: number;
  low_stock: number;
  out_of_stock: number;
  verified: number;
  missing: number;
  quarantined: number;
  unreconciled: number;
};
export type Filters = { page: number; page_size: number; search: string; category: string; status: string; stock_range: string; date: string };
export type Page = { items: StockRow[]; total: number; pages: number };

export async function getSummary(): Promise<Summary> {
  return (await api.get("/products/stock/summary")).data;
}
export async function getStock(f: Filters): Promise<Page> {
  const { data } = await api.get("/products/stock", { params: Object.fromEntries(Object.entries(f).filter(([, v]) => v !== "")) });
  return data;
}
export async function downloadStock(f: Filters) {
  const res = await api.get("/products/stock/export", { params: f, responseType: "blob" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(res.data); a.download = "stock-products.csv"; a.click(); URL.revokeObjectURL(a.href);
}

export type NewStock = { name: string; category: string; price: number; quantity: number; warehouse: string; status: string };

export async function getCategories(): Promise<string[]> {
  const { data } = await api.get("/categories", { params: { page_size: 100 } });
  return (data.items ?? data).map((c: any) => (typeof c === "string" ? c : c.name));
}
export async function createStock(p: NewStock): Promise<StockRow> {
  return (await api.post("/products/stock", p)).data;
}
export async function getProduct(id: string): Promise<StockRow> {
  return (await api.get(`/products/${id}`)).data;
}

export async function getProducts(f: Filters, scope: "all" | "draft"): Promise<Page> {
  const params: Record<string, unknown> = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== ""));
  if (scope === "draft") params.status = "Draft";
  return (await api.get("/products", { params })).data;
}
