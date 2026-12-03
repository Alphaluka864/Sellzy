import { useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { ChevronDown, ChevronRight } from "lucide-react";
import { NAV, type NavItem } from "@/config/nav";

const row = "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-white/90 hover:bg-white/10";

function Item({ item }: { item: NavItem }) {
  const { pathname } = useLocation();
  const inChild = item.children?.some((c) => pathname.startsWith(c.to));
  const [open, setOpen] = useState(!!inChild);
  const Icon = item.icon;
  if (item.children) {
    return (
      <div>
        <button onClick={() => setOpen(!open)} aria-expanded={open}
          className={`${row} ${open ? "bg-white !text-brand-dark font-semibold hover:bg-white" : ""}`}>
          <Icon size={18} /><span className="flex-1 text-left">{item.label}</span>
          <ChevronDown size={16} className={`transition-transform ${open ? "" : "-rotate-90"}`} />
        </button>
        {open && (
          <ul className="ml-[22px] mt-1 space-y-0.5 border-l border-white/25 pl-6">
            {item.children.map((c) => (
              <li key={c.to}>
                <NavLink to={c.to} end className={({ isActive }) =>
                  `block rounded-md px-1 py-2 text-sm ${isActive ? "font-semibold text-[#7CF0C0]" : "text-white/85 hover:text-white"}`}>
                  {c.label}
                </NavLink>
              </li>))}
          </ul>)}
      </div>);
  }
  return (
    <NavLink to={item.to!} className={({ isActive }) => `${row} ${isActive ? "bg-white/15" : ""}`}>
      <Icon size={18} /><span className="flex-1">{item.label}</span>
      {item.chevron && <ChevronRight size={16} />}
    </NavLink>);
}

export default function Sidebar({ collapsed }: { collapsed: boolean }) {
  return (
    <aside className={`fixed inset-y-0 left-0 z-20 overflow-y-auto bg-brand-sidebar px-3 pb-6 pt-5 transition-transform ${collapsed ? "-translate-x-full" : ""} w-[204px]`}>
      <div className="mb-6 px-2 text-2xl font-bold italic text-white">Sellzy</div>
      <nav className="space-y-1">
        {NAV.map((g, i) => (
          <div key={i} className="space-y-1">
            {g.title && <p className="px-3 pb-1 pt-5 text-[11px] font-semibold uppercase tracking-wide text-label">{g.title}</p>}
            {g.items.map((it) => <Item key={it.label} item={it} />)}
          </div>))}
      </nav>
    </aside>);
}
