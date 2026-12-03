import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { ArrowLeft, Search, SendHorizonal } from "lucide-react";
import { getConversations, getThread, sendMessage } from "./api";

const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export default function InboxPage() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const sel = Number(params.get("c")) || null;
  const [search, setSearch] = useState(""); const [draft, setDraft] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const list = useQuery({ queryKey: ["inbox", search], queryFn: () => getConversations(search) });
  const thread = useQuery({ queryKey: ["thread", sel], queryFn: () => getThread(sel!), enabled: !!sel });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["inbox"] }); qc.invalidateQueries({ queryKey: ["thread", sel] }); qc.invalidateQueries({ queryKey: ["feed", "messages"] }); };
  const send = useMutation({ mutationFn: () => sendMessage(sel!, draft.trim()), onSuccess: () => { setDraft(""); refresh(); } });
  useEffect(() => { if (thread.data) qc.invalidateQueries({ queryKey: ["feed", "messages"] }); }, [thread.data?.id, qc]);
  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [thread.data?.messages.length]);
  const submit = (e: FormEvent) => { e.preventDefault(); if (draft.trim() && !send.isPending) send.mutate(); };
  const onKey = (e: KeyboardEvent) => { if (e.key === "Enter" && !e.shiftKey) submit(e as unknown as FormEvent); };

  return (
    <section className="grid h-[calc(100vh-54px-40px)] min-h-[480px] overflow-hidden rounded-2xl bg-white shadow-sm md:grid-cols-[320px_1fr]">
      <aside className={`flex-col border-r border-slate-100 ${sel ? "hidden md:flex" : "flex"}`}>
        <div className="p-4"><h1 className="mb-3 text-lg font-bold text-slate-900">Inbox</h1>
          <label className="relative block"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search..." aria-label="Search conversations" className="h-9 w-full rounded-full border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm outline-none focus:border-brand" /></label></div>
        {list.isError && <p role="alert" className="mx-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load conversations.</p>}
        <ul className="flex-1 overflow-y-auto">
          {list.data?.map((c) => (
            <li key={c.id}><button onClick={() => setParams({ c: String(c.id) })} aria-current={c.id === sel} className={`block w-full border-b border-slate-50 px-4 py-3 text-left hover:bg-slate-50 ${c.id === sel ? "bg-brand-soft/60" : ""}`}>
              <span className="flex items-center justify-between"><span className={`text-[13px] ${c.unread ? "font-bold text-slate-900" : "font-medium"}`}>{c.name}</span><span className="text-[11px] text-slate-400">{when(c.updated_at)}</span></span>
              <span className="mt-0.5 block text-xs font-semibold text-slate-700">{c.subject}</span>
              <span className="mt-0.5 flex items-center justify-between gap-2"><span className="truncate text-xs text-slate-500">{c.preview}</span>{c.unread && <span className="h-2 w-2 shrink-0 rounded-full bg-brand" aria-label="Unread" />}</span></button></li>))}
          {list.data?.length === 0 && <li className="px-4 py-10 text-center text-sm text-slate-500">No conversations found.</li>}
        </ul>
      </aside>
      <div className={`min-w-0 flex-col ${sel ? "flex" : "hidden md:flex"}`}>
        {!sel ? <p className="m-auto text-sm text-slate-500">Select a conversation to read it.</p> : <>
          <header className="flex items-center gap-3 border-b border-slate-100 px-5 py-3">
            <button onClick={() => setParams({})} aria-label="Back to conversations" className="md:hidden"><ArrowLeft size={18} /></button>
            <div><p className="text-sm font-bold text-slate-900">{thread.data?.name ?? "…"}</p><p className="text-xs text-slate-500">{thread.data?.subject}</p></div></header>
          <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50 p-5">
            {thread.isError && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load this conversation.</p>}
            {thread.data?.messages.map((m) => (
              <div key={m.id} className={`flex ${m.from === "me" ? "justify-end" : ""}`}><div className={`max-w-[75%] rounded-2xl px-4 py-2.5 text-sm ${m.from === "me" ? "bg-brand text-white" : "bg-white text-slate-800"}`}>
                <p className="whitespace-pre-wrap">{m.body}</p><p className={`mt-1 text-[10px] ${m.from === "me" ? "text-white/70" : "text-slate-400"}`}>{when(m.created_at)}</p></div></div>))}
            <div ref={bottom} />
          </div>
          <form onSubmit={submit} className="flex items-end gap-2 border-t border-slate-100 p-3">
            <textarea value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={onKey} rows={1} placeholder="Write a reply…" aria-label="Reply" className="max-h-32 min-h-10 flex-1 resize-none rounded-2xl border border-slate-300 px-4 py-2 text-sm outline-none focus:border-brand" />
            <button disabled={!draft.trim() || send.isPending} aria-label="Send reply" className="btn-primary h-10 w-10 !p-0 disabled:opacity-50"><SendHorizonal size={16} /></button></form>
          {send.isError && <p role="alert" className="px-4 pb-2 text-xs text-red-700">Your reply was not sent. Try again.</p>}
        </>}
      </div>
    </section>);
}
