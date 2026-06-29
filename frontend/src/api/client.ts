/**
 * SmartPOS API client + auth state.
 * Tokens stored in secure store, tenant_id in regular storage.
 * Backend base URL comes from EXPO_PUBLIC_BACKEND_URL (production-safe).
 */
import { storage } from "@/src/utils/storage";

const BASE_URL = process.env.EXPO_PUBLIC_BACKEND_URL ?? "";
const API = `${BASE_URL}/api`;

export const ACCESS_TOKEN_KEY = "smartpos.access_token";
export const REFRESH_TOKEN_KEY = "smartpos.refresh_token";
export const USER_KEY = "smartpos.user";
export const DEVICE_UID_KEY = "smartpos.device_uid";

export type ApiUser = {
  id: string;
  username: string;
  full_name: string;
  outlet_id: string | null;
  outlet_name: string | null;
  has_pin: boolean;
};

export type ApiTokens = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
};

export type Envelope<T> = {
  success: boolean;
  data: T;
  meta?: { page: number; per_page: number; total: number; total_pages: number } | null;
  message: string;
  request_id?: string | null;
};

export type ApiErrorShape = {
  success: false;
  error: { code: string; message: string; details: { field: string; message: string }[] };
};

export class ApiError extends Error {
  code: string;
  status: number;
  details: { field: string; message: string }[];
  constructor(status: number, code: string, message: string, details: any[] = []) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export type Category = { id: string; code: string; name: string; icon: string | null; sort_order: number };

export type Product = {
  id: string;
  category_id: string | null;
  sku: string;
  barcode: string | null;
  name: string;
  price: number;
  uom: string;
  tax_class: string;
  image_emoji: string | null;
  is_best_seller: boolean;
  is_active: boolean;
  stock_available: number | null;
};

export type Shift = {
  id: string;
  outlet_id: string;
  user_id: string;
  opening_float: number;
  expected: number;
  counted: number;
  variance: number;
  status: string;
  opened_at: string;
  closed_at: string | null;
};

export type Sale = {
  id: string;
  offline_id: string;
  receipt_no: string;
  outlet_id: string;
  shift_id: string;
  cashier_id: string;
  customer_id: string | null;
  subtotal: number;
  discount_total: number;
  tax_total: number;
  total: number;
  paid_total: number;
  change_amount: number;
  tax_mode: string;
  status: string;
  created_at: string;
  items: {
    id: string;
    product_id: string;
    product_name: string;
    qty: number;
    unit_price: number;
    discount: number;
    line_total: number;
    note: string | null;
  }[];
  payments: {
    id: string;
    method: string;
    amount: number;
    reference_no: string | null;
    qr_content: string | null;
    settlement_status: string;
    paid_at: string;
  }[];
};

export type DashboardSummary = {
  sales_today_total: number;
  sales_today_count: number;
  sales_yesterday_total: number;
  growth_percent: number;
  shift_status: string | null;
  shift_opened_at: string | null;
  shift_opening_float: number | null;
  sync_pending: number;
  top_products: { product_id: string; name: string; qty: number; revenue: number }[];
};

export type Customer = {
  id: string;
  name: string;
  phone: string | null;
  email: string | null;
  notes: string | null;
  is_provisional: boolean;
};

// ---------- Helpers ----------
function genUuid(): string {
  // RFC 4122 v4 quasi-uuid (good enough for idempotency keys / offline ids).
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

async function ensureDeviceUid(): Promise<string> {
  let uid = await storage.getItem<string>(DEVICE_UID_KEY, "");
  if (!uid) {
    uid = `dev-${genUuid()}`;
    await storage.setItem(DEVICE_UID_KEY, uid);
  }
  return uid;
}

async function getAccessToken(): Promise<string | null> {
  return storage.secureGet<string>(ACCESS_TOKEN_KEY, "");
}

async function getRefreshToken(): Promise<string | null> {
  return storage.secureGet<string>(REFRESH_TOKEN_KEY, "");
}

async function setTokens(tokens: ApiTokens): Promise<void> {
  await storage.secureSet(ACCESS_TOKEN_KEY, tokens.access_token);
  await storage.secureSet(REFRESH_TOKEN_KEY, tokens.refresh_token);
}

async function clearTokens(): Promise<void> {
  // Keep USER_KEY so the next login screen can pivot to PIN keypad with the
  // cached user. Tokens are sensitive and must be wiped; the cached user
  // (id/name/has_pin) is non-sensitive UI state. Use forgetAccount() for a
  // full account switch.
  await storage.secureRemove(ACCESS_TOKEN_KEY);
  await storage.secureRemove(REFRESH_TOKEN_KEY);
}

async function forgetAccount(): Promise<void> {
  await storage.secureRemove(ACCESS_TOKEN_KEY);
  await storage.secureRemove(REFRESH_TOKEN_KEY);
  await storage.removeItem(USER_KEY);
}

async function request<T>(
  method: string,
  path: string,
  body?: any,
  extraHeaders: Record<string, string> = {},
  withAuth = true,
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-Request-Id": extraHeaders["X-Request-Id"] ?? genUuid(),
    "X-Device-Id": await ensureDeviceUid(),
    ...extraHeaders,
  };
  if (withAuth) {
    const token = await getAccessToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(`${API}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const json = await res.json().catch(() => null);
  if (!res.ok || !json || json.success === false) {
    const err = json?.error ?? { code: "UNKNOWN", message: `HTTP ${res.status}` };
    throw new ApiError(res.status, err.code, err.message, err.details ?? []);
  }
  return (json as Envelope<T>).data;
}

// ---------- Auth ----------
export const authApi = {
  async login(username: string, password: string) {
    const device_uid = await ensureDeviceUid();
    const data = await request<{ user: ApiUser; tokens: ApiTokens }>(
      "POST", "/auth/login", { username, password, device_uid }, {}, false,
    );
    await setTokens(data.tokens);
    await storage.setItem(USER_KEY, JSON.stringify(data.user));
    return data;
  },

  async pinVerify(user_id: string, pin: string) {
    const data = await request<{ user: ApiUser; tokens: ApiTokens }>(
      "POST", "/auth/pin/verify", { user_id, pin }, {}, false,
    );
    await setTokens(data.tokens);
    await storage.setItem(USER_KEY, JSON.stringify(data.user));
    return data;
  },

  async logout() {
    const refresh_token = await getRefreshToken();
    try {
      await request("POST", "/auth/logout", { refresh_token });
    } catch {
      // Ignore; just clear local state
    }
    await clearTokens();
  },

  async me(): Promise<ApiUser> {
    return request<ApiUser>("GET", "/auth/me");
  },

  async getCachedUser(): Promise<ApiUser | null> {
    const raw = await storage.getItem<string>(USER_KEY, "");
    if (!raw) return null;
    try { return JSON.parse(raw) as ApiUser; } catch { return null; }
  },

  async clearLocal(): Promise<void> {
    await forgetAccount();
  },
  async forgetAccount(): Promise<void> {
    await forgetAccount();
  },
};

// ---------- Catalog ----------
export const catalogApi = {
  async listProducts(opts: { q?: string; category_id?: string; per_page?: number } = {}): Promise<Product[]> {
    const params = new URLSearchParams();
    if (opts.q) params.set("q", opts.q);
    if (opts.category_id) params.set("category_id", opts.category_id);
    params.set("per_page", String(opts.per_page ?? 100));
    return request<Product[]>("GET", `/products?${params.toString()}`);
  },
  async listCategories(): Promise<Category[]> {
    return request<Category[]>("GET", "/categories");
  },
};

// ---------- Shift ----------
export const shiftApi = {
  async open(outlet_id: string, opening_float: number): Promise<Shift> {
    return request<Shift>("POST", "/sales/shifts/open", { outlet_id, opening_float });
  },
  async close(shift_id: string, counted: number): Promise<Shift> {
    return request<Shift>("POST", `/sales/shifts/${shift_id}/close`, { counted });
  },
  async active(): Promise<Shift | null> {
    return request<Shift | null>("GET", "/sales/shifts/active");
  },
  async cashIn(shift_id: string, amount: number, note?: string) {
    return request("POST", `/sales/shifts/${shift_id}/cash-in`, { amount, note });
  },
  async cashOut(shift_id: string, amount: number, note?: string) {
    return request("POST", `/sales/shifts/${shift_id}/cash-out`, { amount, note });
  },
};

// ---------- Sales ----------
export const salesApi = {
  async create(payload: any, idempotencyKey: string): Promise<Sale> {
    return request<Sale>("POST", "/sales/transactions", payload, { "X-Request-Id": idempotencyKey });
  },
  async list(page = 1, per_page = 20): Promise<{ items: Sale[]; meta: any }> {
    const url = `/sales/transactions?page=${page}&per_page=${per_page}`;
    // Use raw fetch to capture meta
    const token = await getAccessToken();
    const res = await fetch(`${API}${url}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const json = await res.json();
    return { items: json.data, meta: json.meta };
  },
  async get(id: string): Promise<Sale> {
    return request<Sale>("GET", `/sales/transactions/${id}`);
  },
};

// ---------- Customer ----------
export const customerApi = {
  async list(q?: string): Promise<Customer[]> {
    const url = q ? `/customers?q=${encodeURIComponent(q)}` : "/customers";
    return request<Customer[]>("GET", url);
  },
  async create(body: { name: string; phone?: string; email?: string }): Promise<Customer> {
    return request<Customer>("POST", "/customers", body);
  },
};

// ---------- Dashboard ----------
export const dashboardApi = {
  async summary(): Promise<DashboardSummary> {
    return request<DashboardSummary>("GET", "/reports/sales/summary");
  },
};

// ---------- Payment ----------
export const paymentApi = {
  async createQris(amount: number) {
    return request<{ reference_no: string; qr_content: string; amount: number; status: string }>(
      "POST", "/payments/qris", { amount },
    );
  },
};

// ---------- Sync ----------
export const syncApi = {
  async push(items: { id: string; entity_type: string; seq_no: number; payload: any }[]) {
    return request<{ results: { id: string; status: string; server_id?: string; error?: string }[] }>(
      "POST", "/sync/push", { items },
    );
  },
};

export { genUuid };
