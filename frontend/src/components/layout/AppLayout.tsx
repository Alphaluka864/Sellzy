import { useState } from "react";
import { Outlet } from "react-router-dom";
import Sidebar from "./Sidebar";
import Topbar from "./Topbar";

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  return (
    <div className="min-h-screen">
      <Sidebar collapsed={collapsed} />
      <div className={`transition-[margin] ${collapsed ? "ml-0" : "ml-[204px]"}`}>
        <Topbar collapsed={collapsed} onToggle={() => setCollapsed(!collapsed)} />
        <main className="p-5"><Outlet /></main>
      </div>
    </div>);
}
