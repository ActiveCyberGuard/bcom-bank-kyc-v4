/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "system-ui", "sans-serif"] },
      colors: {
        navy: { 50: "#f1f5fb", 100: "#dde6f5", 200: "#b9cbe9", 300: "#8aa6d6", 400: "#5a7fc0", 500: "#3a5fa6", 600: "#2b4a88", 700: "#1f3868", 800: "#142650", 900: "#0c1a3a", 950: "#070f26" },
        royal: { 50: "#eef3ff", 100: "#dbe5ff", 200: "#bccfff", 300: "#8eafff", 400: "#5a85ff", 500: "#3562f5", 600: "#2247e0", 700: "#1b38b8", 800: "#1a3190", 900: "#1a2f73" },
        accent: { 300: "#67e8f9", 400: "#22d3ee", 500: "#06b6d4", 600: "#0891b2" },
      },
      boxShadow: { soft: "0 1px 2px rgba(10,21,48,.04), 0 8px 24px -8px rgba(10,21,48,.10)", glow: "0 0 0 1px rgba(53,98,245,.25), 0 8px 30px -8px rgba(53,98,245,.45)" },
      keyframes: { rise: { from: { opacity: 0, transform: "translateY(6px)" }, to: { opacity: 1, transform: "none" } } },
      animation: { rise: "rise .35s ease-out both" },
    },
  },
  plugins: [],
};
