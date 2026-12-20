/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // The dev server is reached through a proxy in hosted sandboxes (the
  // preview host is not localhost), and Next refuses cross-origin dev
  // requests by default. Named here so `npm run dev` works behind the preview
  // proxy as well as on a laptop; production serves a static build.
  allowedDevOrigins: ["localhost", "127.0.0.1", "*.e2b.app"],
  // D43: same-origin in production (Caddy proxies); in dev the API is the
  // FastAPI core on :8000, proxied through Next so the browser sees one origin
  async rewrites() {
    const api = process.env.EMPORION_API_URL || "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};

export default nextConfig;
