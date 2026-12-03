import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "@/components/layout/AppLayout";
import Placeholder from "@/pages/Placeholder";
import { NAV } from "@/config/nav";
import LoginPage from "@/features/auth/LoginPage";
import RequireAuth from "@/features/auth/RequireAuth";
const AddStockPage = lazy(() => import("@/features/stock/AddStockPage"));
const ProductViewPage = lazy(() => import("@/features/stock/ProductViewPage"));
const ProductsPage = lazy(() => import("@/features/products/ProductsPage"));
const ReviewsPage = lazy(() => import("@/features/reviews/ReviewsPage"));
const OrdersPage = lazy(() => import("@/features/orders/OrdersPage"));
const OrderDetailPage = lazy(() => import("@/features/orders/OrderDetailPage"));
const TransactionsPage = lazy(() => import("@/features/transactions/TransactionsPage"));
const CategoriesPage = lazy(() => import("@/features/categories/CategoriesPage"));
const InventoryPage = lazy(() => import("@/features/inventory/InventoryPage"));
const StaffPage = lazy(() => import("@/features/staff/StaffPage"));
const AddStaffPage = lazy(() => import("@/features/staff/AddStaffPage"));
const SalesReportsPage = lazy(() => import("@/features/reports/SalesReportsPage"));
const EarningPage = lazy(() => import("@/features/finance/EarningPage"));
const WithdrawsPage = lazy(() => import("@/features/finance/WithdrawsPage"));
const RequestWithdrawPage = lazy(() => import("@/features/finance/RequestWithdrawPage"));
const RefundsPage = lazy(() => import("@/features/finance/RefundsPage"));
const CouponsPage = lazy(() => import("@/features/coupons/CouponsPage"));
const CreateCouponPage = lazy(() => import("@/features/coupons/CreateCouponPage"));
const InboxPage = lazy(() => import("@/features/inbox/InboxPage"));
const DashboardPage = lazy(() => import("@/features/dashboard/DashboardPage"));
const NewPurchaseOrderPage = lazy(() => import("@/features/purchasing/NewPurchaseOrderPage"));
const ChangePasswordPage = lazy(() => import("@/features/auth/ChangePasswordPage"));
const StockPage = lazy(() => import("@/features/stock/StockPage"));

const routes = NAV.flatMap((g) => g.items.flatMap((i) => i.children ? i.children : i.to ? [{ to: i.to, label: i.label }] : []));

export default function App() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-slate-500">Loading…</div>}>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
      <Route element={<AppLayout />}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="/products" element={<ProductsPage key="all" scope="all" title="All Products" />} />
        <Route path="/products/drafts" element={<ProductsPage key="draft" scope="draft" title="Draft Products" />} />
        <Route path="/products/stock" element={<StockPage />} />
        <Route path="/purchase-orders/new" element={<NewPurchaseOrderPage />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/account/password" element={<ChangePasswordPage />} />
        <Route path="/inbox" element={<InboxPage />} />
        <Route path="/coupons" element={<CouponsPage />} />
        <Route path="/coupons/new" element={<CreateCouponPage />} />
        <Route path="/finance/refunds" element={<RefundsPage />} />
        <Route path="/finance/withdraws" element={<WithdrawsPage />} />
        <Route path="/finance/withdraws/new" element={<RequestWithdrawPage />} />
        <Route path="/finance/earning" element={<EarningPage />} />
        <Route path="/reports/sales" element={<SalesReportsPage />} />
        <Route path="/staff" element={<StaffPage />} />
        <Route path="/staff/new" element={<AddStaffPage />} />
        <Route path="/inventory" element={<InventoryPage />} />
        <Route path="/categories" element={<CategoriesPage />} />
        <Route path="/transactions" element={<TransactionsPage />} />
        <Route path="/orders" element={<OrdersPage />} />
        <Route path="/orders/:id" element={<OrderDetailPage />} />
        <Route path="/products/reviews" element={<ReviewsPage />} />
        <Route path="/products/stock/new" element={<AddStockPage />} />
        <Route path="/products/:id" element={<ProductViewPage />} />
        {routes.filter((r) => !["/products", "/products/drafts", "/products/stock", "/products/reviews", "/orders", "/transactions", "/categories", "/inventory", "/staff", "/reports/sales", "/finance/earning", "/finance/withdraws", "/finance/refunds", "/coupons", "/inbox", "/dashboard"].includes(r.to)).map((r) => <Route key={r.to} path={r.to} element={<Placeholder title={r.label} />} />)}
      </Route>
      </Route>
    </Routes>
    </Suspense>);
}
