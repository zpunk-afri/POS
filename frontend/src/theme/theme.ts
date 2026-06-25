/**
 * Design tokens for SmartPOS. Supports light + dark themes via useColorScheme().
 * All colors / spacing / radius from design_guidelines.json.
 */
import { useColorScheme } from "react-native";

export const palette = {
  brand: "#3B5BAD",
  brand600: "#34509A",
  brand700: "#2B4382",
  white: "#FFFFFF",
  black: "#0F1320",
};

const light = {
  primary: "#3B5BAD",
  primary600: "#34509A",
  primary700: "#2B4382",
  background: "#F4F6FA",
  surface: "#FFFFFF",
  surfaceAlt: "#E4E8F0",
  border: "#E4E8F0",
  text: "#232323",
  textMuted: "#5B6478",
  success: "#1F9D57",
  successBg: "#E7F6EE",
  danger: "#D64545",
  dangerBg: "#FBEAEA",
  info: "#2F74C0",
  brandHero: "#3B5BAD",
  onBrand: "#FFFFFF",
};

const dark = {
  primary: "#3B5BAD",
  primary600: "#34509A",
  primary700: "#2B4382",
  background: "#0F1320",
  surface: "#1A2033",
  surfaceAlt: "#2C3346",
  border: "#2C3346",
  text: "#FFFFFF",
  textMuted: "#A0A8BC",
  success: "#1F9D57",
  successBg: "#16321F",
  danger: "#D64545",
  dangerBg: "#34191A",
  info: "#2F74C0",
  brandHero: "#3B5BAD",
  onBrand: "#FFFFFF",
};

export type ThemeColors = typeof light;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
  xxl: 32,
  xxxl: 48,
};

export const radius = {
  xs: 6,
  sm: 9,
  md: 13,
  lg: 18,
  xl: 24,
  pill: 999,
};

export const typography = {
  // System fonts — bundled custom fonts removed to avoid network font loading issues.
  body: undefined as string | undefined,
  bodyMedium: undefined as string | undefined,
  bodyBold: undefined as string | undefined,
  display: undefined as string | undefined,
  displaySemiBold: undefined as string | undefined,
};

export function useTheme(): ThemeColors {
  const scheme = useColorScheme();
  return scheme === "dark" ? dark : light;
}

export const themeLight = light;
export const themeDark = dark;
