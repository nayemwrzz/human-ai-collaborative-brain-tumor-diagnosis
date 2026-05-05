import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        clinical: {
          ink: "#18212f",
          muted: "#65758b",
          line: "#dbe3ec",
          panel: "#f7fafc",
          blue: "#2563eb",
          teal: "#0f766e",
          red: "#dc2626"
        }
      }
    }
  },
  plugins: []
} satisfies Config;
