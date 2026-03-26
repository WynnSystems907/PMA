import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/app/**/*.{ts,tsx}",
    "./src/components/**/*.{ts,tsx}",
    "./src/lib/**/*.{ts,tsx}"
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          ink: "#102A43",
          accent: "#0EA5A6",
          panel: "#F8FAFC"
        }
      }
    }
  },
  plugins: []
};

export default config;
