import { useMemo } from "react";
import { Alert } from "@/components/ui/alert";
import { Spinner } from "@/components/ui/spinner";
import ResponsiveImage from "@/components/ResponsiveImage";
import { PageColumn } from "@/components/PageColumn";
import { formatDate } from "@/lib/format/dateUtils";
import { managedNewsImage, webAddress } from "@/lib/news/newsImage";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import type { NewsItemPublicOut } from "@/api-types";
import { usePublishedNews } from "./useNews";

/** The items grouped by the year of the article. The API sends them newest first and so does this. */
export function groupByYear(
  items: readonly NewsItemPublicOut[],
): { year: string; items: NewsItemPublicOut[] }[] {
  const groups: { year: string; items: NewsItemPublicOut[] }[] = [];
  for (const item of items) {
    const year = item.published_on.slice(0, 4);
    const last = groups.at(-1);
    if (last?.year === year) last.items.push(item);
    else groups.push({ year, items: [item] });
  }
  return groups;
}

/** `first` is the entry at the top of the list: its image is what the visitor sees first, so it loads eagerly (LCP). */
function NewsRow({ item, first }: { item: NewsItemPublicOut; first: boolean }) {
  const locale = getLocale();
  const image = managedNewsImage(item.image);
  const href = webAddress(item.url);
  const title = (
    <span className="text-xl font-semibold text-highlight wrap-break-word">{item.title}</span>
  );
  return (
    <li className="flex flex-col gap-4 rounded-lg border border-border p-4 site-md:flex-row">
      {image && (
        <ResponsiveImage
          src={image}
          alt=""
          fill
          priority={first}
          className="aspect-video w-full shrink-0 overflow-hidden rounded-md site-md:w-48"
        />
      )}
      <div className="flex min-w-0 flex-col gap-1">
        {href ? (
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="no-underline hover:underline focus-visible:underline"
          >
            {title}
            <span className="sr-only"> {m.news_opens_new_tab()}</span>
          </a>
        ) : (
          title
        )}
        <p className="m-0 text-subtle">
          {item.outlet} ·{" "}
          <time dateTime={item.published_on}>
            {formatDate(item.published_on, locale, { dateStyle: "long" })}
          </time>
        </p>
        {item.excerpt && <p className="m-0 wrap-break-word">{item.excerpt}</p>}
      </div>
    </li>
  );
}

/**
 * The press mentions (#1805): newest first, grouped by year, each an external link to the
 * article on the publisher's own site. No detail pages and no registration action.
 */
export default function NewsPage() {
  const query = usePublishedNews();
  const groups = useMemo(() => groupByYear(query.data ?? []), [query.data]);

  return (
    <PageColumn>
      <div id="news-list">
        {query.isPending && (
          <div className="py-12 text-center">
            <Spinner role="status" aria-label={m.ui_loading()} />
          </div>
        )}
        {query.isError && <Alert variant="danger">{m.news_error()}</Alert>}
        {query.isSuccess && groups.length === 0 && <p className="text-subtle">{m.news_empty()}</p>}
        {groups.map((group, groupIndex) => (
          <section key={group.year} aria-labelledby={`news-year-${group.year}`} className="mb-8">
            <h2 id={`news-year-${group.year}`} className="mb-4 text-2xl text-highlight">
              {group.year}
            </h2>
            <ul className="m-0 flex list-none flex-col gap-4 p-0">
              {group.items.map((item, index) => (
                <NewsRow key={item.id} item={item} first={groupIndex === 0 && index === 0} />
              ))}
            </ul>
          </section>
        ))}
      </div>
    </PageColumn>
  );
}
