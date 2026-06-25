/** History (Riwayat) — list of past sales. */
import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, FlatList, RefreshControl, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";

import { useTheme, palette, radius, spacing } from "@/src/theme/theme";
import { salesApi, Sale } from "@/src/api/client";
import { formatRp, formatTime } from "@/src/utils/format";

export default function HistoryScreen() {
  const theme = useTheme();
  const [items, setItems] = useState<Sale[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const r = await salesApi.list(1, 50);
      setItems(r.items ?? []);
    } catch (e) {
      console.warn("history", e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  return (
    <SafeAreaView edges={["top"]} style={[styles.root, { backgroundColor: theme.background }]}>
      <View style={styles.header}>
        <Text style={[styles.title, { color: theme.text }]}>Riwayat Transaksi</Text>
        <Text style={{ color: theme.textMuted, marginTop: 4 }}>{items.length} transaksi tercatat</Text>
      </View>
      {loading ? (
        <ActivityIndicator color={palette.brand} style={{ marginTop: spacing.xxl }} />
      ) : (
        <FlatList
          testID="history-list"
          data={items}
          keyExtractor={(s) => s.id}
          contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: spacing.xxxl }}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); load(); }} />}
          renderItem={({ item }) => (
            <View testID={`history-item-${item.id}`} style={[styles.card, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <View style={{ flex: 1 }}>
                <Text style={[styles.receiptNo, { color: theme.text }]}>{item.receipt_no}</Text>
                <Text style={{ color: theme.textMuted, fontSize: 12, marginTop: 4 }}>
                  {formatTime(item.created_at)} · {item.items.length} item · {item.payments.map(p => p.method).join(", ")}
                </Text>
              </View>
              <View style={{ alignItems: "flex-end" }}>
                <Text style={[styles.total, { color: palette.brand }]}>{formatRp(item.total)}</Text>
                <View style={[styles.badge, { backgroundColor: theme.successBg }]}>
                  <Ionicons name="checkmark" size={10} color={theme.success} />
                  <Text style={{ color: theme.success, fontWeight: "700", fontSize: 11 }}>{item.status}</Text>
                </View>
              </View>
            </View>
          )}
          ListEmptyComponent={
            <Text style={{ textAlign: "center", color: theme.textMuted, marginTop: spacing.xxl }}>
              Belum ada transaksi
            </Text>
          }
        />
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  header: { padding: spacing.xl, paddingBottom: spacing.md },
  title: { fontSize: 24, fontWeight: "800" },
  card: { flexDirection: "row", alignItems: "center", padding: spacing.lg, borderRadius: radius.lg, borderWidth: 1 },
  receiptNo: { fontWeight: "800" },
  total: { fontWeight: "800", fontSize: 16 },
  badge: { flexDirection: "row", alignItems: "center", gap: 4, paddingHorizontal: spacing.sm, paddingVertical: 4, borderRadius: radius.pill, marginTop: 4 },
});
