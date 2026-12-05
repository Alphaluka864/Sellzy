import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { api } from "@/lib/api";
import InventoryPage from "@/features/inventory/InventoryPage";
import { adjust, type InventoryRow } from "@/features/inventory/api";
import ProductViewPage from "@/features/stock/ProductViewPage";
import StockTable from "@/features/stock/StockTable";
import SummaryCards from "@/features/stock/SummaryCards";
import type { StockRow } from "@/features/stock/api";

vi.mock("@/lib/api", () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
  },
}));

const warehouse = { id: 8, name: "Main warehouse" };

function inventoryRow(overrides: Partial<InventoryRow> = {}): InventoryRow {
  return {
    id: 27,
    product: "Widget",
    sku: "SKU-00027",
    warehouse: warehouse.name,
    on_hand: 10,
    reserved: 2,
    available: 8,
    reorder_level: 3,
    inventory_status: "verified",
    ...overrides,
  };
}

function stockRow(overrides: Partial<StockRow> = {}): StockRow {
  return {
    id: "#27",
    name: "Widget",
    category: "Tools",
    price: 12,
    quantity: 10,
    stock_level: "available",
    inventory_status: "verified",
    warehouse: warehouse.name,
    seller: "Seller",
    updated_at: "2026-01-01T00:00:00+00:00",
    status: "Published",
    ...overrides,
  };
}

function configureInventory(rows: InventoryRow[]) {
  vi.mocked(api.get).mockImplementation(async (url) => {
    const data = url === "/warehouses"
      ? [warehouse]
      : { items: rows, total: rows.length, pages: 1 };
    return { data } as never;
  });
  vi.mocked(api.post).mockResolvedValue({ data: {} } as never);
  vi.mocked(api.patch).mockResolvedValue({ data: {} } as never);
}

