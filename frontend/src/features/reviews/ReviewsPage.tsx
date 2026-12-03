import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, Star } from "lucide-react";
import Pagination from "@/features/stock/Pagination";
import { Pill } from "@/features/stock/StockPage";
import { getReviews, setReviewStatus, type ReviewFilters, type ReviewStatus } from "./api";

const tone: Record<ReviewStatus, string> = { Pending: "bg-amber-100 text-amber-800", Approved: "bg-brand-soft text-brand-dark", Rejected: "bg-red-100 text-red-700" };
const init: ReviewFilters = { page: 1, page_size: 10, search: "", status: "", rating: "" };

export default function ReviewsPage() {
  const qc = useQueryClient();
  const [f, setF] = useState<ReviewFilters>(init);
  const set = (p: Partial<ReviewFilters>) => setF((o) => ({ ...o, page: 1, ...p }));
  const list = useQuery({ queryKey: ["reviews", f], queryFn: () => getReviews(f), placeholderData: keepPreviousData });
  const act = useMutation({ mutationFn: (a: { id: number; s: ReviewStatus }) => setReviewStatus(a.id, a.s), onSuccess: () => qc.invalidateQueries({ queryKey: ["reviews"] }) });
  const rows = list.data?.items ?? [];

  return (
    <section className="rounded-2xl bg-white p-5 shadow-sm">
      <h1 className="mb-5 text-lg font-bold text-slate-900">Product Review</h1>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <label className="relative w-[220px]"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input value={f.search} onChange={(e) => set({ search: e.target.value })} placeholder="Search..." aria-label="Search reviews"
            className="h-9 w-full rounded-full border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm outline-none focus:border-brand" /></label>
        <div className="flex gap-2.5">
          <Pill label="Rating" value={f.rating} onChange={(v) => set({ rating: v })}>{[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n} stars</option>)}</Pill>
          <Pill label="Status" value={f.status} onChange={(v) => set({ status: v })}><option>Pending</option><option>Approved</option><option>Rejected</option></Pill>
        </div>
      </div>
      {list.isError && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not load reviews. Check that the API is running and that you are signed in.</p>}
      {act.isError && <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">Could not update that review. Try again.</p>}
      <div className={`overflow-x-auto ${list.isFetching ? "opacity-60" : ""}`}>
        <table className="w-full min-w-[900px] text-left text-[13px]">
          <thead><tr className="bg-slate-100 text-slate-700">{["Product", "Reviewer", "Rating", "Review", "Date", "Status", "Action"].map((h, i) => <th key={h} className={`px-3 py-3 font-semibold ${i === 0 ? "rounded-l" : ""} ${i === 6 ? "rounded-r text-center" : ""}`}>{h}</th>)}</tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id} className="border-b border-slate-100">
              <td className="px-3 py-3.5">{r.product}</td><td className="px-3">{r.reviewer}</td>
              <td className="px-3"><span className="flex" role="img" aria-label={`${r.rating} out of 5`}>{[1, 2, 3, 4, 5].map((n) => <Star key={n} size={14} className={n <= r.rating ? "fill-amber-400 text-amber-400" : "text-slate-300"} />)}</span></td>
              <td className="max-w-[280px] px-3 text-slate-600">{r.comment}</td>
              <td className="whitespace-nowrap px-3">{new Date(r.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</td>
              <td className="px-3"><span className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${tone[r.status]}`}>{r.status}</span></td>
              <td className="px-3"><span className="flex justify-center gap-2">
                <button className="btn-primary !py-1.5 disabled:opacity-40" disabled={r.status === "Approved" || act.isPending} onClick={() => act.mutate({ id: r.id, s: "Approved" })}>Approve</button>
                <button className="btn-outline !py-1.5 disabled:opacity-40" disabled={r.status === "Rejected" || act.isPending} onClick={() => act.mutate({ id: r.id, s: "Rejected" })}>Reject</button></span></td>
            </tr>))}</tbody>
        </table>
        {rows.length === 0 && <p className="py-16 text-center text-slate-500">No reviews match these filters.</p>}
      </div>
      <Pagination page={f.page} pages={list.data?.pages ?? 1} onChange={(page) => setF({ ...f, page })} />
    </section>);
}
