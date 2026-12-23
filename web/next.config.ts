import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  env: {
    // "static" reads public/snapshot (no backend); "live" calls the FastAPI backend.
    // An explicit NEXT_PUBLIC_DATA_MODE wins; otherwise Vercel builds (VERCEL=1)
    // are static and everything else, including local dev, is live.
    NEXT_PUBLIC_DATA_MODE: process.env.NEXT_PUBLIC_DATA_MODE ?? (process.env.VERCEL ? "static" : "live"),
  },
  cacheComponents: true,
  partialPrefetching: true,
  // Keep the scaffold lean: don't let `next dev` / `next build` write AGENTS.md.
  agentRules: false,
  experimental: { agentUpgrade: false },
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
