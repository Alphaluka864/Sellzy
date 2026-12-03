import { LayoutDashboard, Package, Boxes, ShoppingCart, ArrowLeftRight, Users, FileBarChart, Wallet, Banknote, Undo2, Ticket, Inbox, Layers, type LucideIcon } from "lucide-react";
export type NavItem = { label: string; to?: string; icon: LucideIcon; children?: { label: string; to: string }[]; chevron?: boolean };
export type NavGroup = { title?: string; items: NavItem[] };
export const NAV: NavGroup[] = [
  { items: [{ label: "Dashboard", to: "/dashboard", icon: LayoutDashboard }] },
  { title: "Product Management", items: [
    { label: "Manage Product", icon: Package, children: [
      { label: "All Products", to: "/products" }, { label: "Draft Products", to: "/products/drafts" },
      { label: "Stock Products", to: "/products/stock" }, { label: "Product Review", to: "/products/reviews" } ] },
    { label: "Categories & Attributes", to: "/categories", icon: Layers, chevron: true },
    { label: "Manage Inventory", to: "/inventory", icon: Boxes } ] },
  { title: "Order Management", items: [
    { label: "Orders", to: "/orders", icon: ShoppingCart, chevron: true },
    { label: "Transactions", to: "/transactions", icon: ArrowLeftRight } ] },
  { title: "User Management", items: [{ label: "Staff User", to: "/staff", icon: Users }] },
  { title: "Reports & Analytics", items: [{ label: "Sales reports", to: "/reports/sales", icon: FileBarChart }] },
  { title: "Finance Management", items: [
    { label: "Earning", to: "/finance/earning", icon: Wallet }, { label: "Withdraws", to: "/finance/withdraws", icon: Banknote },
    { label: "Refunds", to: "/finance/refunds", icon: Undo2 } ] },
  { title: "Promotional Deals", items: [{ label: "Coupon", to: "/coupons", icon: Ticket }] },
  { title: "Help & Support", items: [{ label: "Inbox", to: "/inbox", icon: Inbox }] },
];
