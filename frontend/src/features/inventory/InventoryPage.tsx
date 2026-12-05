import axios from "axios";
import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import DataListPage, { Tag } from "@/components/DataListPage";
import {
  adjust,
  getInventory,
  getWarehouses,
  type InventoryRow,
  type InventoryStatus,
} from "./api";

type InventoryState = { label: string; className: string };
type VerifiedInventoryRow = InventoryRow & {
  inventory_status: "verified";
  on_hand: number;
  reserved: number;
  available: number;
  reorder_level: number;
};

function inventoryState(row: InventoryRow): InventoryState {
  if (row.inventory_status !== "verified") {
    const states: Record<InventoryStatus, InventoryState> = {
      verified: { label: "Verified", className: "bg-green-100 text-green-800" },
      missing: { label: "Missing inventory", className: "bg-slate-200 text-slate-700" },
      quarantined: { label: "Quarantined", className: "bg-red-100 text-red-700" },
      unreconciled: { label: "Unreconciled", className: "bg-amber-100 text-amber-800" },
    };
    if (Object.prototype.hasOwnProperty.call(states, row.inventory_status)) {
      return states[row.inventory_status];
    }
    return {
      label: `Unknown inventory status (${String(row.inventory_status)})`,
      className: "bg-slate-200 text-slate-700",
    };
  }

  if (!hasVerifiedQuantities(row)) {
    return {
      label: "Verified (details unavailable)",
      className: "bg-slate-200 text-slate-700",
    };
  }
  if (row.available <= 0) {
    return { label: "Out of Stock", className: "bg-red-100 text-red-700" };
  }
  if (row.available <= row.reorder_level) {
    return { label: "Low", className: "bg-amber-100 text-amber-800" };
  }
  return { label: "Healthy", className: "bg-brand-soft text-brand-dark" };
}

function hasVerifiedQuantities(row: InventoryRow): row is VerifiedInventoryRow {
  return (
    row.inventory_status === "verified" &&
    row.on_hand !== null &&
    row.reserved !== null &&
    row.available !== null &&
    row.reorder_level !== null
  );
}

function adjustmentErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error) && error.response?.status === 409) {
    return "Conflict: this adjustment was not accepted as a new operation. Refresh inventory and review the balance before submitting a new adjustment.";
  }
  return "Adjustment failed. Check the quantity and reason, then retry.";
}

