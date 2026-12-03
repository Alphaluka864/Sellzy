import { api } from "@/lib/api";
import type { ListParams, ListResult } from "@/components/DataListPage";

export type Category = { id: number; name: string; products_count: number; status: string };
export type Attribute = { id: number; name: string; values: string[] };
export type Kind = "categories" | "attributes";
export async function list<T>(kind: Kind, p: ListParams): Promise<ListResult<T>> {
  return (await api.get(`/${kind}`, { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "")) })).data;
}
export async function create(kind: Kind, name: string, values: string[]) {
  await api.post(`/${kind}`, kind === "categories" ? { name } : { name, values });
}
export async function remove(kind: Kind, id: number) {
  await api.delete(`/${kind}/${id}`);
}
