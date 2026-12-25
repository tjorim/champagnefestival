import { describe, expect, it } from "vitest";
import { isVisualThemeVariant } from "@/config/visualThemes";

const EXPECTED_THEMES = [
  {
    value: "refresh",
    label: "New",
    colorMode: "system",
    themeColors: { dark: "#100f0d", light: "#fbf4e6" },
  },
  {
    value: "classic",
    label: "Classic",
    colorMode: "dark",
    themeColors: { dark: "#121212", light: "#121212" },
  },
  {
    value: "riviera",
    label: "Riviera",
    colorMode: "light",
    themeColors: { dark: "#f7ecd2", light: "#f7ecd2" },
  },
  {
    value: "cuvee",
    label: "Cuvée",
    colorMode: "light",
    themeColors: { dark: "#0c231d", light: "#0c231d" },
  },
  {
    value: "remuage",
    label: "Remuage",
    colorMode: "light",
    themeColors: { dark: "#edf1f5", light: "#edf1f5" },
  },
  {
    value: "millesime",
    label: "Millésime",
    colorMode: "system",
    themeColors: { dark: "#14110e", light: "#f6f1e7" },
  },
  {
    value: "rose",
    label: "Rosé",
    colorMode: "system",
    themeColors: { dark: "#1c0e16", light: "#fbefea" },
  },
  {
    value: "affiche",
    label: "Affiche",
    colorMode: "light",
    themeColors: { dark: "#f3e8d2", light: "#f3e8d2" },
  },
  {
    value: "billet",
    label: "Billet",
    colorMode: "dark",
    themeColors: { dark: "#101a30", light: "#101a30" },
  },
] as const;

describe("visual theme registry", () => {
  it("accepts only registered visual theme variants", () => {
    for (const theme of EXPECTED_THEMES) {
      expect(isVisualThemeVariant(theme.value)).toBe(true);
    }

    for (const value of [null, undefined, "", "REMUAGE", "unknown", 42, {}]) {
      expect(isVisualThemeVariant(value)).toBe(false);
    }
  });
});
