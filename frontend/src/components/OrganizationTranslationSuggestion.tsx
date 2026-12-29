import type { TranslationCapabilities, TranslationDraft, TranslationRequest } from "@/api-types";
import { useEffect, useLayoutEffect, useId, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { m } from "@/paraglide/messages";
import { ApiError } from "@/lib/api/apiErrors";
import { captureAdminOrganizationsFence } from "@/lib/collections/adminOrganizationsCollection";

export default function OrganizationTranslationSuggestion({
  scope,
  loadCapabilities,
  suggestDraft,
  source,
  target,
  text,
  targetText,
  onDraft,
  admin = false,
  maxLength = 600,
}: {
  /** Which record or form the drafts are for; a draft that arrives after it changed is dropped. */
  scope: string;
  /** Reads which languages can be drafted. */
  loadCapabilities: (signal: AbortSignal) => Promise<TranslationCapabilities>;
  /** Asks for a draft; a refused request must throw an `ApiError`. */
  suggestDraft: (request: TranslationRequest, signal: AbortSignal) => Promise<TranslationDraft>;
  source: TranslationRequest["source"];
  target: TranslationRequest["target"];
  text: string;
  targetText: string;
  onDraft: (text: string) => void;
  admin?: boolean;
  /** Longest source text the endpoint drafts: 600 for organisations, 2000 for events. */
  maxLength?: number;
}) {
  const instance = useId();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  const latest = useRef({ source, target, text, targetText, scope });
  useLayoutEffect(() => {
    latest.current = { source, target, text, targetText, scope };
  }, [source, target, text, targetText, scope]);
  useEffect(() => () => request.current?.abort(), []);
  const capabilities = useQuery({
    queryKey: ["translation-capabilities", instance, scope],
    retry: false,
    gcTime: 0,
    queryFn: ({ signal }) => loadCapabilities(signal),
  });
  const languages = capabilities.data?.languages ?? [];
  if (
    source === target ||
    !languages.some((language) => language === source) ||
    !languages.some((language) => language === target)
  )
    return null;

  async function suggest() {
    const snapshot = latest.current;
    const isCurrent = admin ? captureAdminOrganizationsFence() : () => true;
    const controller = new AbortController();
    request.current = controller;
    setPending(true);
    setError("");
    try {
      const draft = await suggestDraft(
        { text: snapshot.text, source: snapshot.source, target: snapshot.target },
        controller.signal,
      );
      if (controller.signal.aborted || !isCurrent()) return;
      if (
        Object.entries(snapshot).some(
          ([key, value]) => latest.current[key as keyof typeof snapshot] !== value,
        )
      ) {
        setError(m.translation_changed());
        return;
      }
      onDraft(draft.text);
    } catch (failure) {
      if (!controller.signal.aborted && isCurrent()) {
        setError(
          failure instanceof ApiError && failure.status === 429
            ? m.translation_rate_limit()
            : m.translation_error(),
        );
      }
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <Button
        type="button"
        variant="outline"
        disabled={pending || !text.trim() || text.length > maxLength || !!targetText.trim()}
        onClick={() => void suggest()}
      >
        {pending ? m.translation_pending() : m.translation_suggest()}
      </Button>
      <p className="text-sm text-subtle" role={pending ? "status" : undefined}>
        {pending ? m.translation_wait() : m.translation_help()}
      </p>
      {error && (
        <Alert variant="danger" role="alert">
          {error}
        </Alert>
      )}
    </div>
  );
}
