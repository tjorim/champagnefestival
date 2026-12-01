import { useEffect } from "react";

const MAX_FRAMES = 120;

function fragmentId(): string {
  const raw = window.location.hash.slice(1);
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw; // A malformed escape in a pasted link: use the fragment as written.
  }
}
const SETTLE_MS = 600;

/**
 * Scrolls to the section named by the URL's fragment once `ready`. A link from another page
 * (`/en#faq`) loads the landing page, whose sections render after the document; the browser's
 * own fragment scroll has already run by then and the sections above the target change size
 * as their content arrives. So scroll when the target exists and once more when the layout has
 * settled, unless the visitor has started scrolling themselves in the meantime.
 */
export function useScrollToHash(ready: boolean): void {
  useEffect(() => {
    if (!ready) return;
    const id = fragmentId();
    if (!id) return;

    let frame = 0;
    let settle: number | undefined;
    let touched = false;
    let frames = 0;
    const markTouched = () => {
      touched = true;
    };
    const scrollToTarget = () => document.getElementById(id)?.scrollIntoView();
    const events = ["wheel", "touchstart", "keydown", "pointerdown"] as const;
    for (const type of events) window.addEventListener(type, markTouched, { passive: true });

    const find = () => {
      if (touched) return;
      if (document.getElementById(id)) {
        scrollToTarget();
        settle = window.setTimeout(() => {
          if (!touched) scrollToTarget();
        }, SETTLE_MS);
        return;
      }
      if (++frames < MAX_FRAMES) frame = window.requestAnimationFrame(find);
    };
    frame = window.requestAnimationFrame(find);

    return () => {
      window.cancelAnimationFrame(frame);
      window.clearTimeout(settle);
      for (const type of events) window.removeEventListener(type, markTouched);
    };
  }, [ready]);
}
