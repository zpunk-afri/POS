/**
 * Offline sales queue.
 *
 * Backing store: `@react-native-async-storage/async-storage` — which on native
 * (iOS/Android) is **SQLite-backed** under the hood, so the queue is durable
 * across app restarts and process kills. On web it falls through to
 * `localStorage` via the same API. We deliberately keep a single backend so
 * the bundle never needs to load expo-sqlite on web.
 *
 * Backend contract: when a `salesApi.create` call fails due to a network error
 * (or 5xx), the payload is enqueued. The background `flushOfflineQueue()`
 * calls `POST /api/sync/push` with `entity_type=transaction`, which the server
 * idempotently materializes using the same X-Request-Id.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";

import { syncApi } from "@/src/api/client";

export type QueuedSale = {
  id: string;              // local idempotency key (genUuid)
  payload: any;            // SaleCreateRequest body (already includes offline_id)
  created_at: string;
  attempts: number;
  last_error?: string;
};

const ASYNC_KEY = "smartpos.offline_queue.v1";

async function loadAll(): Promise<QueuedSale[]> {
  try {
    const raw = await AsyncStorage.getItem(ASYNC_KEY);
    if (!raw) return [];
    return JSON.parse(raw) as QueuedSale[];
  } catch { return []; }
}
async function saveAll(rows: QueuedSale[]): Promise<void> {
  await AsyncStorage.setItem(ASYNC_KEY, JSON.stringify(rows));
}
async function putRow(rec: QueuedSale): Promise<void> {
  const rows = await loadAll();
  const ix = rows.findIndex((r) => r.id === rec.id);
  if (ix >= 0) rows[ix] = rec; else rows.push(rec);
  await saveAll(rows);
}
async function removeRow(id: string): Promise<void> {
  const rows = await loadAll();
  await saveAll(rows.filter((r) => r.id !== id));
}

// ---------- Public API ----------
export async function enqueueSale(idempotencyKey: string, payload: any, error?: string): Promise<void> {
  await putRow({
    id: idempotencyKey,
    payload,
    created_at: new Date().toISOString(),
    attempts: 0,
    last_error: error,
  });
}

export async function pendingSalesCount(): Promise<number> {
  return (await loadAll()).length;
}

export async function listPendingSales(): Promise<QueuedSale[]> {
  return loadAll();
}

/**
 * Drain the queue by calling /sync/push. Items that respond with
 * status in ('synced','duplicate') are removed. Failures bump the
 * attempt counter and keep the row for the next pass.
 */
export async function flushOfflineQueue(): Promise<{
  pushed: number; synced: number; duplicate: number; failed: number; remaining: number;
}> {
  const rows = await loadAll();
  if (rows.length === 0) {
    return { pushed: 0, synced: 0, duplicate: 0, failed: 0, remaining: 0 };
  }
  const items = rows.map((r, ix) => ({
    id: r.id,
    entity_type: "transaction",
    seq_no: ix + 1,
    payload: r.payload,
  }));
  let synced = 0, duplicate = 0, failed = 0;
  try {
    const res = await syncApi.push(items);
    for (const result of res.results) {
      if (result.status === "synced" || result.status === "duplicate") {
        await removeRow(result.id);
        if (result.status === "synced") synced += 1; else duplicate += 1;
      } else {
        failed += 1;
        const existing = rows.find((r) => r.id === result.id);
        if (existing) {
          await putRow({ ...existing, attempts: existing.attempts + 1, last_error: result.error });
        }
      }
    }
  } catch (e: any) {
    // Network still down — increment attempts on everything; do not delete.
    for (const r of rows) {
      await putRow({ ...r, attempts: r.attempts + 1, last_error: e?.message ?? "network-error" });
    }
    failed = rows.length;
  }
  const remaining = (await loadAll()).length;
  return { pushed: rows.length, synced, duplicate, failed, remaining };
}

/** Detect a network-style error so callers can decide to enqueue instead of failing the UI. */
export function isNetworkError(e: any): boolean {
  if (!e) return false;
  if (typeof e.status === "number" && e.status >= 500) return true;
  if (typeof e.status === "number" && e.status > 0) return false;
  const msg = String(e?.message ?? e ?? "").toLowerCase();
  return (
    msg.includes("failed to fetch") ||
    msg.includes("network request failed") ||
    msg.includes("networkerror") ||
    msg.includes("load failed") ||
    msg.includes("timeout")
  );
}
