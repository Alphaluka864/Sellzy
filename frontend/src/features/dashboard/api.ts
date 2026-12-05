import { api } from "@/lib/api";
import type { OrderStatus } from "@/features/orders/api";
import type { InventoryStatus } from "@/features/inventory/api";

export type Dashboard = {
  summary: {
    revenue: number;
    orders: number;
    products: number;
    low_stock: number;
    inventory_status: Record<InventoryStatus, number>;
  };
  revenue_series: { label: string; revenue: number }[];
  recent_orders: { id: string; customer: string; total: number; status: OrderStatus; created_at: string }[];
  low_stock: { id: string; name: string; quantity: number; inventory_status: "verified" }[];
};
export async function getDashboard(): Promise<Dashboard> {
  return (await api.get("/dashboard")).data;
}
