/** POS / Sales screen — eAZE-style 3-pane (categories + grid + cart rail). */
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator, FlatList, KeyboardAvoidingView, Modal, Platform, Pressable,
  ScrollView, StyleSheet, Text, TextInput, View, useWindowDimensions,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { SafeAreaView } from "react-native-safe-area-context";
import { useFocusEffect } from "expo-router";

import { useTheme, palette, radius, spacing } from "@/src/theme/theme";
import { catalogApi, Category, Product, salesApi, shiftApi, Shift, Sale, genUuid, paymentApi } from "@/src/api/client";
import { useCart } from "@/src/cart/CartContext";
import { useAuth } from "@/src/auth/AuthContext";
import { formatRp } from "@/src/utils/format";
import { printReceipt, shareReceipt, methodLabel } from "@/src/utils/receipt";
import { enqueueSale, isNetworkError, pendingSalesCount, flushOfflineQueue } from "@/src/utils/offline-queue";

type PayMethod = "cash" | "qris" | "split";
type SplitMethod = "cash" | "qris" | "transfer" | "ewallet";
const SPLIT_METHODS: { key: SplitMethod; label: string; icon: any }[] = [
  { key: "cash", label: "Tunai", icon: "cash-outline" },
  { key: "qris", label: "QRIS", icon: "qr-code-outline" },
  { key: "transfer", label: "Transfer", icon: "swap-horizontal-outline" },
  { key: "ewallet", label: "E-Wallet", icon: "wallet-outline" },
];

