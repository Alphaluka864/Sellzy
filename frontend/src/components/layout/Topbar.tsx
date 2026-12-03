import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronLeft, ChevronDown, KeyRound, LogOut, Search, UserRound } from "lucide-react";
import { useAuth } from "@/features/auth/AuthContext";
import Dropdown from "./Dropdown";
import FeedMenu from "./FeedMenu";

const LANGS = [{ code: "en", flag: "🇬🇧", label: "English" }, { code: "fr", flag: "🇫🇷", label: "Français" }, { code: "sw", flag: "🇹🇿", label: "Kiswahili" }];

export default function Topbar({ onToggle, collapsed }: { onToggle: () => void; collapsed: boolean }) {
  const { user, signOut } = useAuth();
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [lang, setLang] = useState(() => localStorage.getItem("lang") ?? "en");
  const cur = LANGS.find((l) => l.code === lang) ?? LANGS[0];
  const search = (e: FormEvent) => { e.preventDefault(); if (q.trim()) nav(`/products/stock?search=${encodeURIComponent(q.trim())}`); };
  const pick = (code: string) => { setLang(code); localStorage.setItem("lang", code); document.documentElement.lang = code; };

  return (
    <header className="flex h-[54px] items-center gap-4 bg-white px-5">
      <button onClick={onToggle} aria-label="Toggle sidebar" className="grid h-8 w-8 place-items-center rounded-full border border-slate-300 bg-white">
        <ChevronLeft size={18} className={collapsed ? "rotate-180" : ""} />
      </button>
      <form onSubmit={search} role="search" className="relative w-[252px]">
        <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search..." aria-label="Search products"
          className="h-9 w-full rounded-full border border-slate-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-brand" />
      </form>
      <div className="ml-auto flex items-center gap-6">
        <Dropdown label="Language" width="w-44" button={<><span className="text-lg">{cur.flag}</span><ChevronDown size={14} className="ml-1" /></>}>
          {(close) => LANGS.map((l) => (
            <button key={l.code} onClick={() => { pick(l.code); close(); }} className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm hover:bg-slate-100 ${l.code === lang ? "font-semibold" : ""}`}>
              <span className="text-lg">{l.flag}</span>{l.label}</button>))}
        </Dropdown>
        <FeedMenu kind="messages" />
        <FeedMenu kind="notifications" />
        <Dropdown label="Account menu" width="w-52" button={<span className="flex items-center gap-2.5">
          <span className="grid h-8 w-8 place-items-center rounded-full bg-slate-100 text-slate-400"><UserRound size={18} /></span>
          <span className="text-left leading-tight"><span className="block text-xs font-semibold text-slate-900">{user?.name}</span><span className="block text-[11px] text-slate-500">{user?.role}</span></span>
          <ChevronDown size={14} /></span>}>
          {(close) => <>
            <button onClick={() => { nav("/account/password"); close(); }} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm hover:bg-slate-100"><KeyRound size={15} />Change password</button>
            <button onClick={signOut} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm hover:bg-slate-100"><LogOut size={15} />Sign out</button></>}
        </Dropdown>
      </div>
    </header>);
}
