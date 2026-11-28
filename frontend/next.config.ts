import type { NextConfig } from "next";

// The dashboard renders on the client and reads everything from the FastAPI
// backend over fetch and SSE, so server component caching is not used.
const nextConfig: NextConfig = {
  output: "standalone",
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
