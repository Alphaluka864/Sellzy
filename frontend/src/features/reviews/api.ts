import { api } from "@/lib/api";

export type ReviewStatus = "Pending" | "Approved" | "Rejected";
export type Review = { id: number; product: string; reviewer: string; rating: number; comment: string; created_at: string; status: ReviewStatus };
export type ReviewFilters = { page: number; page_size: number; search: string; status: string; rating: string };
export type ReviewPage = { items: Review[]; total: number; pages: number };
export async function getReviews(f: ReviewFilters): Promise<ReviewPage> {
  return (await api.get("/products/reviews", { params: Object.fromEntries(Object.entries(f).filter(([, v]) => v !== "")) })).data;
}
export async function setReviewStatus(id: number, status: ReviewStatus) {
  await api.patch(`/products/reviews/${id}`, { status });
}
