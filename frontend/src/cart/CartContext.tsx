/**
 * Cart store (zustand-free, plain React context).
 * Holds cart lines + holds (Tahan/Ditahan).
 */
import React, { createContext, useCallback, useContext, useMemo, useState } from "react";
import { Product, genUuid } from "@/src/api/client";

export type CartLine = {
  product: Product;
  qty: number;
  discount: number;
  note?: string;
};

export type Hold = {
  id: string;
  label: string;
  lines: CartLine[];
  created_at: string;
};

type CartState = {
  lines: CartLine[];
  holds: Hold[];
  selectedCustomerId: string | null;
  selectedCustomerName: string | null;
  addItem: (p: Product) => void;
  setQty: (productId: string, qty: number) => void;
  removeLine: (productId: string) => void;
  setLineDiscount: (productId: string, discount: number) => void;
  clear: () => void;
  hold: (label?: string) => void;
  resume: (holdId: string) => void;
  removeHold: (holdId: string) => void;
  setCustomer: (id: string | null, name: string | null) => void;
  totals: { subtotal: number; tax: number; total: number };
};

const TAX_PCT = 11; // mirrors backend default app_config.tax.ppn_percent
const CartCtx = createContext<CartState | null>(null);

export function CartProvider({ children }: { children: React.ReactNode }) {
  const [lines, setLines] = useState<CartLine[]>([]);
  const [holds, setHolds] = useState<Hold[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState<string | null>(null);
  const [selectedCustomerName, setSelectedCustomerName] = useState<string | null>(null);

  const addItem = useCallback((p: Product) => {
    setLines((prev) => {
      const found = prev.find((l) => l.product.id === p.id);
      if (found) {
        return prev.map((l) => l.product.id === p.id ? { ...l, qty: l.qty + 1 } : l);
      }
      return [...prev, { product: p, qty: 1, discount: 0 }];
    });
  }, []);

  const setQty = useCallback((productId: string, qty: number) => {
    if (qty <= 0) {
      setLines((prev) => prev.filter((l) => l.product.id !== productId));
    } else {
      setLines((prev) => prev.map((l) => l.product.id === productId ? { ...l, qty } : l));
    }
  }, []);

  const removeLine = useCallback((productId: string) => {
    setLines((prev) => prev.filter((l) => l.product.id !== productId));
  }, []);

  const setLineDiscount = useCallback((productId: string, discount: number) => {
    setLines((prev) => prev.map((l) => l.product.id === productId ? { ...l, discount } : l));
  }, []);

  const clear = useCallback(() => {
    setLines([]);
    setSelectedCustomerId(null);
    setSelectedCustomerName(null);
  }, []);

  const hold = useCallback((label?: string) => {
    if (lines.length === 0) return;
    const newHold: Hold = {
      id: genUuid(),
      label: label ?? `Pesanan ${new Date().toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" })}`,
      lines,
      created_at: new Date().toISOString(),
    };
    setHolds((h) => [newHold, ...h]);
    setLines([]);
  }, [lines]);

  const resume = useCallback((holdId: string) => {
    const h = holds.find((x) => x.id === holdId);
    if (!h) return;
    setLines(h.lines);
    setHolds((all) => all.filter((x) => x.id !== holdId));
  }, [holds]);

  const removeHold = useCallback((holdId: string) => {
    setHolds((all) => all.filter((x) => x.id !== holdId));
  }, []);

  const setCustomer = useCallback((id: string | null, name: string | null) => {
    setSelectedCustomerId(id);
    setSelectedCustomerName(name);
  }, []);

  const totals = useMemo(() => {
    const subtotal = lines.reduce(
      (acc, l) => acc + Math.max(0, l.product.price * l.qty - l.discount),
      0,
    );
    const tax = Math.round((subtotal * TAX_PCT) / 100);
    return { subtotal, tax, total: subtotal + tax };
  }, [lines]);

  return (
    <CartCtx.Provider
      value={{
        lines, holds, selectedCustomerId, selectedCustomerName,
        addItem, setQty, removeLine, setLineDiscount, clear,
        hold, resume, removeHold, setCustomer, totals,
      }}
    >
      {children}
    </CartCtx.Provider>
  );
}

export function useCart(): CartState {
  const ctx = useContext(CartCtx);
  if (!ctx) throw new Error("useCart must be used inside CartProvider");
  return ctx;
}