function Adjust({ row, warehouseId }: { row: InventoryRow; warehouseId: number }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [delta, setDelta] = useState("");
  const [reason, setReason] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const attempt = useRef<{ fingerprint: string; key: string } | null>(null);
  const pending = useRef(false);

  const save = useMutation({
    mutationFn: (request: {
      quantityDelta: number;
      reason: string;
      idempotencyKey: string;
    }) =>
      adjust(
        row.id,
        {
          warehouse_id: warehouseId,
          quantity_delta: request.quantityDelta,
          reason: request.reason,
        },
        request.idempotencyKey,
      ),
    onSuccess: () => {
      attempt.current = null;
      setOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["stock"] });
      void queryClient.invalidateQueries({ queryKey: ["stock-summary"] });
      void queryClient.invalidateQueries({ queryKey: ["product", String(row.id)] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onSettled: () => {
      pending.current = false;
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;

    const quantityDelta = Number(delta);
    const normalizedReason = reason.trim();
    if (!Number.isSafeInteger(quantityDelta) || quantityDelta === 0) {
      setFormError("Enter a non-zero whole-number change.");
      return;
    }
    if (normalizedReason.length < 3 || normalizedReason.length > 255) {
      setFormError("Enter a reason between 3 and 255 characters.");
      return;
    }

    const fingerprint = JSON.stringify([
      row.id,
      warehouseId,
      quantityDelta,
      normalizedReason,
    ]);
    if (attempt.current?.fingerprint !== fingerprint) {
      attempt.current = { fingerprint, key: globalThis.crypto.randomUUID() };
    }

    setFormError(null);
    pending.current = true;
    save.mutate({
      quantityDelta,
      reason: normalizedReason,
      idempotencyKey: attempt.current.key,
    });
  }

  function closeForm() {
    attempt.current = null;
    setOpen(false);
    setDelta("");
    setReason("");
    setFormError(null);
    save.reset();
  }

  if (!open) {
    return (
      <button
        className="btn-outline !py-1.5"
        onClick={() => {
          setDelta("");
          setReason("");
          setFormError(null);
          save.reset();
          setOpen(true);
        }}
      >
        Adjust
      </button>
    );
  }

  return (
    <form onSubmit={submit} className="min-w-64 space-y-2 py-2">
      <p className="text-xs text-slate-600">
        Enter a change, not a new total. Positive adds stock; negative removes it.
      </p>
      <label className="block text-xs font-semibold">
        Quantity change (pcs)
        <input
          type="number"
          step="1"
          required
          autoFocus
          value={delta}
          onChange={(event) => setDelta(event.target.value)}
          aria-label="Quantity change"
          className="mt-1 h-8 w-full rounded-md border border-slate-300 px-2 text-sm"
        />
      </label>
      <label className="block text-xs font-semibold">
        Reason
        <input
          type="text"
          minLength={3}
          maxLength={255}
          required
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          aria-label="Adjustment reason"
          className="mt-1 h-8 w-full rounded-md border border-slate-300 px-2 text-sm"
        />
      </label>
      {formError && <p role="alert" className="text-xs text-red-700">{formError}</p>}
      {save.isError && (
        <p role="alert" className="text-xs text-red-700">
          {adjustmentErrorMessage(save.error)}
        </p>
      )}
      <div className="flex items-center gap-2">
        <button disabled={save.isPending} className="btn-primary !py-1.5">
          {save.isPending ? "Saving…" : save.isError ? "Retry adjustment" : "Save adjustment"}
        </button>
        <button
          type="button"
          disabled={save.isPending}
          className="btn-outline !py-1.5"
          onClick={closeForm}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}

export default function InventoryPage() {
  const warehouses = useQuery({ queryKey: ["warehouses"], queryFn: getWarehouses });
  const warehouseIds = new Map(
    (warehouses.data ?? []).map((warehouse) => [warehouse.name, warehouse.id]),
  );

  return (
    <>
      {warehouses.isError && (
        <p role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">
          Could not load warehouses. Inventory adjustments are unavailable.
        </p>
      )}
      <DataListPage<InventoryRow>
        title="Manage Inventory"
        queryKey="inventory"
        dateFilter={false}
        fetcher={getInventory}
        filters={[
          {
            key: "warehouse",
            label: "Warehouse",
            options: (warehouses.data ?? []).map((warehouse) => warehouse.name),
          },
        ]}
        columns={[
          { header: "Product", cell: (row) => row.product },
          { header: "SKU", cell: (row) => row.sku },
          { header: "Warehouse", cell: (row) => row.warehouse },
          {
            header: "On hand",
            cell: (row) => row.on_hand === null ? "Unavailable" : `${row.on_hand} pcs`,
          },
          {
            header: "Reserved",
            cell: (row) => row.reserved === null ? "Unavailable" : row.reserved,
          },
          {
            header: "Available",
            cell: (row) => row.inventory_status !== "verified" || row.available === null
              ? "Unavailable"
              : `${row.available} pcs`,
          },
          {
            header: "Reorder level",
            cell: (row) => row.reorder_level === null ? "Unavailable" : row.reorder_level,
          },
          {
            header: "Inventory status",
            cell: (row) => {
              const state = inventoryState(row);
              return <Tag text={state.label} cls={state.className} />;
            },
          },
          {
            header: "Action",
            cell: (row) => {
              if (!hasVerifiedQuantities(row)) return "Not adjustable";
              const warehouseId = warehouseIds.get(row.warehouse);
              if (warehouseId === undefined) {
                return warehouses.isLoading ? "Loading warehouse…" : "Warehouse unavailable";
              }
              return <Adjust row={row} warehouseId={warehouseId} />;
            },
          },
        ]}
      />
    </>
  );
}
