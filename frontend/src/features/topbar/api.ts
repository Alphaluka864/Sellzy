import { api } from "@/lib/api";

export type Item = { id: string | number; title: string; body?: string; created_at: string; read?: boolean };
export type Feed = { unread: number; items: Item[] };
export async function getFeed(kind: "messages" | "notifications"): Promise<Feed> {
  const { data } = await api.get(`/${kind}`, { params: { limit: 5 } });
  return { unread: data.unread ?? data.unread_count ?? 0, items: data.items ?? data };
}
export async function markAllRead(kind: "messages" | "notifications") {
  await api.post(`/${kind}/read-all`);
}
