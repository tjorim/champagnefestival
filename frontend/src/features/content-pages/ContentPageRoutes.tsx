import { useEffect } from "react";
import { PublicPage } from "@/app/layout/PublicPage";
import { Alert } from "@/components/ui/alert";
import { Spinner } from "@/components/ui/spinner";
import { PageColumn } from "@/components/PageColumn";
import { m } from "@/paraglide/messages";
import { PublicOfflineUnavailableBody } from "@/features/site/PublicOfflineUnavailable";
import { useOnlineStatus } from "@/hooks/useOnlineStatus";
import { useContentPage } from "./useContentPages";

/**
 * A managed text page (#1802): the page header with the page's title, then its Markdown text,
 * already rendered and sanitised by the backend with the renderer the privacy policy uses. A page
 * that is not published is not found, exactly as the server answers 404 for it. There is no
 * registration action on these pages.
 */
function ContentPageRoute({ pageKey, fallbackTitle }: { pageKey: string; fallbackTitle: string }) {
  const query = useContentPage(pageKey);
  const online = useOnlineStatus();
  // Offline and not saved on this device (the service worker saves a text page after one online visit).
  // Going offline pauses a request that has not started yet, so a paused first load counts too.
  const unavailableOffline =
    !online && (query.isError || (query.isPending && query.fetchStatus === "paused"));
  const page = query.data ?? null;
  const title = page?.title ?? fallbackTitle;

  useEffect(() => {
    document.title = `${title} — ${m.festival_name()}`;
  }, [title]);

  return (
    <PublicPage title={title} errorFallbackText={m.content_page_error()}>
      <PageColumn>
        {query.isPending && !unavailableOffline && (
          <div className="py-12 text-center">
            <Spinner role="status" aria-label={m.ui_loading()} />
          </div>
        )}
        {query.isError && !unavailableOffline && (
          <Alert variant="danger">{m.content_page_error()}</Alert>
        )}
        {unavailableOffline && <PublicOfflineUnavailableBody />}
        {query.isSuccess && !page && <p className="text-subtle">{m.content_page_not_found()}</p>}
        {page && (
          // Trusted: the backend renders and sanitises this Markdown with an explicit allowlist
          // (app.services.policy_markdown), the same renderer as the admin preview. A language
          // without a translation gets Dutch; `lang` marks that.
          <div lang={page.locale} dangerouslySetInnerHTML={{ __html: page.html }} />
        )}
      </PageColumn>
    </PublicPage>
  );
}

/** Route component of `/geschiedenis` and its `/en`, `/fr` variants. */
export function HistoryRoute() {
  return <ContentPageRoute pageKey="history" fallbackTitle={m.nav_history()} />;
}

/** Route component of `/praktisch` and its `/en`, `/fr` variants. */
export function PracticalInformationRoute() {
  return (
    <ContentPageRoute
      pageKey="practical-information"
      fallbackTitle={m.nav_practical_information()}
    />
  );
}
