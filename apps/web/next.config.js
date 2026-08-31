/** @type {import('next').NextConfig} */
const nextConfig = {
  async rewrites() {
    const api = process.env.API_INTERNAL_URL || "http://127.0.0.1:8000";
    return [
      { source: "/v1/:path*", destination: `${api}/v1/:path*` },
      { source: "/api/v1/:path*", destination: `${api}/api/v1/:path*` },
      { source: "/ws/:path*", destination: `${api}/ws/:path*` },
      { source: "/health/:path*", destination: `${api}/health/:path*` },
      { source: "/health", destination: `${api}/health` },
      { source: "/metrics", destination: `${api}/metrics` },
    ];
  },
};

module.exports = nextConfig;
