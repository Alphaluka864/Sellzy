import { api } from "@/lib/api";
import type { ListParams, ListResult } from "@/components/DataListPage";

export type Coupon = { id: number; code: string; type: "Percentage" | "Fixed"; value: number; min_order: number; used: number; usage_limit: number | null; expires_at: string | null; active: boolean };
export type NewCoupon = Omit<Coupon, "id" | "used" | "active">;
export async function getCoupons(p: ListParams): Promise<ListResult<Coupon>> {
  return (await api.get("/coupons", { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) })).data;
}
export async function createCoupon(c: NewCoupon) {
  await api.post("/coupons", c);
}
export async function setCouponActive(id: number, active: boolean) {
  await api.patch(`/coupons/${id}`, { active });
}
export async function deleteCoupon(id: number) {
  await api.delete(`/coupons/${id}`);
}
