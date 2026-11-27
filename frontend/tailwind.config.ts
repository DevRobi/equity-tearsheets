import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        // "brand" retained for back-compat with existing components,
        // but aliased to the neutral white-on-black system.
        brand: {
          50: "#ffffff",
          100: "#f5f5f5",
          200: "#e5e5e5",
          300: "rgba(255,255,255,0.64)",
          400: "rgba(255,255,255,0.5)",
          500: "rgba(255,255,255,0.9)",
          600: "rgba(255,255,255,0.75)",
          700: "rgba(255,255,255,0.6)",
          800: "rgba(255,255,255,0.4)",
          900: "rgba(255,255,255,0.2)",
        },
        ink: {
          0: "#000000",
          50: "#0a0a0a",
          100: "#111111",
          200: "#161616",
          300: "#1f1f1f",
        },
      },
      fontFamily: {
        sans: [
          "var(--font-sans)",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Inter",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
        mono: [
          "var(--font-mono)",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "monospace",
        ],
        display: [
          "var(--font-sans)",
          "ui-sans-serif",
          "system-ui",
          "sans-serif",
        ],
      },
      letterSpacing: {
        tightest: "-0.04em",
        "tight-2": "-0.025em",
      },
      transitionTimingFunction: {
        smooth: "cubic-bezier(0.16, 1, 0.3, 1)",
      },
      keyframes: {
        // Avoid fading from opacity:0 — if the animation fails to run, content stays visible.
        rise: {
          "0%": { transform: "translateY(14px)", filter: "blur(3px)" },
          "100%": { transform: "translateY(0)", filter: "blur(0)" },
        },
        fadeIn: {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
      },
      animation: {
        rise: "rise 900ms cubic-bezier(0.16, 1, 0.3, 1) both",
        "fade-in": "fadeIn 700ms cubic-bezier(0.16, 1, 0.3, 1) both",
      },
      boxShadow: {
        card: "0 1px 2px rgba(0,0,0,0.04), 0 1px 3px rgba(0,0,0,0.08)",
        "glow-sm": "0 0 0 1px rgba(255,255,255,0.06), 0 10px 40px -10px rgba(255,255,255,0.08)",
      },
    },
  },
  plugins: [],
};

export default config;
