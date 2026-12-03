import { api } from "@/lib/api";

export type Conversation = { id: number; name: string; subject: string; preview: string; updated_at: string; unread: boolean };
export type Message = { id: number; from: "me" | "them"; body: string; created_at: string };
export type Thread = { id: number; name: string; subject: string; messages: Message[] };
export async function getConversations(search: string): Promise<Conversation[]> {
  const { data } = await api.get("/inbox/conversations", { params: search ? { search } : {} });
  return data.items ?? data;
}
export async function getThread(id: number): Promise<Thread> {
  return (await api.get(`/inbox/conversations/${id}`)).data;
}
export async function sendMessage(id: number, body: string) {
  await api.post(`/inbox/conversations/${id}/messages`, { body });
}
