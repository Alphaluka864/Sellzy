import { api } from "@/lib/api";

export type SalesReport = {
  summary: { revenue: number; orders: number; avg_order_value: number; units: number };
  series: { label: string; revenue: number; orders: number }[];
  top_products: { name: string; units: number; revenue: number }[];
};
export type ReportParams = { from: string; to: string; group_by: "day" | "week" | "month" };
export async function getSales(p: ReportParams): Promise<SalesReport> {
  return (await api.get("/reports/sales", { params: p })).data;
}
export async function exportSales(p: ReportParams) {
  const res = await api.get("/reports/sales/export", { params: p, responseType: "blob" });
  const a = document.createElement("a"); a.href = URL.createObjectURL(res.data); a.download = `sales-report-${p.from}-to-${p.to}.csv`; a.click(); URL.revokeObjectURL(a.href);
}
