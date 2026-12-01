/** No page of the multi-page site (#1670) is published yet, so no page link is shown. */
const NO_PUBLISHED_PAGES: ReadonlySet<string> = new Set();

/**
 * Ids of the page links in `navigationItems` whose page is published. This is the one place
 * that decides it, so the header, mobile menu and footer can never disagree. Each page's issue
 * adds its own source here (for example the editions list answering that a finished edition is
 * public) as it adds the page.
 */
export function usePublishedPages(): ReadonlySet<string> {
  return NO_PUBLISHED_PAGES;
}
