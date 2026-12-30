export default {
  devIndicators: false,
  experimental: { proxyTimeout: 165000, proxyClientMaxBodySize: 30000000 },
  turbopack: { root: process.cwd() },
  async rewrites() {
    const backend = process.env.BACKEND_URL || "http://127.0.0.1:8080";
    return [
      "/api",
      "/hooks/github",
      "/oauth2/authorization/github",
      "/login/oauth2/code/github",
    ].map((source) => ({ source, destination: backend + source }));
  },
};
