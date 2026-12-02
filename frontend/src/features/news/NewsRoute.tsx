import { useEffect } from "react";
import { PublicPage } from "@/app/layout/PublicPage";
import { m } from "@/paraglide/messages";
import NewsPage from "./NewsPage";

/** Route component of `/in-de-pers` and its `/en`, `/fr` variants: the press mentions. */
export function NewsRoute() {
  useEffect(() => {
    document.title = `${m.news_title()} — ${m.festival_name()}`;
  }, []);
  return (
    <PublicPage title={m.news_title()} lead={m.news_lead()} errorFallbackText={m.news_error()}>
      <NewsPage />
    </PublicPage>
  );
}
