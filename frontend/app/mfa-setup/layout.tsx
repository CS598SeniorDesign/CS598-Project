import { requireFeature } from "@/lib/requireFeature";

/** Sends visitors to /login unless FEATURE_MFA_SETUP is "true". */
export default async function MfaSetupLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  await requireFeature("mfaSetup", "/login");
  return children;
}
