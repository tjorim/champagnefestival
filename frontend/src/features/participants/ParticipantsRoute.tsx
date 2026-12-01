import { useEffect } from "react";
import { PublicPage } from "@/app/layout/PublicPage";
import { m } from "@/paraglide/messages";
import ParticipantsPage from "./ParticipantsPage";

/** Route component of `/producenten` and its `/en`, `/fr` variants: the producers and sponsors overview. */
export function ParticipantsRoute() {
  useEffect(() => {
    document.title = `${m.participants_title()} — ${m.festival_name()}`;
  }, []);
  return (
    <PublicPage
      title={m.participants_title()}
      lead={m.participants_lead()}
      errorFallbackText={m.participants_error()}
    >
      <ParticipantsPage />
    </PublicPage>
  );
}
