import { PublicPage } from "@/app/layout/PublicPage";
import { PageColumn } from "@/components/PageColumn";
import { localizedPublicPath } from "@/config/localePath";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";

/** What an uncached page shows without a connection: why, and the way back to the page that is saved. */
export function PublicOfflineUnavailableBody() {
  return (
    <>
      <p>{m.public_offline_page_text()}</p>
      <p>
        <a href={localizedPublicPath("/", getLocale())}>{m.public_offline_page_home()}</a>
      </p>
    </>
  );
}

/**
 * Shown by the public shell in place of a page that is never saved for offline use (#1808) while the
 * visitor is offline: news, press kit, photos, previous editions, producers and the privacy policy.
 * The offline shell opens for them, so this message replaces a broken view or the browser's error page.
 */
export default function PublicOfflineUnavailable() {
  return (
    <PublicPage
      title={m.public_offline_page_title()}
      errorFallbackText={m.public_offline_page_text()}
    >
      <PageColumn>
        <PublicOfflineUnavailableBody />
      </PageColumn>
    </PublicPage>
  );
}
