import { api } from "@/lib/api";
import type { OrderStatus } from "@/features/orders/api";

export type Dashboard = {
  summary: { revenue: number; orders: number; products: number; low_stock: number };
  revenue_series: { label: string; revenue: number }[];
  recent_orders: { id: string; customer: string; total: number; status: OrderStatus; created_at: string }[];
  low_stock: { id: string; name: string; quantity: number }[];
};
export async function getDashboard(): Promise<Dashboard> {
  return (await api.get("/dashboard")).data;
}
