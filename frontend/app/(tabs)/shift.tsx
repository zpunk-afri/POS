/** Shift screen — open/close shift, view variance. */
import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";

import { useAuth } from "@/src/auth/AuthContext";
import { useTheme, palette, radius, spacing } from "@/src/theme/theme";
import { shiftApi, Shift } from "@/src/api/client";
import { formatRp, formatTime } from "@/src/utils/format";

export default function ShiftScreen() {
  const theme = useTheme();
  const { user } = useAuth();
  const [shift, setShift] = useState<Shift | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [openingStr, setOpeningStr] = useState("500000");
  const [countedStr, setCountedStr] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const s = await shiftApi.active();
      setShift(s);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function openShift() {
    if (!user?.outlet_id) return;
    setBusy(true);
    setMsg(null);
    try {
      const s = await shiftApi.open(user.outlet_id, parseInt(openingStr || "0", 10) || 0);
      setShift(s);
      setMsg("Shift dibuka");
    } catch (e: any) {
      setMsg(e?.message ?? "Gagal membuka shift");
    } finally { setBusy(false); }
  }

  async function closeShift() {
    if (!shift) return;
    setBusy(true);
    setMsg(null);
    try {
      const s = await shiftApi.close(shift.id, parseInt(countedStr || "0", 10) || 0);
      setShift(s);
      setMsg("Shift ditutup");
    } catch (e: any) {
      setMsg(e?.message ?? "Gagal menutup shift");
    } finally { setBusy(false); }
  }

  return (
    <SafeAreaView edges={["top"]} style={[styles.root, { backgroundColor: theme.background }]}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <Text style={[styles.title, { color: theme.text }]}>Manajemen Shift</Text>
        <Text style={{ color: theme.textMuted, marginTop: 4 }}>{user?.full_name} · {user?.outlet_name}</Text>

        {loading ? (
          <ActivityIndicator color={palette.brand} style={{ marginTop: spacing.xxl }} />
        ) : shift && shift.status === "open" ? (
          <>
            <View testID="shift-active-card" style={[styles.card, { backgroundColor: palette.brand }]}>
              <View style={styles.cardHeader}>
                <View style={[styles.statusDot, { backgroundColor: "#9BE3B6" }]} />
                <Text style={styles.statusText}>SHIFT AKTIF</Text>
              </View>
              <Text style={styles.bigLabel}>Modal Awal</Text>
              <Text style={styles.bigValue}>{formatRp(shift.opening_float)}</Text>
              <Text style={[styles.statusText, { marginTop: spacing.md, opacity: 0.85 }]}>
                Dibuka {formatTime(shift.opened_at)}
              </Text>
            </View>

            <View style={[styles.section, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <Text style={[styles.sectionTitle, { color: theme.text }]}>Tutup Shift</Text>
              <Text style={[styles.label, { color: theme.textMuted }]}>Jumlah kas yang dihitung</Text>
              <TextInput
                testID="shift-counted-input"
                value={countedStr}
                onChangeText={setCountedStr}
                keyboardType="number-pad"
                placeholder="0"
                placeholderTextColor={theme.textMuted}
                style={[styles.input, { backgroundColor: theme.background, color: theme.text, borderColor: theme.border }]}
              />
              <Pressable testID="shift-close-btn" onPress={closeShift} disabled={busy} style={[styles.btnDanger, { backgroundColor: theme.danger, opacity: busy ? 0.6 : 1 }]}>
                {busy ? <ActivityIndicator color="white" /> : <Text style={styles.btnText}>Tutup Shift</Text>}
              </Pressable>
            </View>
          </>
        ) : (
          <View style={[styles.section, { backgroundColor: theme.surface, borderColor: theme.border }]}>
            <Text style={[styles.sectionTitle, { color: theme.text }]}>Buka Shift Baru</Text>
            {shift && (
              <View style={[styles.closedBox, { backgroundColor: theme.background, borderColor: theme.border }]}>
                <Text style={{ color: theme.text, fontWeight: "700" }}>Shift Sebelumnya</Text>
                <Text style={{ color: theme.textMuted, fontSize: 12, marginTop: 2 }}>
                  {formatTime(shift.opened_at)} → {formatTime(shift.closed_at)}
                </Text>
                <View style={{ flexDirection: "row", marginTop: spacing.sm, gap: spacing.lg }}>
                  <View><Text style={{ color: theme.textMuted, fontSize: 11 }}>Modal</Text><Text style={{ color: theme.text, fontWeight: "700" }}>{formatRp(shift.opening_float)}</Text></View>
                  <View><Text style={{ color: theme.textMuted, fontSize: 11 }}>Diharapkan</Text><Text style={{ color: theme.text, fontWeight: "700" }}>{formatRp(shift.expected)}</Text></View>
                  <View><Text style={{ color: theme.textMuted, fontSize: 11 }}>Aktual</Text><Text style={{ color: theme.text, fontWeight: "700" }}>{formatRp(shift.counted)}</Text></View>
                  <View>
                    <Text style={{ color: theme.textMuted, fontSize: 11 }}>Selisih</Text>
                    <Text style={{ color: shift.variance === 0 ? theme.success : theme.danger, fontWeight: "700" }}>{formatRp(shift.variance)}</Text>
                  </View>
                </View>
              </View>
            )}
            <Text style={[styles.label, { color: theme.textMuted }]}>Modal awal (Rp)</Text>
            <TextInput
              testID="shift-opening-input"
              value={openingStr}
              onChangeText={setOpeningStr}
              keyboardType="number-pad"
              style={[styles.input, { backgroundColor: theme.background, color: theme.text, borderColor: theme.border }]}
            />
            <Pressable testID="shift-open-btn" onPress={openShift} disabled={busy} style={[styles.btnPrimary, { backgroundColor: palette.brand, opacity: busy ? 0.6 : 1 }]}>
              {busy ? <ActivityIndicator color="white" /> : (
                <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
                  <Ionicons name="play" size={18} color="white" />
                  <Text style={styles.btnText}>Buka Shift</Text>
                </View>
              )}
            </Pressable>
          </View>
        )}

        {msg && <Text testID="shift-msg" style={{ color: theme.success, textAlign: "center", marginTop: spacing.md }}>{msg}</Text>}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  scroll: { padding: spacing.xl, gap: spacing.lg, paddingBottom: spacing.xxxl },
  title: { fontSize: 24, fontWeight: "800" },
  card: { padding: spacing.xl, borderRadius: radius.lg, gap: spacing.sm },
  cardHeader: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  statusDot: { width: 10, height: 10, borderRadius: 5 },
  statusText: { color: "rgba(255,255,255,0.95)", fontWeight: "700", fontSize: 12, letterSpacing: 1 },
  bigLabel: { color: "rgba(255,255,255,0.85)", marginTop: spacing.md },
  bigValue: { color: "white", fontSize: 32, fontWeight: "800" },
  section: { padding: spacing.lg, borderRadius: radius.lg, borderWidth: 1, gap: spacing.md },
  sectionTitle: { fontSize: 16, fontWeight: "800" },
  label: { fontSize: 13, fontWeight: "600" },
  input: { height: 52, borderRadius: radius.md, borderWidth: 1, paddingHorizontal: spacing.lg, fontSize: 18, fontWeight: "700" },
  btnPrimary: { height: 56, borderRadius: radius.lg, alignItems: "center", justifyContent: "center" },
  btnDanger: { height: 56, borderRadius: radius.lg, alignItems: "center", justifyContent: "center" },
  btnText: { color: "white", fontWeight: "800", fontSize: 16 },
  closedBox: { padding: spacing.md, borderRadius: radius.md, borderWidth: 1 },
});