export default function SalesScreen() {
  const theme = useTheme();
  const { user } = useAuth();
  const { lines, holds, addItem, setQty, removeLine, totals, clear, hold, resume, removeHold, selectedCustomerName, setCustomer } = useCart();
  const { width } = useWindowDimensions();
  const isTablet = width >= 900;

  const [search, setSearch] = useState("");
  const [categories, setCategories] = useState<Category[]>([]);
  const [selectedCat, setSelectedCat] = useState<string | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [shift, setShift] = useState<Shift | null>(null);

  const [showHolds, setShowHolds] = useState(false);
  const [showPayment, setShowPayment] = useState(false);
  const [lastSale, setLastSale] = useState<Sale | null>(null);
  const [pendingCount, setPendingCount] = useState<number>(0);
  const [syncing, setSyncing] = useState(false);
  const [offlineToast, setOfflineToast] = useState<string | null>(null);

  const refreshPending = useCallback(async () => {
    setPendingCount(await pendingSalesCount());
  }, []);

  const loadCatalog = useCallback(async () => {
    setLoading(true);
    try {
      const [cats, prods, activeShift] = await Promise.all([
        catalogApi.listCategories(),
        catalogApi.listProducts({ per_page: 100 }),
        shiftApi.active(),
      ]);
      setCategories(cats);
      setProducts(prods);
      setShift(activeShift);
    } catch (e) {
      console.warn("catalog load failed", e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadCatalog(); }, [loadCatalog]);
  useFocusEffect(useCallback(() => { shiftApi.active().then(setShift).catch(() => {}); refreshPending(); }, [refreshPending]));

  // Periodic auto-flush of the offline queue while sales screen is mounted.
  useEffect(() => {
    refreshPending();
    const t = setInterval(async () => {
      const n = await pendingSalesCount();
      if (n > 0) {
        await flushOfflineQueue().catch(() => {});
        await refreshPending();
      }
    }, 30000);
    return () => clearInterval(t);
  }, [refreshPending]);

  async function manualSync() {
    if (syncing) return;
    setSyncing(true);
    setOfflineToast(null);
    try {
      const r = await flushOfflineQueue();
      await refreshPending();
      if (r.pushed === 0) setOfflineToast("Tidak ada antrian");
      else if (r.remaining === 0) setOfflineToast(`Berhasil sync ${r.synced + r.duplicate} pesanan`);
      else setOfflineToast(`${r.synced + r.duplicate} sync, ${r.remaining} masih offline`);
    } finally {
      setSyncing(false);
    }
  }

  const filteredProducts = useMemo(() => {
    const q = search.trim().toLowerCase();
    return products.filter((p) => {
      const matchCat = !selectedCat || p.category_id === selectedCat;
      const matchQ = !q || p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q) || (p.barcode ?? "").includes(q);
      return matchCat && matchQ && p.is_active;
    });
  }, [products, selectedCat, search]);

  function onProductPress(p: Product) {
    if (p.stock_available !== null && p.stock_available <= 0) return;
    addItem(p);
  }

  async function ensureShift(): Promise<Shift | null> {
    if (shift) return shift;
    if (!user?.outlet_id) return null;
    try {
      const opened = await shiftApi.open(user.outlet_id, 500000);
      setShift(opened);
      return opened;
    } catch {
      return null;
    }
  }

  async function submitPayment(method: PayMethod, splits: Record<SplitMethod, number>, references: Record<SplitMethod, string | undefined>) {
    const s = await ensureShift();
    if (!s) return;
    const payments: { method: string; amount: number; reference_no?: string }[] = [];
    if (method === "cash") {
      if (splits.cash > 0) payments.push({ method: "cash", amount: splits.cash });
    } else if (method === "qris") {
      if (splits.qris > 0) {
        const qris = await paymentApi.createQris(splits.qris).catch(() => null);
        payments.push({ method: "qris", amount: splits.qris, reference_no: qris?.reference_no });
      }
    } else {
      // split: include all non-zero
      for (const m of ["cash", "qris", "transfer", "ewallet"] as SplitMethod[]) {
        const amt = splits[m];
        if (amt <= 0) continue;
        if (m === "qris") {
          const qris = await paymentApi.createQris(amt).catch(() => null);
          payments.push({ method: "qris", amount: amt, reference_no: qris?.reference_no });
        } else if (m === "cash") {
          payments.push({ method: "cash", amount: amt });
        } else {
          payments.push({ method: m, amount: amt, reference_no: references[m] || undefined });
        }
      }
    }
    const offline_id = genUuid();
    const idem = genUuid();
    const payload = {
      offline_id,
      outlet_id: user!.outlet_id,
      shift_id: s.id,
      items: lines.map((l) => ({
        product_id: l.product.id,
        qty: l.qty,
        unit_price: l.product.price,
        discount: l.discount,
      })),
      discount_total: 0,
      tax_mode: "exclusive",
      payments,
    };
    try {
      const sale = await salesApi.create(payload, idem);
      setLastSale(sale);
      clear();
      setShowPayment(false);
    } catch (e: any) {
      if (isNetworkError(e)) {
        // Offline / 5xx — persist and synthesize a local pending receipt so the
        // kasir can still hand a struk to the customer. The next /sync/push
        // will materialize it on the server with the same idempotency key.
        await enqueueSale(idem, payload);
        await refreshPending();
        const subtotal = lines.reduce((a, l) => a + l.qty * l.product.price - l.discount, 0);
        const tax = Math.round(subtotal * 0.11);
        const total = subtotal + tax;
        const paid = payments.reduce((a, p) => a + p.amount, 0);
        const pending: Sale = {
          id: `pending-${idem}`,
          offline_id,
          receipt_no: `OFFLINE-${idem.slice(0, 8).toUpperCase()}`,
          outlet_id: user!.outlet_id ?? "",
          shift_id: s.id,
          cashier_id: user!.id,
          customer_id: null,
          subtotal,
          discount_total: 0,
          tax_total: tax,
          total,
          paid_total: paid,
          change_amount: Math.max(0, paid - total),
          tax_mode: "exclusive",
          status: "pending_sync",
          created_at: new Date().toISOString(),
          items: lines.map((l) => ({
            id: l.product.id,
            product_id: l.product.id,
            product_name: l.product.name,
            qty: l.qty,
            unit_price: l.product.price,
            discount: l.discount,
            line_total: l.qty * l.product.price - l.discount,
            note: null,
          })),
          payments: payments.map((p, i) => ({
            id: `pending-pay-${i}`,
            method: p.method,
            amount: p.amount,
            reference_no: p.reference_no ?? null,
            qr_content: null,
            settlement_status: "pending",
            paid_at: new Date().toISOString(),
          })),
        };
        setLastSale(pending);
        clear();
        setShowPayment(false);
        setOfflineToast("Offline — pesanan disimpan, sync otomatis saat online");
      } else {
        throw e;
      }
    }
  }

  // ----- Render -----
  return (
    <SafeAreaView edges={["top"]} style={[styles.root, { backgroundColor: theme.background }]}>
      {(pendingCount > 0 || offlineToast) && (
        <View testID="offline-banner" style={[styles.offlineBanner, { backgroundColor: pendingCount > 0 ? "#FFF4D6" : theme.successBg, borderColor: theme.border }]}>
          <Ionicons name={pendingCount > 0 ? "cloud-offline-outline" : "checkmark-circle-outline"} size={18} color={pendingCount > 0 ? "#B66B00" : theme.success} />
          <Text testID="offline-banner-text" style={{ flex: 1, color: theme.text, fontSize: 13, fontWeight: "600" }}>
            {pendingCount > 0 ? `${pendingCount} pesanan menunggu sync` : offlineToast}
          </Text>
          {pendingCount > 0 && (
            <Pressable testID="offline-sync-btn" disabled={syncing} onPress={manualSync} style={[styles.syncBtn, { borderColor: theme.border, opacity: syncing ? 0.6 : 1 }]}>
              {syncing
                ? <ActivityIndicator size="small" color={theme.text} />
                : <>
                    <Ionicons name="refresh" size={14} color={theme.text} />
                    <Text style={{ color: theme.text, fontWeight: "700", fontSize: 12 }}>Sync</Text>
                  </>}
            </Pressable>
          )}
          {offlineToast && pendingCount === 0 && (
            <Pressable testID="offline-toast-dismiss" onPress={() => setOfflineToast(null)}>
              <Ionicons name="close" size={16} color={theme.textMuted} />
            </Pressable>
          )}
        </View>
      )}
      <View style={[styles.container, isTablet && styles.containerTablet]}>
        {/* LEFT - Product area */}
        <View style={styles.leftPane}>
          <View style={styles.searchRow}>
            <View style={[styles.searchBox, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <Ionicons name="search" size={18} color={theme.textMuted} />
              <TextInput
                testID="sales-search-input"
                value={search}
                onChangeText={setSearch}
                placeholder="Cari produk / SKU / barcode..."
                placeholderTextColor={theme.textMuted}
                style={[styles.searchInput, { color: theme.text }]}
              />
            </View>
            <Pressable testID="sales-holds-button" onPress={() => setShowHolds(true)} style={[styles.headerBtn, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <Ionicons name="time-outline" size={18} color={theme.text} />
              <Text style={[styles.headerBtnText, { color: theme.text }]}>Ditahan {holds.length > 0 ? `(${holds.length})` : ""}</Text>
            </Pressable>
          </View>

          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chipsRow}>
            <CategoryChip testID="cat-all" label="Semua" active={!selectedCat} onPress={() => setSelectedCat(null)} theme={theme} icon="apps" />
            {categories.map((c) => (
              <CategoryChip key={c.id} testID={`cat-${c.code.toLowerCase()}`} label={c.name} active={selectedCat === c.id} onPress={() => setSelectedCat(c.id)} theme={theme} icon={iconFor(c.code)} />
            ))}
          </ScrollView>

          {loading ? (
            <ActivityIndicator color={palette.brand} style={{ marginTop: spacing.xxl }} />
          ) : (
            <FlatList
              key={isTablet ? "tab" : "phone"}
              testID="product-grid"
              data={filteredProducts}
              keyExtractor={(p) => p.id}
              numColumns={isTablet ? 3 : 2}
              columnWrapperStyle={{ gap: spacing.md }}
              contentContainerStyle={{ gap: spacing.md, paddingBottom: spacing.xxl }}
              renderItem={({ item }) => (
                <ProductCard product={item} onPress={() => onProductPress(item)} theme={theme} />
              )}
              ListEmptyComponent={
                <Text style={{ textAlign: "center", color: theme.textMuted, marginTop: spacing.xxl }}>Tidak ada produk</Text>
              }
            />
          )}
        </View>

        {/* RIGHT - Cart rail */}
        <View style={[styles.rightPane, { backgroundColor: theme.surface, borderColor: theme.border }]}>
          <Text style={[styles.rightTitle, { color: theme.text }]}>Pesanan</Text>
          <Pressable testID="customer-add-btn" onPress={() => setCustomer(null, selectedCustomerName ? null : "Walk-in")} style={[styles.customerRow, { backgroundColor: theme.background, borderColor: theme.border }]}>
            <Ionicons name="person-outline" size={18} color={theme.text} />
            <Text style={{ flex: 1, marginLeft: spacing.md, color: selectedCustomerName ? theme.text : theme.textMuted }}>
              {selectedCustomerName ?? "Tambahkan pelanggan"}
            </Text>
            <Ionicons name={selectedCustomerName ? "close" : "add"} size={20} color={theme.textMuted} />
          </Pressable>

          {lines.length === 0 ? (
            <View style={styles.emptyCart}>
              <Ionicons name="cart-outline" size={48} color={theme.textMuted} />
              <Text style={[styles.emptyTitle, { color: theme.text }]}>Keranjang kosong</Text>
              <Text style={[styles.emptyDesc, { color: theme.textMuted }]}>Ketuk produk untuk menambah</Text>
            </View>
          ) : (
            <ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingVertical: spacing.md, gap: spacing.sm }}>
              {lines.map((l) => (
                <View key={l.product.id} testID={`cart-line-${l.product.id}`} style={[styles.cartLine, { borderColor: theme.border }]}>
                  <View style={{ flex: 1 }}>
                    <Text style={[styles.cartName, { color: theme.text }]}>{l.product.name}</Text>
                    <Text style={[styles.cartPrice, { color: theme.textMuted }]}>{formatRp(l.product.price)}</Text>
                  </View>
                  <View style={styles.qtyBox}>
                    <Pressable testID={`cart-decr-${l.product.id}`} onPress={() => setQty(l.product.id, l.qty - 1)} style={[styles.qtyBtn, { borderColor: theme.border }]}>
                      <Ionicons name="remove" size={14} color={theme.text} />
                    </Pressable>
                    <Text style={[styles.qtyText, { color: theme.text }]}>{l.qty}</Text>
                    <Pressable testID={`cart-incr-${l.product.id}`} onPress={() => setQty(l.product.id, l.qty + 1)} style={[styles.qtyBtn, { borderColor: theme.border }]}>
                      <Ionicons name="add" size={14} color={theme.text} />
                    </Pressable>
                  </View>
                  <Pressable testID={`cart-del-${l.product.id}`} onPress={() => removeLine(l.product.id)} style={{ marginLeft: spacing.sm }}>
                    <Ionicons name="trash-outline" size={16} color={theme.danger} />
                  </Pressable>
                </View>
              ))}
            </ScrollView>
          )}

          <View style={[styles.totalsBox, { borderColor: theme.border }]}>
            <Row label="Subtotal" value={formatRp(totals.subtotal)} theme={theme} />
            <Row label="PPN 11%" value={formatRp(totals.tax)} theme={theme} />
            <View style={styles.totalRow}>
              <Text style={[styles.totalLabel, { color: theme.text }]}>Total</Text>
              <Text testID="cart-total" style={[styles.totalValue, { color: palette.brand }]}>{formatRp(totals.total)}</Text>
            </View>
            <View style={{ flexDirection: "row", gap: spacing.sm, marginTop: spacing.md }}>
              <Pressable testID="cart-hold-btn" onPress={() => hold()} disabled={lines.length === 0} style={[styles.holdBtn, { backgroundColor: theme.background, borderColor: theme.border, opacity: lines.length === 0 ? 0.5 : 1 }]}>
                <Text style={[styles.holdText, { color: theme.text }]}>Tahan</Text>
              </Pressable>
              <Pressable testID="cart-pay-btn" onPress={() => setShowPayment(true)} disabled={lines.length === 0} style={[styles.payBtn, { backgroundColor: palette.brand, opacity: lines.length === 0 ? 0.5 : 1 }]}>
                <Ionicons name="card-outline" size={20} color="white" />
                <Text style={styles.payText}>Bayar</Text>
              </Pressable>
            </View>
          </View>
        </View>
      </View>

      {/* Holds modal */}
      <Modal testID="holds-modal" visible={showHolds} transparent animationType="fade" onRequestClose={() => setShowHolds(false)}>
        <Pressable style={styles.backdrop} onPress={() => setShowHolds(false)}>
          <Pressable onPress={() => {}} style={[styles.modalCard, { backgroundColor: theme.surface }]}>
            <Text style={[styles.modalTitle, { color: theme.text }]}>Pesanan Ditahan</Text>
            {holds.length === 0 ? (
              <Text style={{ color: theme.textMuted, paddingVertical: spacing.xl, textAlign: "center" }}>Tidak ada pesanan ditahan</Text>
            ) : holds.map((h) => (
              <View key={h.id} style={[styles.holdRow, { borderBottomColor: theme.border }]}>
                <View style={{ flex: 1 }}>
                  <Text style={{ color: theme.text, fontWeight: "700" }}>{h.label}</Text>
                  <Text style={{ color: theme.textMuted, fontSize: 12 }}>{h.lines.length} item</Text>
                </View>
                <Pressable testID={`hold-resume-${h.id}`} onPress={() => { resume(h.id); setShowHolds(false); }} style={[styles.smallBtn, { backgroundColor: palette.brand }]}>
                  <Text style={{ color: "white", fontWeight: "700" }}>Lanjutkan</Text>
                </Pressable>
                <Pressable testID={`hold-remove-${h.id}`} onPress={() => removeHold(h.id)} style={{ marginLeft: spacing.sm }}>
                  <Ionicons name="trash-outline" size={18} color={theme.danger} />
                </Pressable>
              </View>
            ))}
          </Pressable>
        </Pressable>
      </Modal>

      {/* Payment sheet */}
      {showPayment && (
        <PaymentSheet
          totals={totals}
          onClose={() => setShowPayment(false)}
          onSubmit={submitPayment}
          theme={theme}
        />
      )}

      {/* Receipt modal */}
      {lastSale && (
        <ReceiptModal sale={lastSale} onClose={() => setLastSale(null)} outletName={user?.outlet_name ?? "Outlet"} cashierName={user?.full_name ?? ""} theme={theme} />
      )}
    </SafeAreaView>
  );
}

function iconFor(code: string): any {
  const map: Record<string, string> = {
    KOPI: "cafe", NON_KOPI: "wine", TEH: "leaf", MAKANAN: "fast-food",
    PASTRY: "pizza", MERCH: "gift",
  };
  return map[code] ?? "pricetag";
}

function CategoryChip({ testID, label, active, onPress, theme, icon }: any) {
  return (
    <Pressable testID={testID} onPress={onPress} style={[
      styles.chip,
      { backgroundColor: active ? palette.brand : theme.surface, borderColor: active ? palette.brand : theme.border },
    ]}>
      <Ionicons name={icon} size={14} color={active ? "white" : theme.text} />
      <Text style={[styles.chipText, { color: active ? "white" : theme.text }]}>{label}</Text>
    </Pressable>
  );
}

function ProductCard({ product, onPress, theme }: { product: Product; onPress: () => void; theme: any }) {
  const out = product.stock_available !== null && product.stock_available <= 0;
  const low = product.stock_available !== null && product.stock_available > 0 && product.stock_available < 15;
  return (
    <Pressable testID={`product-${product.sku.toLowerCase()}`} onPress={onPress} disabled={out} style={[
      styles.productCard,
      { backgroundColor: theme.surface, borderColor: theme.border, opacity: out ? 0.55 : 1 },
    ]}>
      <View style={[styles.productImg, { backgroundColor: theme.background }]}>
        <Text style={styles.productEmoji}>{product.image_emoji ?? "🍽️"}</Text>
        {product.is_best_seller && (
          <View style={styles.badgeBest}>
            <Ionicons name="star" size={10} color="white" />
            <Text style={styles.badgeBestText}>Best</Text>
          </View>
        )}
        {out && <View style={styles.badgeOut}><Text style={styles.badgeOutText}>Habis</Text></View>}
        {low && !out && (
          <View style={styles.badgeLow}><Text style={styles.badgeLowText}>{product.stock_available}</Text></View>
        )}
      </View>
      <Text style={[styles.productName, { color: theme.text }]} numberOfLines={1}>{product.name}</Text>
      <View style={styles.productFooter}>
        <Text style={[styles.productPrice, { color: palette.brand }]}>{formatRp(product.price)}</Text>
        <Text style={{ color: theme.textMuted, fontSize: 11 }}>+ opsi</Text>
      </View>
    </Pressable>
  );
}

function Row({ label, value, theme }: { label: string; value: string; theme: any }) {
  return (
    <View style={styles.rowLine}>
      <Text style={{ color: theme.textMuted, fontSize: 13 }}>{label}</Text>
      <Text style={{ color: theme.text, fontSize: 13 }}>{value}</Text>
    </View>
  );
}

function PaymentSheet({ totals, onClose, onSubmit, theme }: { totals: { subtotal: number; tax: number; total: number }; onClose: () => void; onSubmit: (m: PayMethod, splits: Record<SplitMethod, number>, references: Record<SplitMethod, string | undefined>) => Promise<void>; theme: any }) {
  const [method, setMethod] = useState<PayMethod>("cash");
  const [splits, setSplits] = useState<Record<SplitMethod, string>>({
    cash: String(totals.total), qris: "0", transfer: "0", ewallet: "0",
  });
  const [refs, setRefs] = useState<Record<SplitMethod, string>>({
    cash: "", qris: "", transfer: "", ewallet: "",
  });
  const [activeField, setActiveField] = useState<SplitMethod>("cash");
  const [busy, setBusy] = useState(false);

  // When switching to single-method tabs, reset the splits to default
  useEffect(() => {
    if (method === "cash") {
      setSplits({ cash: String(totals.total), qris: "0", transfer: "0", ewallet: "0" });
      setActiveField("cash");
    } else if (method === "qris") {
      setSplits({ cash: "0", qris: String(totals.total), transfer: "0", ewallet: "0" });
      setActiveField("qris");
    } else {
      setSplits({ cash: "0", qris: "0", transfer: "0", ewallet: "0" });
      setActiveField("cash");
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [method]);

  const numericSplits: Record<SplitMethod, number> = {
    cash: parseInt(splits.cash || "0", 10) || 0,
    qris: parseInt(splits.qris || "0", 10) || 0,
    transfer: parseInt(splits.transfer || "0", 10) || 0,
    ewallet: parseInt(splits.ewallet || "0", 10) || 0,
  };
  const paid = Object.values(numericSplits).reduce((a, b) => a + b, 0);
  const change = paid - totals.total;
  const insufficient = paid < totals.total;
  // For split, only cash can produce change. Pure cash also gives change.
  const showChange = !insufficient && (method === "cash" || (method === "split" && numericSplits.cash > 0));

  function appendDigit(d: string) {
    setSplits((s) => {
      const cur = s[activeField];
      const next = (cur === "0" ? "" : cur) + d;
      return { ...s, [activeField]: next.slice(0, 9) };
    });
  }
  function backspace() {
    setSplits((s) => ({ ...s, [activeField]: s[activeField].slice(0, -1) || "0" }));
  }
  function setQuick(amt: number) {
    setSplits((s) => ({ ...s, [activeField]: String(amt) }));
  }

  async function pay() {
    setBusy(true);
    try {
      const refMap: Record<SplitMethod, string | undefined> = {
        cash: undefined,
        qris: refs.qris || undefined,
        transfer: refs.transfer || undefined,
        ewallet: refs.ewallet || undefined,
      };
      await onSubmit(method, numericSplits, refMap);
    } finally { setBusy(false); }
  }

  // Which fields are visible
  const visibleFields: SplitMethod[] = method === "cash" ? ["cash"]
    : method === "qris" ? ["qris"]
    : ["cash", "qris", "transfer", "ewallet"];

  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={styles.backdrop}>
        <Pressable style={{ flex: 1 }} onPress={onClose} />
        <View testID="payment-sheet" style={[styles.sheet, { backgroundColor: theme.surface }]}>
          <View style={styles.sheetHandle} />
          <ScrollView
            style={{ flexGrow: 0, flexShrink: 1 }}
            contentContainerStyle={{ gap: spacing.md, paddingBottom: spacing.md }}
            keyboardShouldPersistTaps="handled"
          >
            <Text style={[styles.modalTitle, { color: theme.text }]}>Pembayaran</Text>
            <Text style={{ color: palette.brand, fontSize: 32, fontWeight: "800" }}>{formatRp(totals.total)}</Text>

            <View style={{ flexDirection: "row", gap: spacing.sm }}>
              {(["cash","qris","split"] as PayMethod[]).map((m) => (
                <Pressable key={m} testID={`pay-method-${m}`} onPress={() => setMethod(m)} style={[
                  styles.methodTab,
                  { borderColor: method === m ? palette.brand : theme.border, backgroundColor: method === m ? palette.brand : theme.background },
                ]}>
                  <Text style={{ color: method === m ? "white" : theme.text, fontWeight: "700" }}>
                    {m === "cash" ? "Tunai" : m === "qris" ? "QRIS" : "Split"}
                  </Text>
                </Pressable>
              ))}
            </View>

            {/* Split mode: chips per method to choose which field is active */}
            {method === "split" && (
              <View style={styles.splitChips}>
                {SPLIT_METHODS.map((sm) => (
                  <Pressable
                    key={sm.key}
                    testID={`split-method-${sm.key}`}
                    onPress={() => setActiveField(sm.key)}
                    style={[
                      styles.splitChip,
                      {
                        backgroundColor: activeField === sm.key ? palette.brand : theme.background,
                        borderColor: activeField === sm.key ? palette.brand : theme.border,
                      },
                    ]}
                  >
                    <Ionicons name={sm.icon} size={14} color={activeField === sm.key ? "white" : theme.text} />
                    <Text style={{ color: activeField === sm.key ? "white" : theme.text, fontWeight: "700", fontSize: 12 }}>{sm.label}</Text>
                  </Pressable>
                ))}
              </View>
            )}

            {/* Amount inputs */}
            {visibleFields.map((f) => {
              const label = SPLIT_METHODS.find((x) => x.key === f)!.label;
              const isActive = activeField === f;
              return (
                <Pressable
                  key={f}
                  testID={`input-${f}`}
                  onPress={() => setActiveField(f)}
                  style={[
                    styles.inputBox,
                    {
                      backgroundColor: theme.background,
                      borderColor: isActive ? palette.brand : theme.border,
                      borderWidth: isActive ? 2 : 1,
                    },
                  ]}
                >
                  <Text style={[styles.inputLabel, { color: theme.textMuted }]}>{label}</Text>
                  <Text testID={`amount-${f}`} style={[styles.inputValue, { color: theme.text }]}>{formatRp(numericSplits[f])}</Text>
                  {(f === "transfer" || f === "ewallet") && (
                    <TextInput
                      testID={`ref-${f}`}
                      value={refs[f]}
                      onChangeText={(v) => setRefs((r) => ({ ...r, [f]: v }))}
                      placeholder={f === "transfer" ? "No. Rekening / referensi" : "ID Transaksi / nama e-wallet"}
                      placeholderTextColor={theme.textMuted}
                      style={[styles.refInput, { color: theme.text, borderColor: theme.border }]}
                    />
                  )}
                </Pressable>
              );
            })}

            {/* Quick amounts populate the active field */}
            <View style={styles.quickAmounts}>
              {[totals.total, 50000, 100000, 200000].map((amt) => (
                <Pressable key={amt} testID={`quick-amt-${amt}`} onPress={() => setQuick(amt)} style={[styles.quickAmt, { backgroundColor: theme.background, borderColor: theme.border }]}>
                  <Text style={{ color: theme.text, fontWeight: "700" }}>{formatRp(amt)}</Text>
                </Pressable>
              ))}
            </View>

            <View style={styles.numpad}>
              {["1","2","3","4","5","6","7","8","9","00","0","⌫"].map((d) => (
                <Pressable key={d} testID={`numpad-${d}`} onPress={() => d === "⌫" ? backspace() : appendDigit(d)} style={[styles.numKey, { backgroundColor: theme.background, borderColor: theme.border }]}>
                  <Text style={[styles.numKeyText, { color: theme.text }]}>{d}</Text>
                </Pressable>
              ))}
            </View>
          </ScrollView>

          {/* Sticky footer: change + confirm */}
          <View style={[styles.sheetFooter, { borderTopColor: theme.border, backgroundColor: theme.surface }]}>
            <View style={styles.changeRow}>
              <Text style={{ color: theme.textMuted, fontSize: 13 }}>
                {insufficient ? "Kurang bayar" : showChange ? "Kembalian" : "Total dibayar"}
              </Text>
              <Text testID="payment-change" style={{ color: insufficient ? theme.danger : theme.success, fontSize: 20, fontWeight: "800" }}>
                {formatRp(insufficient ? totals.total - paid : showChange ? change : paid)}
              </Text>
            </View>
            <Pressable testID="payment-confirm-btn" onPress={pay} disabled={insufficient || busy} style={[styles.confirmBtn, { backgroundColor: palette.brand, opacity: (insufficient || busy) ? 0.5 : 1 }]}>
              {busy ? <ActivityIndicator color="white" /> : <Text style={styles.confirmText}>Konfirmasi Pembayaran</Text>}
            </Pressable>
          </View>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

function ReceiptModal({ sale, onClose, outletName, cashierName, theme }: { sale: Sale; onClose: () => void; outletName: string; cashierName: string; theme: any }) {
  const [busyAction, setBusyAction] = useState<"print" | "share" | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  async function onPrint() {
    if (busyAction) return;
    setBusyAction("print");
    setToast(null);
    const r = await printReceipt({ sale, outletName, cashierName });
    setBusyAction(null);
    setToast(r.ok ? "Struk dikirim ke printer" : `Gagal cetak: ${r.reason}`);
  }
  async function onShare() {
    if (busyAction) return;
    setBusyAction("share");
    setToast(null);
    const r = await shareReceipt({ sale, outletName, cashierName });
    setBusyAction(null);
    setToast(r.ok ? "Struk dibagikan" : `Gagal share: ${r.reason}`);
  }

  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose}>
        <Pressable onPress={() => {}} style={[styles.receiptCard, { backgroundColor: theme.surface }]}>
          <View style={styles.receiptHead}>
            <View style={[styles.receiptCheck, { backgroundColor: theme.successBg }]}>
              <Ionicons name="checkmark" size={32} color={theme.success} />
            </View>
            <Text style={[styles.receiptTitle, { color: theme.text }]}>Transaksi Selesai</Text>
            <Text style={{ color: theme.textMuted, marginTop: 4 }}>Pembayaran berhasil diproses.</Text>
          </View>
          <View style={[styles.receiptBody, { backgroundColor: theme.background, borderColor: theme.border }]}>
            <Text style={[styles.receiptShop, { color: theme.text }]}>eAZE Coffee</Text>
            <Text style={{ textAlign: "center", color: theme.textMuted, fontSize: 12 }}>{outletName}</Text>
            <View style={[styles.divider, { borderColor: theme.border }]} />
            <ReceiptRow label="No" value={sale.receipt_no} theme={theme} testID="receipt-no" />
            <ReceiptRow label="Tgl" value={new Date(sale.created_at).toLocaleString("id-ID")} theme={theme} />
            <ReceiptRow label="Kasir" value={cashierName} theme={theme} />
            <View style={[styles.divider, { borderColor: theme.border }]} />
            {sale.items.map((it) => (
              <View key={it.id} style={{ flexDirection: "row", justifyContent: "space-between", marginTop: 4 }}>
                <Text style={{ color: theme.text, flex: 1 }}>{it.qty}× {it.product_name}</Text>
                <Text style={{ color: theme.text }}>{formatRp(it.line_total)}</Text>
              </View>
            ))}
            <View style={[styles.divider, { borderColor: theme.border }]} />
            <ReceiptRow label="Subtotal" value={formatRp(sale.subtotal)} theme={theme} />
            <ReceiptRow label="PPN" value={formatRp(sale.tax_total)} theme={theme} />
            <ReceiptRow label="Total" value={formatRp(sale.total)} bold theme={theme} />
            {sale.payments.map((p) => (
              <ReceiptRow key={p.id} label={methodLabel(p.method)} value={formatRp(p.amount)} theme={theme} />
            ))}
            <ReceiptRow label="Kembalian" value={formatRp(sale.change_amount)} theme={theme} />
            <View style={[styles.divider, { borderColor: theme.border }]} />
            <Text style={{ textAlign: "center", color: theme.textMuted, marginTop: spacing.sm }}>Terima kasih! 🙏</Text>
          </View>
          {toast && (
            <Text testID="receipt-toast" style={{ textAlign: "center", color: toast.startsWith("Gagal") ? theme.danger : theme.success, fontSize: 12 }}>{toast}</Text>
          )}
          <View style={styles.receiptActions}>
            <Pressable testID="receipt-print" onPress={onPrint} disabled={busyAction !== null} style={[styles.receiptBtn, { backgroundColor: theme.background, borderColor: theme.border, opacity: busyAction ? 0.6 : 1 }]}>
              {busyAction === "print"
                ? <ActivityIndicator color={theme.text} />
                : <>
                    <Ionicons name="print-outline" size={18} color={theme.text} />
                    <Text style={{ color: theme.text, fontWeight: "700" }}>Cetak</Text>
                  </>}
            </Pressable>
            <Pressable testID="receipt-share" onPress={onShare} disabled={busyAction !== null} style={[styles.receiptBtn, { backgroundColor: theme.background, borderColor: theme.border, opacity: busyAction ? 0.6 : 1 }]}>
              {busyAction === "share"
                ? <ActivityIndicator color={theme.text} />
                : <>
                    <Ionicons name="share-social-outline" size={18} color={theme.text} />
                    <Text style={{ color: theme.text, fontWeight: "700" }}>Share</Text>
                  </>}
            </Pressable>
            <Pressable testID="receipt-new-tx" onPress={onClose} style={[styles.receiptBtn, { backgroundColor: palette.brand, borderColor: palette.brand }]}>
              <Text style={{ color: "white", fontWeight: "700" }}>Transaksi Baru</Text>
            </Pressable>
          </View>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

function ReceiptRow({ label, value, bold, theme, testID }: { label: string; value: string; bold?: boolean; theme: any; testID?: string }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between", marginTop: 4 }}>
      <Text style={{ color: theme.textMuted, fontWeight: bold ? "700" : undefined }}>{label}</Text>
      <Text testID={testID} style={{ color: theme.text, fontWeight: bold ? "800" : "500" }}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  offlineBanner: {
    flexDirection: "row", alignItems: "center", gap: spacing.sm,
    paddingHorizontal: spacing.lg, paddingVertical: spacing.sm,
    marginHorizontal: spacing.lg, marginTop: spacing.sm,
    borderRadius: radius.md, borderWidth: 1,
  },
  syncBtn: {
    flexDirection: "row", alignItems: "center", gap: 4,
    paddingHorizontal: spacing.md, paddingVertical: 6,
    borderRadius: radius.md, borderWidth: 1,
  },
  container: { flex: 1, flexDirection: "column" },
  containerTablet: { flexDirection: "row" },
  leftPane: { flex: 1, padding: spacing.lg, gap: spacing.md },
  rightPane: { width: 360, borderLeftWidth: StyleSheet.hairlineWidth, padding: spacing.lg, gap: spacing.md, minWidth: 320 },

  searchRow: { flexDirection: "row", gap: spacing.md },
  searchBox: { flex: 1, flexDirection: "row", alignItems: "center", borderWidth: 1, borderRadius: radius.pill, paddingHorizontal: spacing.lg, height: 48, gap: spacing.sm },
  searchInput: { flex: 1, fontSize: 14 },
  headerBtn: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.lg, height: 48, borderRadius: radius.md, borderWidth: 1 },
  headerBtnText: { fontWeight: "600" },

  chipsRow: { gap: spacing.sm, paddingVertical: spacing.xs },
  chip: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.lg, height: 36, borderRadius: radius.pill, borderWidth: 1, flexShrink: 0 },
  chipText: { fontWeight: "700", fontSize: 13 },

  productCard: { flex: 1, padding: spacing.md, borderRadius: radius.lg, borderWidth: 1 },
  productImg: { aspectRatio: 1, borderRadius: radius.md, alignItems: "center", justifyContent: "center", marginBottom: spacing.sm, position: "relative" },
  productEmoji: { fontSize: 40 },
  productName: { fontWeight: "700", fontSize: 14 },
  productFooter: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: 4 },
  productPrice: { fontWeight: "800", fontSize: 14 },
  badgeBest: { position: "absolute", top: 6, right: 6, flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: palette.brand, paddingHorizontal: 8, paddingVertical: 4, borderRadius: radius.pill },
  badgeBestText: { color: "white", fontSize: 10, fontWeight: "800" },
  badgeOut: { position: "absolute", top: 6, right: 6, backgroundColor: "#FBEAEA", paddingHorizontal: 8, paddingVertical: 4, borderRadius: radius.pill },
  badgeOutText: { color: "#D64545", fontSize: 10, fontWeight: "800" },
  badgeLow: { position: "absolute", top: 6, right: 6, backgroundColor: "#FFF1D6", paddingHorizontal: 8, paddingVertical: 4, borderRadius: radius.pill, minWidth: 24, alignItems: "center" },
  badgeLowText: { color: "#B66B00", fontSize: 10, fontWeight: "800" },

  rightTitle: { fontSize: 18, fontWeight: "800" },
  customerRow: { flexDirection: "row", alignItems: "center", padding: spacing.md, borderRadius: radius.md, borderWidth: 1 },
  emptyCart: { flex: 1, alignItems: "center", justifyContent: "center", paddingVertical: spacing.xxl },
  emptyTitle: { fontWeight: "700", marginTop: spacing.md, fontSize: 16 },
  emptyDesc: { fontSize: 13, marginTop: 4 },

  cartLine: { flexDirection: "row", alignItems: "center", padding: spacing.sm, borderWidth: 1, borderRadius: radius.md, gap: spacing.sm },
  cartName: { fontWeight: "700", fontSize: 13 },
  cartPrice: { fontSize: 12, marginTop: 2 },
  qtyBox: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  qtyBtn: { width: 26, height: 26, borderRadius: 999, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  qtyText: { minWidth: 18, textAlign: "center", fontWeight: "700" },

  totalsBox: { borderTopWidth: 1, paddingTop: spacing.md, gap: 6 },
  rowLine: { flexDirection: "row", justifyContent: "space-between" },
  totalRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: spacing.sm },
  totalLabel: { fontSize: 16, fontWeight: "800" },
  totalValue: { fontSize: 22, fontWeight: "800" },
  holdBtn: { flex: 1, height: 56, borderRadius: radius.lg, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  holdText: { fontWeight: "700" },
  payBtn: { flex: 2, height: 56, borderRadius: radius.lg, alignItems: "center", justifyContent: "center", flexDirection: "row", gap: spacing.sm },
  payText: { color: "white", fontSize: 16, fontWeight: "800" },

  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.55)", justifyContent: "flex-end" },
  modalCard: { borderTopLeftRadius: radius.xl, borderTopRightRadius: radius.xl, padding: spacing.xl, maxHeight: "80%" },
  modalTitle: { fontSize: 18, fontWeight: "800" },
  holdRow: { flexDirection: "row", alignItems: "center", paddingVertical: spacing.md, borderBottomWidth: StyleSheet.hairlineWidth },
  smallBtn: { paddingHorizontal: spacing.lg, paddingVertical: spacing.sm, borderRadius: radius.md },

  sheet: { borderTopLeftRadius: radius.xl, borderTopRightRadius: radius.xl, paddingHorizontal: spacing.xl, paddingTop: spacing.xl, paddingBottom: 0, gap: spacing.md, maxHeight: "92%", flexShrink: 1 },
  sheetHandle: { width: 48, height: 4, borderRadius: 2, backgroundColor: "rgba(0,0,0,0.15)", alignSelf: "center", marginBottom: spacing.sm },
  sheetFooter: {
    borderTopWidth: StyleSheet.hairlineWidth,
    paddingTop: spacing.md,
    paddingBottom: spacing.xl,
    marginHorizontal: -spacing.xl,
    paddingHorizontal: spacing.xl,
    gap: spacing.sm,
  },
  splitChips: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  splitChip: {
    flexDirection: "row", alignItems: "center", gap: 6,
    paddingHorizontal: spacing.md, paddingVertical: spacing.sm,
    borderRadius: radius.pill, borderWidth: 1, flexGrow: 1, justifyContent: "center",
    minWidth: 110,
  },
  refInput: {
    marginTop: spacing.sm, height: 36, borderWidth: 1, borderRadius: radius.md,
    paddingHorizontal: spacing.md, fontSize: 13,
  },
  methodTab: { flex: 1, paddingVertical: spacing.md, alignItems: "center", borderRadius: radius.md, borderWidth: 1 },
  inputBox: { padding: spacing.md, borderRadius: radius.md, borderWidth: 1 },
  inputLabel: { fontSize: 12 },
  inputValue: { fontSize: 20, fontWeight: "800", marginTop: 4 },
  quickAmounts: { flexDirection: "row", gap: spacing.sm, flexWrap: "wrap" },
  quickAmt: { paddingHorizontal: spacing.md, paddingVertical: spacing.sm, borderRadius: radius.md, borderWidth: 1 },
  numpad: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm, justifyContent: "space-between" },
  numKey: { width: "31%", height: 52, borderRadius: radius.md, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  numKeyText: { fontSize: 22, fontWeight: "700" },
  changeRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  confirmBtn: { height: 60, borderRadius: radius.lg, alignItems: "center", justifyContent: "center" },
  confirmText: { color: "white", fontSize: 16, fontWeight: "800" },

  receiptCard: { borderRadius: radius.xl, padding: spacing.xl, gap: spacing.lg, margin: spacing.xl, maxWidth: 480, alignSelf: "center", width: "100%" },
  receiptHead: { alignItems: "center" },
  receiptCheck: { width: 64, height: 64, borderRadius: 32, alignItems: "center", justifyContent: "center" },
  receiptTitle: { fontSize: 20, fontWeight: "800", marginTop: spacing.md },
  receiptBody: { padding: spacing.lg, borderRadius: radius.md, borderWidth: 1 },
  receiptShop: { textAlign: "center", fontSize: 16, fontWeight: "800" },
  divider: { borderBottomWidth: StyleSheet.hairlineWidth, marginVertical: spacing.sm },
  receiptActions: { flexDirection: "row", gap: spacing.sm, flexWrap: "wrap" },
  receiptBtn: { flex: 1, minWidth: 100, flexDirection: "row", gap: spacing.sm, alignItems: "center", justifyContent: "center", padding: spacing.md, borderRadius: radius.md, borderWidth: 1 },
});
