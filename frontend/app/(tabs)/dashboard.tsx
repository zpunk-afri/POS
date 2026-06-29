/** Dashboard (Beranda) — mirrors eAZE screenshot: hero card + shift + sync + quick actions + top sellers. */
import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { useFocusEffect, useRouter } from "expo-router";

import { useAuth } from "@/src/auth/AuthContext";
import { useTheme, palette, radius, spacing } from "@/src/theme/theme";
import { dashboardApi, DashboardSummary } from "@/src/api/client";
import { formatRp, formatDateLong, formatTime } from "@/src/utils/format";

export default function DashboardScreen() {
  const theme = useTheme();
  const router = useRouter();
  const { user, signOut } = useAuth();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const s = await dashboardApi.summary();
      setSummary(s);
    } catch (e) {
      console.warn("dashboard load failed", e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(useCallback(() => { load(true); }, [load]));
  useEffect(() => { load(); }, [load]);

  const shiftMinutes = (() => {
    if (!summary?.shift_opened_at) return null;
    const diff = Date.now() - new Date(summary.shift_opened_at).getTime();
    return Math.max(0, Math.floor(diff / 60000));
  })();

  return (
    <SafeAreaView edges={["top"]} style={[styles.root, { backgroundColor: theme.background }]}>
      <ScrollView
        testID="dashboard-scroll"
        contentContainerStyle={styles.scroll}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(true); }} />}
      >
        <View style={styles.header}>
          <View style={{ flex: 1 }}>
            <Text testID="dashboard-greeting" style={[styles.greeting, { color: theme.text }]}>
              Halo, {user?.full_name?.split(" ")[0] ?? "kasir"} 👋
            </Text>
            <Text style={[styles.subtitle, { color: theme.textMuted }]}>
              {formatDateLong(new Date().toISOString())} · {user?.outlet_name ?? "Outlet"}
            </Text>
          </View>
          <Pressable testID="dashboard-logout" onPress={signOut} style={[styles.iconBtn, { backgroundColor: theme.surface, borderColor: theme.border }]}>
            <Ionicons name="log-out-outline" size={20} color={theme.text} />
          </Pressable>
        </View>

        {loading ? (
          <ActivityIndicator color={palette.brand} style={{ marginTop: spacing.xxl }} />
        ) : (
          <>
            <View style={styles.row}>
              {/* Hero: Penjualan Hari Ini */}
              <View testID="card-sales-today" style={[styles.heroCard, { backgroundColor: palette.brand }]}>
                <Text style={styles.heroLabel}>Penjualan Hari Ini</Text>
                <Text style={styles.heroValue}>{formatRp(summary?.sales_today_total ?? 0)}</Text>
                <View style={styles.heroFooter}>
                  <Text style={styles.heroFooterText}>
                    <Text style={{ fontWeight: "800" }}>{summary?.sales_today_count ?? 0}</Text> transaksi
                  </Text>
                  {summary && summary.growth_percent !== 0 && (
                    <Text style={styles.heroFooterText}>
                      {summary.growth_percent > 0 ? "▲" : "▼"} {Math.abs(summary.growth_percent).toFixed(1)}% vs kemarin
                    </Text>
                  )}
                </View>
              </View>
            </View>

            <View style={styles.row}>
              <View testID="card-shift" style={[styles.miniCard, { backgroundColor: theme.surface, borderColor: theme.border, flex: 1 }]}>
                <View style={styles.miniHeader}>
                  <Text style={[styles.miniLabel, { color: theme.textMuted }]}>Shift Aktif</Text>
                  <Ionicons name="time-outline" size={18} color={summary?.shift_status === "open" ? theme.success : theme.textMuted} />
                </View>
                <Text style={[styles.miniValue, { color: summary?.shift_status === "open" ? theme.success : theme.text }]}>
                  {summary?.shift_status === "open" && shiftMinutes !== null
                    ? `${Math.floor(shiftMinutes/60).toString().padStart(2,"0")}j ${(shiftMinutes%60).toString().padStart(2,"0")}m`
                    : "Tutup"}
                </Text>
                <Text style={[styles.miniMeta, { color: theme.textMuted }]}>
                  {summary?.shift_opened_at
                    ? `Buka ${formatTime(summary.shift_opened_at)} · Modal ${formatRp(summary.shift_opening_float ?? 0)}`
                    : "Belum buka shift"}
                </Text>
              </View>

              <View testID="card-sync" style={[styles.miniCard, { backgroundColor: theme.surface, borderColor: theme.border, flex: 1 }]}>
                <View style={styles.miniHeader}>
                  <Text style={[styles.miniLabel, { color: theme.textMuted }]}>Sinkronisasi</Text>
                  <Ionicons name="sync-outline" size={18} color={theme.info} />
                </View>
                <Text style={[styles.miniValue, { color: theme.text }]}>
                  {(summary?.sync_pending ?? 0) === 0 ? "Sinkron" : `${summary?.sync_pending} antri`}
                </Text>
                <Text style={[styles.miniMeta, { color: theme.textMuted }]}>Online · realtime</Text>
              </View>
            </View>

            <View style={[styles.row, { gap: spacing.lg }]}>
              <View style={{ flex: 1, minWidth: 280 }}>
                <Text style={[styles.sectionTitle, { color: theme.text }]}>Aksi Cepat</Text>
                <View style={styles.quickGrid}>
                  <QuickAction testID="quick-new-tx" icon="cart" label="Transaksi Baru" onPress={() => router.push("/(tabs)/sales")} theme={theme} />
                  <QuickAction testID="quick-stock" icon="cube" label="Cek Stok" onPress={() => router.push("/(tabs)/sales")} theme={theme} />
                  <QuickAction testID="quick-history" icon="time" label="Riwayat" onPress={() => router.push("/(tabs)/history")} theme={theme} />
                  <QuickAction testID="quick-shift" icon="briefcase" label="Shift" onPress={() => router.push("/(tabs)/shift")} theme={theme} />
                </View>
              </View>

              <View style={{ flex: 1, minWidth: 280 }}>
                <Text style={[styles.sectionTitle, { color: theme.text }]}>Terlaris Hari Ini</Text>
                <View testID="top-products" style={[styles.topCard, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                  {(summary?.top_products ?? []).length === 0
                    ? <Text style={[styles.empty, { color: theme.textMuted }]}>Belum ada penjualan hari ini</Text>
                    : summary?.top_products.map((p, i) => (
                      <View key={p.product_id} style={[styles.topRow, i < (summary!.top_products.length - 1) && { borderBottomColor: theme.border, borderBottomWidth: StyleSheet.hairlineWidth }]}>
                        <View style={[styles.rank, { backgroundColor: theme.surfaceAlt }]}>
                          <Text style={[styles.rankText, { color: theme.text }]}>{i + 1}</Text>
                        </View>
                        <View style={{ flex: 1, minWidth: 0 }}>
                          <Text numberOfLines={1} ellipsizeMode="tail" style={[styles.topName, { color: theme.text }]}>{p.name}</Text>
                          <Text style={[styles.topMeta, { color: theme.textMuted }]}>{p.qty} terjual</Text>
                        </View>
                        <Text numberOfLines={1} style={[styles.topPrice, { color: palette.brand }]}>{formatRp(p.revenue)}</Text>
                      </View>
                    ))}
                </View>
              </View>
            </View>
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

function QuickAction({ testID, icon, label, onPress, theme }: { testID: string; icon: any; label: string; onPress: () => void; theme: any }) {
  return (
    <Pressable testID={testID} onPress={onPress} style={({ pressed }) => [
      styles.quickItem,
      { backgroundColor: theme.surface, borderColor: theme.border, opacity: pressed ? 0.7 : 1 },
    ]}>
      <Ionicons name={icon} size={22} color={palette.brand} />
      <Text style={[styles.quickLabel, { color: theme.text }]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  scroll: { padding: spacing.xl, gap: spacing.lg, paddingBottom: spacing.xxxl },
  header: { flexDirection: "row", alignItems: "center" },
  greeting: { fontSize: 26, fontWeight: "800" },
  subtitle: { marginTop: 4, fontSize: 13 },
  iconBtn: { width: 40, height: 40, borderRadius: radius.md, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  row: { flexDirection: "row", gap: spacing.lg, flexWrap: "wrap" },
  heroCard: { flex: 1, minWidth: 280, padding: spacing.xl, borderRadius: radius.lg, overflow: "hidden" },
  heroLabel: { color: "rgba(255,255,255,0.85)", fontSize: 13, fontWeight: "600" },
  heroValue: { color: "white", fontSize: 36, fontWeight: "800", marginTop: spacing.md },
  heroFooter: { flexDirection: "row", alignItems: "center", gap: spacing.lg, marginTop: spacing.lg },
  heroFooterText: { color: "rgba(255,255,255,0.9)", fontSize: 13 },
  miniCard: { padding: spacing.lg, borderRadius: radius.lg, borderWidth: 1, minWidth: 200 },
  miniHeader: { flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  miniLabel: { fontSize: 13, fontWeight: "600" },
  miniValue: { fontSize: 28, fontWeight: "800", marginTop: spacing.sm },
  miniMeta: { fontSize: 12, marginTop: 6 },
  sectionTitle: { fontSize: 15, fontWeight: "700", marginBottom: spacing.sm },
  quickGrid: { flexDirection: "row", flexWrap: "wrap", gap: spacing.md },
  quickItem: { flexBasis: "47%", flexGrow: 1, padding: spacing.lg, borderRadius: radius.lg, borderWidth: 1, gap: spacing.md, minHeight: 90 },
  quickLabel: { fontSize: 14, fontWeight: "700" },
  topCard: { padding: spacing.lg, borderRadius: radius.lg, borderWidth: 1, gap: 0 },
  topRow: { flexDirection: "row", alignItems: "center", gap: spacing.md, paddingVertical: spacing.md },
  rank: { width: 28, height: 28, borderRadius: radius.sm, alignItems: "center", justifyContent: "center" },
  rankText: { fontWeight: "800" },
  topName: { fontWeight: "700" },
  topMeta: { fontSize: 12, marginTop: 2 },
  topPrice: { fontWeight: "800" },
  empty: { textAlign: "center", paddingVertical: spacing.xl },
});
