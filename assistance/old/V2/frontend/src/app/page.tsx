import { Landing } from "@/components/emporion/Landing";

/**
 * Main site entry: the landing page explains the whole platform
 * (copier, groups, strategies, smart orders, market, monitoring) and the
 * CTA sends you to /dashboard — the app itself lives under /dashboard/*.
 */
export default function Page() {
  return <Landing />;
}
