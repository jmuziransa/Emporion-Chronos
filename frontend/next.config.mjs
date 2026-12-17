/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // D43: same-origin in production (Caddy proxies); in dev the API is the
  // FastAPI core on :8000, proxied through Next so the browser sees one origin
  async rewrites() {
    const api = process.env.EMPORION_API_URL || "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};

export default nextConfig;
