import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  skipTrailingSlashRedirect: true,

  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
        ],
      },
    ];
  },
  async rewrites() {
    // Docker builds always set INTERNAL_API_URL (a build argument, default http://backend:8000). Builds outside Docker,
    // such as CI's QA smoke build, may not, and an unset value would produce invalid "undefined/..." rewrites, so fall
    // back to the backend's address when it runs outside Docker.
    const backend = process.env.INTERNAL_API_URL || "http://localhost:8000";

    return [
      {
        source: "/_allauth/:path*",
        destination: `${backend}/_allauth/:path*`,
      },
      {
        source: "/csrf/",
        destination: `${backend}/csrf/`,
      },
      {
        source: "/api/:path*/",
        destination: `${backend}/api/:path*/`,
      },
      {
        source: "/api/:path*",
        destination: `${backend}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