function renderWithQueryClient(ui: React.ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

function setIdempotencyKeys(...keys: string[]) {
  const randomUUID = vi.fn();
  for (const key of keys) randomUUID.mockReturnValueOnce(key);
  vi.stubGlobal("crypto", { randomUUID });
  return randomUUID;
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

test("adjust sends the ledger-backed POST contract without a client payload hash", async () => {
  const request = {
    warehouse_id: warehouse.id,
    quantity_delta: -2,
    reason: "Cycle count",
  };
  vi.mocked(api.post).mockResolvedValue({ data: {} } as never);

  await adjust(27, request, "stable-key");

  expect(api.post).toHaveBeenCalledWith(
    "/inventory/27/adjustments",
    request,
    { headers: { "Idempotency-Key": "stable-key" } },
  );
  expect(api.patch).not.toHaveBeenCalled();
});

test("adjustment retries reuse their key and a new adjustment gets a new key", async () => {
  configureInventory([inventoryRow()]);
  setIdempotencyKeys("retry-key", "new-adjustment-key");
  vi.mocked(api.post)
    .mockRejectedValueOnce(new Error("temporary network failure"))
    .mockResolvedValueOnce({ data: {} } as never)
    .mockResolvedValueOnce({ data: {} } as never);
  renderWithQueryClient(<InventoryPage />);

  fireEvent.click(await screen.findByRole("button", { name: "Adjust" }));
  fireEvent.change(screen.getByRole("spinbutton", { name: "Quantity change" }), {
    target: { value: "-2" },
  });
  fireEvent.change(screen.getByRole("textbox", { name: "Adjustment reason" }), {
    target: { value: "Cycle count" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save adjustment" }));
  fireEvent.click(await screen.findByRole("button", { name: "Retry adjustment" }));

  await waitFor(() => expect(api.post).toHaveBeenCalledTimes(2));
  expect(api.post).toHaveBeenNthCalledWith(
    1,
    "/inventory/27/adjustments",
    { warehouse_id: warehouse.id, quantity_delta: -2, reason: "Cycle count" },
    { headers: { "Idempotency-Key": "retry-key" } },
  );
  expect(vi.mocked(api.post).mock.calls[0][2]).toEqual(vi.mocked(api.post).mock.calls[1][2]);

  fireEvent.click(await screen.findByRole("button", { name: "Adjust" }));
  fireEvent.change(screen.getByRole("spinbutton", { name: "Quantity change" }), {
    target: { value: "3" },
  });
  fireEvent.change(screen.getByRole("textbox", { name: "Adjustment reason" }), {
    target: { value: "Restock" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save adjustment" }));
  await waitFor(() => expect(api.post).toHaveBeenCalledTimes(3));
  expect(vi.mocked(api.post).mock.calls[2][2]).toEqual({
    headers: { "Idempotency-Key": "new-adjustment-key" },
  });
});

test("HTTP 409 explains the adjustment was not accepted as a new operation", async () => {
  configureInventory([inventoryRow()]);
  setIdempotencyKeys("conflict-key");
  const conflict = Object.assign(new Error("conflict"), {
    isAxiosError: true,
    response: { status: 409 },
  });
  vi.mocked(api.post).mockRejectedValueOnce(conflict);
  renderWithQueryClient(<InventoryPage />);

  fireEvent.click(await screen.findByRole("button", { name: "Adjust" }));
  fireEvent.change(screen.getByRole("spinbutton", { name: "Quantity change" }), {
    target: { value: "1" },
  });
  fireEvent.change(screen.getByRole("textbox", { name: "Adjustment reason" }), {
    target: { value: "Cycle count" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save adjustment" }));

  expect((await screen.findByRole("alert")).textContent).toContain(
    "not accepted as a new operation",
  );
});

test("inventory page distinguishes verified zero from missing and unverified stock", async () => {
  configureInventory([
    inventoryRow({
      product: "Verified zero",
      on_hand: 0,
      reserved: 0,
      available: 0,
    }),
    inventoryRow({
      id: 28,
      product: "Missing projection",
      on_hand: null,
      reserved: null,
      available: null,
      reorder_level: null,
      inventory_status: "missing",
    }),
    inventoryRow({
      id: 29,
      product: "Quarantined product",
      on_hand: null,
      reserved: null,
      available: null,
      reorder_level: null,
      inventory_status: "quarantined",
    }),
    inventoryRow({
      id: 30,
      product: "Unreconciled product",
      on_hand: null,
      reserved: null,
      available: null,
      reorder_level: null,
      inventory_status: "unreconciled",
    }),
    inventoryRow({
      id: 31,
      product: "Future status",
      on_hand: null,
      reserved: null,
      available: null,
      reorder_level: null,
      inventory_status: "toString" as InventoryRow["inventory_status"],
    }),
  ]);
  renderWithQueryClient(<InventoryPage />);

  expect(await screen.findByText("Verified zero")).toBeTruthy();
  const zeroRow = screen.getByText("Verified zero").closest("tr");
  expect(zeroRow).toBeTruthy();
  expect(within(zeroRow as HTMLTableRowElement).getAllByText("0 pcs")).toHaveLength(2);
  expect(within(zeroRow as HTMLTableRowElement).getByText("Out of Stock")).toBeTruthy();

  const missingRow = screen.getByText("Missing projection").closest("tr");
  const quarantinedRow = screen.getByText("Quarantined product").closest("tr");
  const unreconciledRow = screen.getByText("Unreconciled product").closest("tr");
  const futureRow = screen.getByText("Future status").closest("tr");
  expect(within(missingRow as HTMLTableRowElement).getByText("Missing inventory")).toBeTruthy();
  expect(within(missingRow as HTMLTableRowElement).getAllByText("Unavailable").length).toBeGreaterThan(0);
  expect(within(missingRow as HTMLTableRowElement).queryByText("0 pcs")).toBeNull();
  expect(within(quarantinedRow as HTMLTableRowElement).getByText("Quarantined")).toBeTruthy();
  expect(within(unreconciledRow as HTMLTableRowElement).getByText("Unreconciled")).toBeTruthy();
  expect(within(futureRow as HTMLTableRowElement).getByText("Unknown inventory status (toString)")).toBeTruthy();
});

test("StockTable renders unavailable and unfamiliar stock levels safely", () => {
  const rows = [
    stockRow({
      name: "Missing product",
      quantity: null,
      stock_level: "unavailable",
      inventory_status: "missing",
    }),
    stockRow({
      id: "#28",
      name: "Unreconciled product",
      quantity: null,
      stock_level: "toString" as StockRow["stock_level"],
      inventory_status: "unreconciled",
    }),
  ];

  render(
    <MemoryRouter>
      <StockTable rows={rows} selected={new Set()} onToggle={vi.fn()} onToggleAll={vi.fn()} />
    </MemoryRouter>,
  );

  expect(screen.getAllByText("Unavailable")).toHaveLength(2);
  expect(screen.getAllByText("Inventory unavailable")).toHaveLength(2);
  expect(screen.getByText("Missing inventory")).toBeTruthy();
  expect(screen.getByText("Unreconciled")).toBeTruthy();
});

test("product detail renders nullable quantity and inventory state", async () => {
  const product = stockRow({
    quantity: null,
    stock_level: "unavailable",
    inventory_status: "quarantined",
  });
  vi.mocked(api.get).mockResolvedValue({ data: product } as never);
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/products/27"]}>
        <Routes>
          <Route path="/products/:id" element={<ProductViewPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

  expect(await screen.findAllByText("Unavailable")).not.toHaveLength(0);
  expect(screen.getByText("Inventory unavailable")).toBeTruthy();
  expect(screen.getByText("Quarantined")).toBeTruthy();
});

test("stock summary shows all projection status counts", () => {
  render(
    <SummaryCards
      data={{
        total: 4,
        in_stock: 0,
        low_stock: 0,
        out_of_stock: 1,
        verified: 1,
        missing: 1,
        quarantined: 1,
        unreconciled: 1,
      }}
    />,
  );

  expect(screen.getByText("Verified:")).toBeTruthy();
  expect(screen.getByText("Missing:")).toBeTruthy();
  expect(screen.getByText("Quarantined:")).toBeTruthy();
  expect(screen.getByText("Unreconciled:")).toBeTruthy();
});
