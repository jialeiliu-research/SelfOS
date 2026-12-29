import { defineConfig } from "vite";
const api = {
  target: "http://127.0.0.1:7070",
  changeOrigin: true,
  configure(proxy) {
    proxy.on("proxyReq", (request) =>
      request.setHeader("origin", "http://127.0.0.1:7070"),
    );
  },
};
export default defineConfig({
  base: "/react-assets/",
  server: {
    host: "127.0.0.1",
    port: 1421,
    strictPort: true,
    proxy: { "/auth": api, "/__": api, "/chat": api },
  },
});
