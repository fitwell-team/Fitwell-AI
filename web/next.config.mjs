/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // @gradio/client contains Node-only file code (fs/promises) that never runs in the browser.
  // Tell the browser build to leave it out, or every page fails with "Can't resolve 'fs/promises'".
  webpack: (config, { isServer }) => {
    if (!isServer) {
      config.resolve.alias = { ...config.resolve.alias, "fs/promises": false };
      config.resolve.fallback = { ...config.resolve.fallback, fs: false, path: false, os: false };
    }
    return config;
  },
};
export default nextConfig;
