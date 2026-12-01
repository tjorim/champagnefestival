import type { ReactNode } from "react";
import { AppSuspense } from "@/components/AppSuspense";
import { PageHeader } from "./PageHeader";

interface PublicPageProps {
  title: string;
  lead?: ReactNode;
  errorFallbackText: string;
  children: ReactNode;
}

/**
 * The `main` landmark of an inner public page, rendered inside the public shell: the compact
 * page header followed by the page's content, suspended and error-bounded.
 */
export function PublicPage({ title, lead, errorFallbackText, children }: PublicPageProps) {
  return (
    <main id="main-content" className="standalone-main standalone-document-main">
      <PageHeader title={title} lead={lead} />
      <AppSuspense errorFallbackText={errorFallbackText}>{children}</AppSuspense>
    </main>
  );
}
