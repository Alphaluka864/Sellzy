import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bell, MessageSquare } from "lucide-react";
import Dropdown from "./Dropdown";
import { getFeed, markAllRead } from "@/features/topbar/api";

const ago = (iso: string) => { const m = Math.max(1, Math.round((Date.now() - +new Date(iso)) / 6e4)); return m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`; };

export default function FeedMenu({ kind }: { kind: "messages" | "notifications" }) {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["feed", kind], queryFn: () => getFeed(kind), refetchInterval: 300_000 });
  const read = useMutation({ mutationFn: () => markAllRead(kind), onSuccess: () => qc.invalidateQueries({ queryKey: ["feed", kind] }) });
  const Icon = kind === "messages" ? MessageSquare : Bell;
  const title = kind === "messages" ? "Messages" : "Notifications";
  const count = data?.unread ?? 0;
  return (
    <Dropdown label={title} button={<span className="relative"><Icon size={20} />
      {count > 0 && <span className={`absolute -right-2 -top-2 grid h-4 min-w-4 place-items-center rounded-full px-1 text-[10px] font-bold text-white ${kind === "messages" ? "bg-amber-400" : "bg-red-600"}`}>{count > 99 ? "99+" : count}</span>}</span>}>
      {(close) => (<>
        <div className="flex items-center justify-between px-3 py-2"><p className="text-sm font-bold text-slate-900">{title}</p>
          <button onClick={() => read.mutate()} disabled={count === 0} className="text-xs font-semibold text-brand disabled:text-slate-400">Mark all as read</button></div>
        <ul className="max-h-80 overflow-y-auto">
          {data?.items.length ? data.items.map((i) => (
            <li key={i.id} className="rounded-lg px-3 py-2.5 hover:bg-slate-50"><p className="text-[13px] font-semibold text-slate-900">{i.title}</p>
              {i.body && <p className="text-xs text-slate-600">{i.body}</p>}<p className="mt-0.5 text-[11px] text-slate-400">{ago(i.created_at)}</p></li>
          )) : <li className="px-3 py-6 text-center text-sm text-slate-500">You're all caught up.</li>}
        </ul>
        <Link to="/inbox" onClick={close} className="block rounded-lg px-3 py-2 text-center text-sm font-semibold text-brand hover:bg-slate-50">View all in Inbox</Link>
      </>)}
    </Dropdown>);
}
