import { builtinModules } from "module";

// "HetaKalyani/fitwell-model-server" -> "hetakalyani-fitwell-model-server.hf.space"
const SPACE = process.env.NEXT_PUBLIC_MODEL_SPACE || "HetaKalyani/fitwell-model-server";
const SPACE_HOST = SPACE.toLowerCase().replace(/[/_.]/g, "-") + ".hf.space";

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Gradio 5 refuses requests from a localhost page to an online Space (CORS), so while testing on
  // localhost the page calls /hf-space/… on this server, which forwards to the Space (lib/api.ts).
  async rewrites() {
    return [{ source: "/hf-space/:path*", destination: `https://${SPACE_HOST}/:path*` }];
  },
  // @gradio/client ships Node-only code (fs/promises, net, tls…) that never runs in the browser.
  // Leave those Node built-ins out of the browser build, or pages fail with "Can't resolve '…'".
  // Keep the ones Next.js already provides for the browser (process, buffer, events, util…).
  webpack: (config, { isServer }) => {
    if (!isServer) {
      const provided = config.resolve.fallback || {};
      const keep = new Set(["process", "buffer", "events", "util", "url", "path", "stream", "string_decoder",
        "querystring", "punycode", "assert", "timers", "constants", "crypto", "os", "http", "https", "zlib",
        "vm", "tty", "domain", "sys", ...Object.keys(provided)]);
      const off = {};
      for (const m of builtinModules) {
        if (keep.has(m) || m.startsWith("_")) continue;
        off[m] = false;
        off[`node:${m}`] = false;
      }
      config.resolve.alias = { ...config.resolve.alias, ...off };
      config.resolve.fallback = { ...provided, ...off };
    }
    return config;
  },
};
export default nextConfig;
