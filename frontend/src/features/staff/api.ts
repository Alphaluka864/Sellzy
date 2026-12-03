import { api } from "@/lib/api";
import type { ListParams, ListResult } from "@/components/DataListPage";

export const ROLES = ["Manager", "Support", "Inventory Clerk"];
export type Staff = { id: number; name: string; email: string; role: string; active: boolean; last_login: string | null };
export type NewStaff = { name: string; email: string; role: string; password: string };
export async function getStaff(p: ListParams): Promise<ListResult<Staff>> {
  return (await api.get("/staff", { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) })).data;
}
export async function addStaff(s: NewStaff) {
  await api.post("/staff", s);
}
export async function setActive(id: number, active: boolean) {
  await api.patch(`/staff/${id}`, { active });
}
