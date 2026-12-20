import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  darkMode: ["selector", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg-canvas)",
        surface: "var(--bg-surface)",
        raised: "var(--bg-raised)",
        subtle: "var(--border-subtle)",
        strong: "var(--border-strong)",
        primary: "var(--text-primary)",
        secondary: "var(--text-secondary)",
        tertiary: "var(--text-tertiary)",
        accent: "var(--accent)",
        "accent-subtle": "var(--accent-subtle)",
        success: "var(--success)",
        warning: "var(--warning)",
        danger: "var(--danger)",
        info: "var(--info)",
        restricted: "var(--restricted)",
        navy: "var(--navy)",
        "navy-soft": "var(--navy-soft)",
        brand: "var(--accent)",
        "brand-bright": "var(--accent-bright)",
        ink: "var(--text-primary)",
        muted: {
          DEFAULT: "var(--muted)",
          foreground: "var(--muted-foreground)",
        },
        background: "var(--background)",
        foreground: "var(--foreground)",
        border: "var(--border)",
        ring: "var(--ring)",
        line: "var(--border-subtle)",
        softblue: "var(--tile-blue)",
        mint: "var(--tile-green)",
        lavender: "var(--tile-lavender)",
      },
      fontFamily: {
        sans: [
          "Archivo",
          "Inter",
          "Geist Sans",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
      },
      borderRadius: {
        chip: "6px",
        control: "10px",
        card: "14px",
      },
      spacing: {
        "4.5": "1.125rem",
      },
      boxShadow: {
        popover: "0 12px 32px rgba(10, 10, 10, 0.14)",
        card: "0 1px 2px rgba(10, 10, 10, 0.04)",
        panel: "0 2px 8px rgba(10, 10, 10, 0.05)",
        brand: "3px 3px 0 rgba(10, 10, 10, 1)",
      },
      maxWidth: {
        reading: "1040px",
      },
    },
  },
  plugins: [],
};

export default config;
