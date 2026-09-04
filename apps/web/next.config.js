/** @type {import('next').NextConfig} */
const nextConfig = {
  async redirects() {
    return [
      // /vol-expansion/[symbol] was folded into the canonical /symbol/[symbol] coin hub
      // (Vol-Expansion tab) — keep the old path resolvable instead of 404ing it.
      { source: "/vol-expansion/:symbol", destination: "/symbol/:symbol?tab=vol-expansion", permanent: false },
      // Activity / Flow / Vol-Expansion (list) boards were merged into one unified /market
      // board — keep all three old paths resolvable instead of 404ing them.
      { source: "/activity", destination: "/market", permanent: false },
      { source: "/flow", destination: "/market", permanent: false },
      { source: "/vol-expansion", destination: "/market", permanent: false },
    ];
  },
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
