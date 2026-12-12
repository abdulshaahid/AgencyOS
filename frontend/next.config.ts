import type { NextConfig } from "next";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

/** NEXT_OUTPUT=export builds plain static files (out/) that Django serves itself, for hosts that run only
 *  Python (e.g. PythonAnywhere). See `pnpm build:static` and backend apps/core/frontend.py. */
const staticExport = process.env.NEXT_OUTPUT === "export";

const nextConfig: NextConfig = staticExport
  ? {
      output: "export",
      // The export is written into distDir: out/. A separate folder also keeps `next dev` (.next/) undisturbed.
      distDir: "out",
      poweredByHeader: false,
      images: { unoptimized: true },
    }
  : {
      poweredByHeader: false,
      // The browser only ever talks to this origin; Django sits behind /api.
      async rewrites() {
        return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
      },
      output: "standalone",
    };

export default nextConfig;
