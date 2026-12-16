import type { NextConfig } from "next";

// The dashboard renders on the client and reads everything from the FastAPI
// backend over fetch and SSE, so server component caching is not used.
// On Vercel there is no backend, so the build is the read-only showcase of recorded debates.
const showcase = process.env.NEXT_PUBLIC_SHOWCASE ?? (process.env.VERCEL ? "1" : "");

const nextConfig: NextConfig = {
  env: { NEXT_PUBLIC_SHOWCASE: showcase },
  // "standalone" is for the Docker image; Vercel does its own packaging.
  output: process.env.VERCEL ? undefined : "standalone",
  async redirects() {
    if (showcase !== "1") return [];
    return ["/settings", "/history"].map((source) => ({ source, destination: "/", permanent: false }));
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
