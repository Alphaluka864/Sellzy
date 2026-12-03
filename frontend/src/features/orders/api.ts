import { api } from "@/lib/api";

export const STATUSES = ["Pending", "Processing", "Shipped", "Delivered", "Cancelled"] as const;
export type OrderStatus = (typeof STATUSES)[number];
export type OrderItem = { name: string; quantity: number; price: number };
export type Order = { id: string; customer: string; items_count: number; total: number; payment: string; status: OrderStatus; created_at: string; items?: OrderItem[] };
export type OrderFilters = { page: number; page_size: number; search: string; status: string; date: string };
export type OrderPage = { items: Order[]; total: number; pages: number };
export async function getOrders(f: OrderFilters): Promise<OrderPage> {
  return (await api.get("/orders", { params: Object.fromEntries(Object.entries(f).filter(([, v]) => v !== "")) })).data;
}
export async function getOrder(id: string): Promise<Order> {
  return (await api.get(`/orders/${id}`)).data;
}
export async function setOrderStatus(id: string, status: OrderStatus) {
  await api.patch(`/orders/${id}`, { status });
}
