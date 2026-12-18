import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#04070e",
          900: "#070d18",
          850: "#091221",
          800: "#0c1728",
        },
        reactor: {
          DEFAULT: "#43e5ff",
          soft: "#9af3ff",
          dim: "#1b93ad",
        },
        amberish: "#ffb86b",
      },
      fontFamily: {
        sans: [
          '"Segoe UI"',
          "Inter",
          "system-ui",
          "-apple-system",
          '"Nirmala UI"',
          '"Noto Sans Tamil"',
          "Latha",
          "sans-serif",
        ],
        mono: ['"Cascadia Code"', '"JetBrains Mono"', "Consolas", "monospace"],
      },
      boxShadow: {
        glow: "0 0 40px rgba(67, 229, 255, 0.12)",
        "glow-sm": "0 0 18px rgba(67, 229, 255, 0.18)",
      },
      keyframes: {
        "ring-pulse": {
          "0%, 100%": { opacity: "0.55", transform: "scale(1)" },
          "50%": { opacity: "1", transform: "scale(1.06)" },
        },
        "float-slow": {
          "0%, 100%": { transform: "translateY(0px)" },
          "50%": { transform: "translateY(-6px)" },
        },
        "dot-breathe": {
          "0%, 80%, 100%": { opacity: "0.25", transform: "translateY(0)" },
          "40%": { opacity: "1", transform: "translateY(-3px)" },
        },
      },
      animation: {
        "ring-pulse": "ring-pulse 4.5s ease-in-out infinite",
        "float-slow": "float-slow 6s ease-in-out infinite",
        "dot-breathe": "dot-breathe 1.2s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};

export default config;
