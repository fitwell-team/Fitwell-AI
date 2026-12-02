import { builtinModules } from "module";

// @gradio/client ships Node-only code (fs/promises, net, tls, http, zlib…) that never runs in the browser.
// Leave every Node built-in out of the browser build, or every page fails with "Can't resolve '…'".
const nodeOnly = Object.fromEntries(
  builtinModules.flatMap((m) => [[m, false], [`node:${m}`, false]]),
);

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  webpack: (config, { isServer }) => {
    if (!isServer) {
      config.resolve.alias = { ...config.resolve.alias, ...nodeOnly };
      config.resolve.fallback = { ...config.resolve.fallback, ...nodeOnly };
    }
    return config;
  },
};
export default nextConfig;
