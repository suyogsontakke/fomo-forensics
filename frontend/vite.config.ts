import react from "@vitejs/plugin-react";
import tw from "@tailwindcss/vite";
const target = process.env.FOMO_API || "http://127.0.0.1:8799";
export default {
  plugins: [react(), tw()],
  server: { proxy: { "/api": target, "/health": target } },
};
