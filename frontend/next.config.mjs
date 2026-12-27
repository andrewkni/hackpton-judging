const backend = process.env.API_ORIGIN || "http://127.0.0.1:8000";

export default {
  devIndicators: false,
  experimental: { proxyClientMaxBodySize: "32mb" },
  async rewrites() {
    return [{ source: "/api/:path*", destination: backend + "/api/:path*" }];
  },
};
