import type { Config } from "tailwindcss";

/**
 * AgentForge design tokens.
 * Base: near-black neutrals with hairline borders. The accent is the spark: violet light with a
 * hot orange core. Work in progress glows ember (orange), the spark's violet marks what waits on
 * you, finished and live things are quenched (cyan), and errors run crimson.
 */
export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        steel: {
          950: "#020203",
          900: "#060608",
          850: "#0c0c0f",
          800: "#131317",
          700: "#1e1e24",
          600: "#2c2c34",
          500: "#44444e",
          400: "#7c7c87",
          300: "#a3a3ad",
          200: "#cacad2",
          100: "#ededf1",
        },
        molten: "#b4a0ff",
        spark: { DEFAULT: "#7c5cff", deep: "#4b2fd1" },
        ember: "#ff8a3d",
        heat: "#f0506e",
        whitehot: "#f3efff",
        quench: { DEFAULT: "#5fe3d8", deep: "#1f8f8a" },
      },
      fontFamily: {
        display: ['"Geist Variable"', "system-ui", "sans-serif"],
        sans: ['"Geist Variable"', "system-ui", "sans-serif"],
        mono: ['"Geist Mono Variable"', "ui-monospace", "monospace"],
      },
      backgroundImage: {
        molten: "linear-gradient(100deg, #ece6ff 0%, #b4a0ff 32%, #8b6cff 64%, #ff8a3d 100%)",
        "steel-sheen": "linear-gradient(180deg, rgba(255,255,255,0.035), rgba(255,255,255,0) 40%)",
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(180,160,255,0.35), 0 10px 40px -10px rgba(124,92,255,0.6)",
        quench: "0 0 0 1px rgba(95,227,216,0.35), 0 10px 40px -12px rgba(95,227,216,0.45)",
        panel: "0 1px 0 0 rgba(255,255,255,0.04) inset, 0 30px 60px -40px rgba(0,0,0,0.9)",
        pill: "0 0 0 1px rgba(255,255,255,0.08), 0 8px 30px -10px rgba(124,92,255,0.55)",
      },
      keyframes: {
        "heat-pulse": {
          "0%,100%": { opacity: "0.55", transform: "scale(1)" },
          "50%": { opacity: "1", transform: "scale(1.12)" },
        },
        "border-spin": { to: { "--angle": "360deg" } },
        shimmer: { "0%": { backgroundPosition: "-200% 0" }, "100%": { backgroundPosition: "200% 0" } },
        rise: {
          "0%": { transform: "translateY(0) scale(1)", opacity: "0" },
          "15%": { opacity: "1" },
          "100%": { transform: "translateY(-46px) scale(0.3)", opacity: "0" },
        },
        dash: { to: { strokeDashoffset: "-24" } },
        marquee: { to: { transform: "translateX(-50%)" } },
        "pixel-blink": { "0%,100%": { opacity: "0.25" }, "50%": { opacity: "1" } },
      },
      animation: {
        "heat-pulse": "heat-pulse 1.6s ease-in-out infinite",
        shimmer: "shimmer 2.4s linear infinite",
        rise: "rise 1.4s ease-out infinite",
        dash: "dash 0.8s linear infinite",
        marquee: "marquee 40s linear infinite",
      },
    },
  },
  plugins: [],
} satisfies Config;
