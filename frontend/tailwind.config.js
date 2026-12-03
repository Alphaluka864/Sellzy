export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: { extend: {
    fontFamily: { sans: ["Plus Jakarta Sans", "system-ui", "sans-serif"] },
    colors: {
      brand: { DEFAULT: "#0A7A6F", dark: "#065F5B", sidebar: "#066A66", mint: "#E3F3EC", soft: "#D9F0E6" },
      label: "#E9D84A",
      card: { blue: "#B9ECEC", yellow: "#FFF1A8", green: "#C3F2B0", pink: "#FFDDEB" },
    },
  } },
};
