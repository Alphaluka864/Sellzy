import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import DataListPage, { fmtDate, Tag } from "@/components/DataListPage";
import { getStaff, ROLES, setActive, type Staff } from "./api";

function Toggle({ s }: { s: Staff }) {
  const qc = useQueryClient();
  const m = useMutation({ mutationFn: () => setActive(s.id, !s.active), onSuccess: () => qc.invalidateQueries({ queryKey: ["staff"] }) });
  return <button className="btn-outline !py-1.5" disabled={m.isPending} onClick={() => (s.active ? confirm(`Deactivate ${s.name}? They will no longer be able to sign in.`) && m.mutate() : m.mutate())}>
    {m.isError ? "Failed, retry" : s.active ? "Deactivate" : "Activate"}</button>;
}
export default function StaffPage() {
  const nav = useNavigate();
  return <DataListPage<Staff> title="Staff User" queryKey="staff" dateFilter={false} fetcher={getStaff}
    actions={<button className="btn-primary" onClick={() => nav("/staff/new")}>Add Staff</button>}
    filters={[{ key: "role", label: "Role", options: ROLES }, { key: "status", label: "Status", options: ["Active", "Inactive"] }]}
    columns={[
      { header: "Name", cell: (s) => s.name }, { header: "Email", cell: (s) => s.email }, { header: "Role", cell: (s) => s.role },
      { header: "Last login", cell: (s) => (s.last_login ? fmtDate(s.last_login) : "Never") },
      { header: "Status", cell: (s) => <Tag text={s.active ? "Active" : "Inactive"} cls={s.active ? "bg-brand-soft text-brand-dark" : "bg-slate-200 text-slate-700"} /> },
      { header: "Action", cell: (s) => <Toggle s={s} /> },
    ]} />;
}
