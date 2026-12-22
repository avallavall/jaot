import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";
import createMDX from "@next/mdx";
import remarkGfm from "remark-gfm";
import remarkFrontmatter from "remark-frontmatter";
import remarkMdxFrontmatter from "remark-mdx-frontmatter";
import { remarkCodeTabs } from "./lib/remark-code-tabs.mjs";
import rehypePrettyCode from "rehype-pretty-code";
import rehypeSlug from "rehype-slug";
import rehypeAutolinkHeadings from "rehype-autolink-headings";

const withNextIntl = createNextIntlPlugin();

const nextConfig: NextConfig = {
  // The build type-checks with tsconfig.build.json, which leaves the tests
  // out. On Next.js 16.3 the image build type-checked a unit test that imports
  // e2e/, which .dockerignore keeps out of the image, and the production build
  // failed on a file that never ships. `tsc` still checks the tests through
  // tsconfig.json.
  typescript: { tsconfigPath: "tsconfig.build.json" },
  output: "standalone",
  pageExtensions: ["js", "jsx", "md", "mdx", "ts", "tsx"],
  skipTrailingSlashRedirect: true,
  experimental: {
    // The /api rewrites proxy large solve payloads (a 200x200 TFM scenario is a
    // ~27MB problem body); Next's default 30s proxy timeout turned slow-but-alive
    // API calls into opaque 500s (live 2026-07-04).
    proxyTimeout: 120_000,
    // Next buffers proxied request bodies and silently TRUNCATES them at 10MB by
    // default, so the >10MB TFM scenario payloads reached the API cut short →
    // ECONNRESET at the proxy → opaque "NetworkError"/500 rows (live 2026-07-04).
    // 50mb matches the API's own request-body cap, which stays authoritative.
    proxyClientMaxBodySize: "50mb",
  },
  images: {
    formats: ["image/avif", "image/webp"],
  },
  webpack(config) {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const path = require("path");
    config.resolve.alias["@content"] = path.resolve(process.cwd(), "content");
    return config;
  },
  // The old visual builder. Its addresses live on in bookmarks and in saved
  // runs, so each one opens the studio page that took its place. The template
  // ones carried the catalog id, `official_knapsack`; the gallery finds a card by
  // the id without the prefix.
  async redirects() {
    return ["", "/:locale(en|es|ca|fr|de)"].flatMap((source) => {
      const target = source && "/:locale";
      return [
        ["/builder/templates/official_:id", "/studio/templates?q=:id"],
        ["/builder/templates/:id", "/studio/templates?q=:id"],
        ["/builder/templates", "/studio/templates"],
        ["/builder/:path*", "/studio"],
      ].map(([from, to]) => ({
        source: `${source}${from}`,
        destination: `${target}${to}`,
        permanent: true,
      }));
    });
  },
  async rewrites() {
    const apiUrl =
      process.env.API_PROXY_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";
    return [
      {
        source: "/api/:path(.*)",
        destination: `${apiUrl}/api/:path`,
      },
      // AI discovery documents
      {
        source: "/.well-known/llms.txt",
        destination: `${apiUrl}/.well-known/llms.txt`,
      },
      {
        source: "/.well-known/llms-full.txt",
        destination: `${apiUrl}/.well-known/llms-full.txt`,
      },
      // MCP endpoint
      {
        source: "/mcp",
        destination: `${apiUrl}/api/v2/mcp`,
      },
      {
        source: "/mcp/:path*",
        destination: `${apiUrl}/api/v2/mcp/:path*`,
      },
    ];
  },
};

const withMDX = createMDX({
  options: {
    remarkPlugins: [remarkGfm, remarkFrontmatter, remarkMdxFrontmatter, remarkCodeTabs],
    rehypePlugins: [
      rehypeSlug,
      [rehypeAutolinkHeadings, { behavior: "wrap" }],
      [rehypePrettyCode, {
        theme: { light: "github-light", dark: "github-dark-dimmed" },
        keepBackground: false,
      }],
    ],
  },
});

export default withNextIntl(withMDX(nextConfig));
