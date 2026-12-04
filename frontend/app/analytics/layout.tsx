import { requireFeature } from "@/lib/requireFeature";

/** Responds 404 for /analytics unless FEATURE_ANALYTICS is "true". */
export default async function AnalyticsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  await requireFeature("analytics");
  return children;
}
