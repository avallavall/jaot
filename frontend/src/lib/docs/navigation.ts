export interface DocsNavItem {
  title: string;
  slug?: string;
  children?: DocsNavItem[];
}

export const docsNavigation: DocsNavItem[] = [
  {
    title: "Getting Started",
    children: [
      { title: "Introduction", slug: "getting-started/introduction" },
      { title: "Quick Start", slug: "getting-started/quick-start" },
      { title: "Concepts", slug: "getting-started/concepts" },
      { title: "Authentication", slug: "getting-started/authentication" },
    ],
  },
  {
    title: "Model Workspace",
    children: [
      { title: "The Model Workspace", slug: "studio/model-workspace" },
      { title: "Visual Canvas", slug: "studio/visual-canvas" },
      { title: "JSON Editor", slug: "studio/json-editor" },
      { title: "JModel DSL", slug: "studio/jmodel-dsl" },
      { title: "Versioning", slug: "studio/versioning" },
      { title: "Datasets & Scenarios", slug: "studio/datasets-scenarios" },
      { title: "Importing & Exporting Files", slug: "studio/importing-files" },
      { title: "Analyzing Results", slug: "studio/analyzing-results" },
      { title: "Comparing Solvers", slug: "studio/comparing-solvers" },
    ],
  },
  {
    title: "AI Builder",
    children: [
      { title: "Building with AI", slug: "ai-builder/building-with-ai" },
      { title: "Templates Gallery", slug: "ai-builder/templates-gallery" },
      { title: "Understanding Your Solution", slug: "ai-builder/understanding-your-solution" },
      { title: "Why Is My Model Infeasible?", slug: "ai-builder/why-is-my-model-infeasible" },
      { title: "Bring Your Own API Key", slug: "ai-builder/bring-your-own-api-key" },
    ],
  },
  {
    title: "Marketplace",
    children: [
      { title: "Browsing Models", slug: "marketplace/browsing-models" },
      { title: "Publishing Models", slug: "marketplace/publishing-models" },
      { title: "Favorites & Reviews", slug: "marketplace/favorites-and-reviews" },
      { title: "Authors", slug: "marketplace/authors" },
    ],
  },
  {
    title: "MCP Integration",
    children: [
      { title: "Overview", slug: "mcp/overview" },
    ],
  },
  {
    title: "API Reference",
    children: [
      { title: "Solve", slug: "api/solve" },
      { title: "Models", slug: "api/models" },
      { title: "Solver Comparison", slug: "api/solver-comparison" },
      { title: "Executions", slug: "api/executions" },
      { title: "API Keys", slug: "api/api-keys" },
      { title: "Notifications", slug: "api/notifications" },
      { title: "Triggers", slug: "api/triggers" },
      { title: "Versions", slug: "api/versions" },
      { title: "Webhooks", slug: "api/webhooks" },
      { title: "Health", slug: "api/health" },
      { title: "Admin", slug: "api/admin" },
      { title: "WebSocket Protocol", slug: "api/websocket" },
      { title: "Datasets", slug: "api/datasets" },
      { title: "JModel", slug: "api/jmodel" },
      { title: "Templates, Import & Export", slug: "api/import-export" },
      { title: "Analytics", slug: "api/analytics" },
      { title: "Workspaces", slug: "api/workspaces" },
    ],
  },
  {
    title: "Reference",
    children: [
      { title: "Error Reference", slug: "reference/errors" },
      { title: "Usage Limits", slug: "reference/usage-limits" },
      { title: "Architecture", slug: "reference/architecture" },
    ],
  },
  {
    title: "Guides",
    children: [
      { title: "Guide Portal", slug: "guides/index" },
      // Manufacturing
      { title: "Manufacturing" },
      { title: "Production Planning", slug: "guides/production-planning" },
      { title: "Cutting & Packing", slug: "guides/cutting-and-packing" },
      { title: "Food & Beverage Production", slug: "guides/food-and-beverage" },
      { title: "Textile Manufacturing", slug: "guides/textile-manufacturing" },
      { title: "Chemical Process Optimization", slug: "guides/chemical-process" },
      { title: "Construction Project Planning", slug: "guides/construction-planning" },
      // Finance
      { title: "Finance" },
      { title: "Portfolio Optimization", slug: "guides/portfolio-optimization" },
      { title: "Insurance Risk Modeling", slug: "guides/insurance-risk" },
      { title: "Real Estate Investment", slug: "guides/real-estate-investment" },
      // Logistics
      { title: "Logistics" },
      { title: "Route & Fleet Optimization", slug: "guides/route-and-fleet" },
      { title: "Transportation Network Design", slug: "guides/transportation-network" },
      { title: "Maritime Shipping", slug: "guides/maritime-shipping" },
      { title: "Railway Operations", slug: "guides/railway-operations" },
      { title: "Facility Location", slug: "guides/facility-location" },
      { title: "Warehouse Layout & Operations", slug: "guides/warehouse-operations" },
      // Supply Chain
      { title: "Supply Chain" },
      { title: "Supply Chain Planning", slug: "guides/supply-chain-planning" },
      // Energy & Environment
      { title: "Energy & Environment" },
      { title: "Energy Grid Optimization", slug: "guides/energy-grid" },
      { title: "Environmental Resource Management", slug: "guides/environmental-management" },
      { title: "Water Distribution Networks", slug: "guides/water-distribution" },
      // Healthcare & Pharma
      { title: "Healthcare & Pharma" },
      { title: "Healthcare Resource Allocation", slug: "guides/healthcare-resources" },
      { title: "Pharmaceutical Production", slug: "guides/pharmaceutical-production" },
      // Technology
      { title: "Technology" },
      { title: "Telecom Network Planning", slug: "guides/telecom-network" },
      { title: "Network & Graph Optimization", slug: "guides/network-graph" },
      { title: "Advertising & Media Planning", slug: "guides/advertising-media" },
      // Services
      { title: "Services" },
      { title: "Retail Assortment & Pricing", slug: "guides/retail-assortment" },
      { title: "Workforce Scheduling", slug: "guides/workforce-scheduling" },
      { title: "Sports League Scheduling", slug: "guides/sports-scheduling" },
      { title: "Education Timetabling", slug: "guides/education-timetabling" },
      // Natural Resources
      { title: "Natural Resources" },
      { title: "Agricultural Planning", slug: "guides/agricultural-planning" },
      { title: "Mining Operations", slug: "guides/mining-operations" },
      { title: "Forestry Management", slug: "guides/forestry-management" },
      // Public Sector
      { title: "Public Sector" },
      { title: "Government Resource Allocation", slug: "guides/government-resources" },
      { title: "Aerospace Mission Planning", slug: "guides/aerospace-mission" },
      // General
      { title: "General" },
      { title: "Getting Started with Optimization", slug: "guides/getting-started-optimization" },
    ],
  },
];

export function getFlatPages(): { title: string; slug: string }[] {
  const flat: { title: string; slug: string }[] = [];
  const seen = new Set<string>();
  function walk(items: DocsNavItem[]) {
    for (const item of items) {
      if (item.slug && !seen.has(item.slug)) {
        seen.add(item.slug);
        flat.push({ title: item.title, slug: item.slug });
      }
      if (item.children) walk(item.children);
    }
  }
  walk(docsNavigation);
  return flat;
}

export function getPrevNext(currentSlug: string) {
  const flat = getFlatPages();
  const idx = flat.findIndex((p) => p.slug === currentSlug);
  return {
    prev: idx > 0 ? flat[idx - 1] : null,
    next: idx < flat.length - 1 ? flat[idx + 1] : null,
  };
}

export function getDocsPages() {
  return getFlatPages();
}
