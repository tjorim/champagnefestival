import { useEffect } from "react";
import { PublicPage } from "@/app/layout/PublicPage";
import { m } from "@/paraglide/messages";
import PressKitPage from "./PressKitPage";

/** Route component of `/pers` and its `/en`, `/fr` variants: the press kit. */
export function PressKitRoute() {
  useEffect(() => {
    document.title = `${m.press_title()} — ${m.festival_name()}`;
  }, []);
  return (
    <PublicPage title={m.press_title()} lead={m.press_lead()} errorFallbackText={m.press_error()}>
      <PressKitPage />
    </PublicPage>
  );
}
