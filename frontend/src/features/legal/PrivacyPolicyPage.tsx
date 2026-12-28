import { getCurrentPolicy } from "@/api-client/policies";
import { failedToLoad, publicTransport } from "@/lib/api/publicTransport";
import { formatDate } from "@/lib/format/dateUtils";
import { useQuery } from "@tanstack/react-query";
import { Spinner } from "@/components/ui/spinner";
import { Alert } from "@/components/ui/alert";
import { m } from "@/paraglide/messages";
import { getLocale, type Locale } from "@/paraglide/runtime";
import { usePublicSettings } from "@/hooks/useMaintenanceMode";
import { queryKeys } from "@/lib/query/queryKeys";

type PublicPolicy = import("@/api-types").PolicyPublicOut;

async function fetchCurrentPolicy(policyKey: string, locale: Locale): Promise<PublicPolicy> {
  return getCurrentPolicy(
    policyKey,
    { locale },
    { request: publicTransport(failedToLoad("the privacy policy")) },
  );
}

export default function PrivacyPolicyPage() {
  const settings = usePublicSettings();
  const locale = getLocale();
  const query = useQuery({
    queryKey: queryKeys.policy("privacy", locale),
    queryFn: () => fetchCurrentPolicy("privacy", locale),
    staleTime: 60_000,
  });

  return (
    <section id="privacy-policy" className="pt-6 pb-12">
      <div className="site-container mx-auto w-full">
        <div className="flex flex-wrap -mx-3 *:w-full *:px-column-gutter justify-center">
          <div className="w-full site-content-column site-md:w-content-md site-lg:w-content-lg">
            {query.data && (
              <p className="text-subtle mb-6">
                {m.privacy_last_updated()}:{" "}
                {formatDate(query.data.published_at, locale, {
                  year: "numeric",
                  month: "long",
                })}
              </p>
            )}

            {query.isLoading && (
              <div className="text-center py-12">
                <Spinner role="status" aria-label={m.ui_loading()} />
              </div>
            )}
            {query.isError && <Alert variant="danger">{m.content_page_error()}</Alert>}

            {query.data && (
              // Trusted: the backend renders and sanitizes this Markdown with
              // an explicit allowlist (app.services.policy_markdown) — the
              // exact same renderer used for the admin preview.
              // A language without content gets Dutch; `lang` marks that.
              <div lang={query.data.locale} dangerouslySetInnerHTML={{ __html: query.data.html }} />
            )}

            {settings.public_email && (
              <a href={`mailto:${settings.public_email}`} className="no-underline">
                {settings.public_email}
              </a>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
