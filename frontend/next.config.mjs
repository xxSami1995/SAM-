/** Static export: the build in ./out is served by Caddy; the API lives at /api on the same domain. */
const nextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
};
export default nextConfig;
