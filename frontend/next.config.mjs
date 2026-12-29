const backend = process.env.API_ORIGIN || "http://127.0.0.1:8000";

export default {
  devIndicators: false,
  allowedDevOrigins: ["localhost", "127.0.0.1", "10.0.0.227"],
  // Leave room for multipart headers around a 50 MB judge CSV.
  experimental: { proxyClientMaxBodySize: "52mb" },
  async rewrites() {
    return [{ source: "/api/:path*", destination: backend + "/api/:path*" }];
  },
};
