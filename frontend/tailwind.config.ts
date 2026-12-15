import type { Config } from "tailwindcss";

/**
 * AgentForge design tokens.
 * Base: blued steel. Status is expressed as temperature: work in progress glows hot
 * (molten → ember), finished and live things are quenched (cyan). Errors run crimson.
 */
export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        steel: {
          950: "#0b1220",
          900: "#0f1626",
          850: "#131c30",
          800: "#172036",
          700: "#202b45",
          600: "#2b3858",
          500: "#3d4c71",
          400: "#64739a",
          300: "#8c97b2",
          200: "#b9c1d6",
          100: "#e8ecf5",
        },
        molten: "#ffc24b",
        ember: "#ff8a3d",
        heat: "#e8466b",
        whitehot: "#fff1c7",
        quench: { DEFAULT: "#5fe3d8", deep: "#1f8f8a" },
      },
      fontFamily: {
        display: ['"Big Shoulders Display Variable"', "Impact", "sans-serif"],
        sans: ['"Instrument Sans Variable"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono Variable"', "ui-monospace", "monospace"],
      },
      backgroundImage: {
        molten: "linear-gradient(100deg, #fff1c7 0%, #ffc24b 22%, #ff8a3d 58%, #e8466b 100%)",
        "steel-sheen": "linear-gradient(180deg, rgba(255,255,255,0.045), rgba(255,255,255,0) 40%)",
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(255,194,75,0.35), 0 10px 40px -10px rgba(255,138,61,0.55)",
        quench: "0 0 0 1px rgba(95,227,216,0.35), 0 10px 40px -12px rgba(95,227,216,0.45)",
        panel: "0 1px 0 0 rgba(255,255,255,0.04) inset, 0 20px 50px -30px rgba(0,0,0,0.8)",
      },
      keyframes: {
        "heat-pulse": {
          "0%,100%": { opacity: "0.55", transform: "scale(1)" },
          "50%": { opacity: "1", transform: "scale(1.12)" },
        },
        "border-spin": { to: { "--angle": "360deg" } },
        shimmer: { "0%": { backgroundPosition: "-200% 0" }, "100%": { backgroundPosition: "200% 0" } },
        "rise": {
          "0%": { transform: "translateY(0) scale(1)", opacity: "0" },
          "15%": { opacity: "1" },
          "100%": { transform: "translateY(-46px) scale(0.3)", opacity: "0" },
        },
        "dash": { to: { strokeDashoffset: "-24" } },
      },
      animation: {
        "heat-pulse": "heat-pulse 1.6s ease-in-out infinite",
        shimmer: "shimmer 2.4s linear infinite",
        rise: "rise 1.4s ease-out infinite",
        dash: "dash 0.8s linear infinite",
      },
    },
  },
  plugins: [],
} satisfies Config;
