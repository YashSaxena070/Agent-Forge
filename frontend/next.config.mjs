/** Previews of generated sites are framed by the run page, so they may be framed by this origin. */
const PREVIEW = "/api/proxy/engine/api/v1/preview";

const common = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  // ignored by browsers over plain http, so local development is unaffected
  { key: "Strict-Transport-Security", value: "max-age=31536000" },
];

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  poweredByHeader: false,
  // previews are served below ".../<token>/" and need that trailing slash for relative links to resolve
  skipTrailingSlashRedirect: true,
  async headers() {
    return [
      {
        // everything except previews: never framed (the page CSP is set per request in middleware)
        source: "/((?!api/proxy/engine/api/v1/preview/).*)",
        headers: [...common, { key: "X-Frame-Options", value: "DENY" }],
      },
      {
        // previews carry their own sandbox CSP and Referrer-Policy (no-referrer) from the engine;
        // adding ours too would send two conflicting policies
        source: `${PREVIEW}/:path*`,
        headers: [
          ...common.filter((h) => h.key !== "Referrer-Policy"),
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
        ],
      },
    ];
  },
};

export default nextConfig;
