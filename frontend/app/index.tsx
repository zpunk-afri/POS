/**
 * Login screen. Shows password login first, then auto-pivots to PIN login
 * if the cached user has a PIN. Mirrors the eAZE split-screen layout on tablet.
 */
import { useEffect, useState } from "react";
import {
  ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View,
  useWindowDimensions,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useRouter } from "expo-router";
import { SafeAreaView } from "react-native-safe-area-context";

import { useAuth } from "@/src/auth/AuthContext";
import { authApi } from "@/src/api/client";
import { useTheme, palette, radius, spacing } from "@/src/theme/theme";

export default function LoginScreen() {
  const theme = useTheme();
  const router = useRouter();
  const { user, loading, signInWithPassword, signInWithPin } = useAuth();
  const { width } = useWindowDimensions();
  const isTablet = width >= 720;

  const [mode, setMode] = useState<"password" | "pin">("pin");
  const [username, setUsername] = useState("maya");
  const [password, setPassword] = useState("Cashier123!");
  const [pin, setPin] = useState("");
  const [pinUserId, setPinUserId] = useState<string | null>(null);
  const [pinUserName, setPinUserName] = useState<string>("Maya Kusuma");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // If a session exists, redirect to dashboard
  useEffect(() => {
    if (user && !loading) {
      router.replace("/(tabs)/dashboard");
    }
  }, [user, loading, router]);

  // Pre-fill pin user from cache (so the eAZE-style "Maya Kusuma" greeting can render)
  useEffect(() => {
    (async () => {
      const cached = await authApi.getCachedUser();
      if (cached?.has_pin) {
        setPinUserId(cached.id);
        setPinUserName(cached.full_name);
        setMode("pin");
      } else {
        setMode("password");
      }
    })();
  }, []);

  async function onPasswordSubmit() {
    setErr(null);
    setBusy(true);
    try {
      await signInWithPassword(username.trim(), password);
      router.replace("/(tabs)/dashboard");
    } catch (e: any) {
      setErr(e?.message ?? "Login gagal");
    } finally {
      setBusy(false);
    }
  }

  async function onPinPress(d: string) {
    if (busy) return;
    if (pin.length >= 6) return;
    const next = pin + d;
    setPin(next);
    if (next.length === 6 && pinUserId) {
      setBusy(true);
      setErr(null);
      try {
        await signInWithPin(pinUserId, next);
        setPin("");
        router.replace("/(tabs)/dashboard");
      } catch (e: any) {
        setErr(e?.message ?? "PIN salah");
        setPin("");
      } finally {
        setBusy(false);
      }
    }
  }

  function onPinBackspace() {
    if (busy) return;
    setPin((p) => p.slice(0, -1));
  }

  if (loading) {
    return (
      <View testID="login-loading" style={[styles.loadingFull, { backgroundColor: theme.background }]}>
        <ActivityIndicator color={palette.brand} size="large" />
      </View>
    );
  }

  return (
    <SafeAreaView edges={["top", "bottom"]} style={[styles.root, { backgroundColor: theme.background, flexDirection: isTablet ? "row" : "column" }]}>
      {/* Brand side */}
      <View testID="login-brand-pane" style={[styles.brand, { backgroundColor: palette.brand }]}>
        <View style={styles.brandTopRow}>
          <View style={styles.logoDot}>
            <Text style={styles.logoZ}>Z</Text>
          </View>
        </View>
        <View style={styles.brandBody}>
          <Text style={styles.brandTitle}>Selamat datang,</Text>
          <Text style={styles.brandTitle}>kasir SmartPOS.</Text>
          <Text style={styles.brandSubtitle}>
            Masuk dengan PIN untuk mulai melayani pelanggan.{"\n"}
            Aplikasi tetap jalan walau koneksi terputus.
          </Text>
        </View>
        <View style={styles.brandFooter}>
          <Ionicons name="phone-portrait-outline" size={14} color="rgba(255,255,255,0.8)" />
          <Text style={styles.brandFooterText}>Kasir-01 Senopati  ·  App v2.4.1</Text>
        </View>
      </View>

      {/* Auth side */}
      <View testID="login-form-pane" style={[styles.formPane, { backgroundColor: theme.background }]}>
        {mode === "pin" && pinUserId ? (
          <View style={styles.pinWrap}>
            <View style={[styles.avatarBox, { backgroundColor: palette.brand }]}>
              <Ionicons name="person" size={26} color="white" />
            </View>
            <Text style={[styles.userName, { color: theme.text }]}>{pinUserName}</Text>
            <Text style={[styles.userMeta, { color: theme.textMuted }]}>Cashier · eAZE Senopati</Text>

            <View style={styles.dotsRow}>
              {Array.from({ length: 6 }).map((_, i) => (
                <View key={i} style={[
                  styles.dot,
                  { backgroundColor: i < pin.length ? palette.brand : theme.surfaceAlt },
                ]} />
              ))}
            </View>
            <Text style={[styles.dotsHint, { color: theme.textMuted }]}>Masukkan 6 digit PIN</Text>

            {err && <Text testID="pin-error" style={[styles.error, { color: theme.danger }]}>{err}</Text>}

            <View style={styles.keypadGrid}>
              {["1","2","3","4","5","6","7","8","9"].map((d) => (
                <Pressable
                  key={d}
                  testID={`pin-keypad-${d}`}
                  onPress={() => onPinPress(d)}
                  style={({ pressed }) => [
                    styles.keypadBtn,
                    { backgroundColor: theme.surface, borderColor: theme.border, opacity: pressed ? 0.7 : 1 },
                  ]}
                >
                  <Text style={[styles.keypadText, { color: theme.text }]}>{d}</Text>
                </Pressable>
              ))}
              <Pressable testID="pin-keypad-password" onPress={() => setMode("password")} style={[styles.keypadBtn, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                <Ionicons name="shield-checkmark-outline" size={22} color={palette.brand} />
              </Pressable>
              <Pressable testID="pin-keypad-0" onPress={() => onPinPress("0")} style={[styles.keypadBtn, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                <Text style={[styles.keypadText, { color: theme.text }]}>0</Text>
              </Pressable>
              <Pressable testID="pin-keypad-backspace" onPress={onPinBackspace} style={[styles.keypadBtn, { backgroundColor: theme.surface, borderColor: theme.border }]}>
                <Ionicons name="backspace-outline" size={22} color={theme.text} />
              </Pressable>
            </View>

            <Pressable testID="login-switch-password" onPress={() => setMode("password")}>
              <Text style={[styles.linkText, { color: palette.brand }]}>Lupa PIN? Login dengan password</Text>
            </Pressable>
          </View>
        ) : (
          <View style={styles.pwWrap}>
            <Text style={[styles.userName, { color: theme.text, marginBottom: spacing.xs }]}>Masuk Akun</Text>
            <Text style={[styles.userMeta, { color: theme.textMuted, marginBottom: spacing.xl }]}>Gunakan username dan password</Text>
            <Text style={[styles.label, { color: theme.textMuted }]}>Username</Text>
            <TextInput
              testID="login-username-input"
              value={username}
              onChangeText={setUsername}
              autoCapitalize="none"
              autoCorrect={false}
              style={[styles.input, { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border }]}
              placeholder="username"
              placeholderTextColor={theme.textMuted}
            />
            <Text style={[styles.label, { color: theme.textMuted }]}>Password</Text>
            <TextInput
              testID="login-password-input"
              value={password}
              onChangeText={setPassword}
              secureTextEntry
              autoCapitalize="none"
              style={[styles.input, { backgroundColor: theme.surface, color: theme.text, borderColor: theme.border }]}
              placeholder="••••••••"
              placeholderTextColor={theme.textMuted}
            />
            {err && <Text testID="login-error" style={[styles.error, { color: theme.danger }]}>{err}</Text>}
            <Pressable
              testID="login-submit-button"
              onPress={onPasswordSubmit}
              disabled={busy}
              style={({ pressed }) => [
                styles.submit,
                { backgroundColor: palette.brand, opacity: busy ? 0.6 : pressed ? 0.85 : 1 },
              ]}
            >
              {busy
                ? <ActivityIndicator color="white" />
                : <Text style={styles.submitText}>Masuk</Text>}
            </Pressable>
            {pinUserId && (
              <Pressable testID="login-switch-pin" onPress={() => { setErr(null); setMode("pin"); }}>
                <Text style={[styles.linkText, { color: palette.brand, marginTop: spacing.lg }]}>Gunakan PIN saja</Text>
              </Pressable>
            )}
            <View style={[styles.hint, { backgroundColor: theme.surface, borderColor: theme.border }]}>
              <Text style={[styles.hintText, { color: theme.textMuted }]}>
                Demo akun:{"\n"}maya / Cashier123! (PIN 123456){"\n"}admin / Admin123! (PIN 999999)
              </Text>
            </View>
          </View>
        )}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  loadingFull: { flex: 1, alignItems: "center", justifyContent: "center" },
  brand: { flex: 1, padding: spacing.xxl, justifyContent: "space-between", minHeight: 240 },
  brandTopRow: { flexDirection: "row" },
  logoDot: {
    width: 48, height: 48, borderRadius: radius.lg, backgroundColor: "rgba(255,255,255,0.15)",
    alignItems: "center", justifyContent: "center",
  },
  logoZ: { color: "white", fontSize: 24, fontWeight: "800" },
  brandBody: { gap: spacing.md },
  brandTitle: { color: "white", fontSize: 38, fontWeight: "800", lineHeight: 44 },
  brandSubtitle: { color: "rgba(255,255,255,0.85)", fontSize: 14, lineHeight: 22, marginTop: spacing.md },
  brandFooter: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  brandFooterText: { color: "rgba(255,255,255,0.8)", fontSize: 13 },

  formPane: { flex: 1, padding: spacing.xl, alignItems: "center", justifyContent: "center" },
  pinWrap: { width: "100%", maxWidth: 360, alignItems: "center" },
  pwWrap: { width: "100%", maxWidth: 360 },
  avatarBox: {
    width: 56, height: 56, borderRadius: radius.lg,
    alignItems: "center", justifyContent: "center", marginBottom: spacing.md,
  },
  userName: { fontSize: 22, fontWeight: "700" },
  userMeta: { fontSize: 13, marginTop: 4 },
  dotsRow: { flexDirection: "row", gap: spacing.sm, marginTop: spacing.xl },
  dot: { width: 14, height: 14, borderRadius: 7 },
  dotsHint: { marginTop: spacing.sm, fontSize: 13 },
  error: { marginTop: spacing.md, fontSize: 14, textAlign: "center" },
  keypadGrid: {
    marginTop: spacing.xl,
    width: 280, flexDirection: "row", flexWrap: "wrap",
    justifyContent: "space-between", gap: spacing.md,
  },
  keypadBtn: {
    width: 80, height: 80, borderRadius: 999, borderWidth: 1,
    alignItems: "center", justifyContent: "center",
  },
  keypadText: { fontSize: 28, fontWeight: "600" },
  linkText: { marginTop: spacing.xl, fontWeight: "700" },

  label: { marginTop: spacing.lg, marginBottom: spacing.xs, fontSize: 13, fontWeight: "600" },
  input: {
    height: 52, borderWidth: 1, borderRadius: radius.md, paddingHorizontal: spacing.lg, fontSize: 16,
  },
  submit: {
    marginTop: spacing.xl, height: 56, borderRadius: radius.lg,
    alignItems: "center", justifyContent: "center",
  },
  submitText: { color: "white", fontSize: 17, fontWeight: "700" },
  hint: { marginTop: spacing.xl, padding: spacing.md, borderRadius: radius.md, borderWidth: 1 },
  hintText: { fontSize: 12, lineHeight: 18 },
});
