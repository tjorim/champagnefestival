import { useEffect, useRef, type KeyboardEvent, type PointerEvent } from "react";
import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react";
import type { PhotoPublicOut } from "@/api-types";
import { Icon } from "@/components/Icon";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { largestRendition, photoSrcSet } from "@/lib/photos/albumPhotos";
import { m } from "@/paraglide/messages";

/** A swipe is a mostly horizontal drag of at least this many pixels. */
const SWIPE_DISTANCE = 50;

interface PhotoLightboxProps {
  album: string;
  photos: readonly PhotoPublicOut[];
  /** The photo shown, or `null` while the viewer is closed. */
  index: number | null;
  /** The text of a photo for screen readers: its alt text, or the numbered fallback. */
  altOf: (photo: PhotoPublicOut, index: number) => string;
  onIndexChange: (index: number) => void;
  onClose: () => void;
}

/**
 * The photo viewer of an album (#1807): a modal Base UI dialog, so focus is trapped inside and returns to the
 * thumbnail that opened it on close, and Escape closes it. Arrow keys (and Home and End) move between photos and
 * so do the two buttons and a horizontal swipe. Nothing moves: the photo changes in place, with no slide or fade,
 * and the buttons' colour transition is off under `prefers-reduced-motion`.
 */
export function PhotoLightbox({
  album,
  photos,
  index,
  altOf,
  onIndexChange,
  onClose,
}: PhotoLightboxProps) {
  const swipe = useRef<{ x: number; y: number } | null>(null);
  const at = index !== null && index >= 0 && index < photos.length ? index : null;
  const open = at !== null;
  const current = at !== null ? photos[at] : undefined;

  // Warm the neighbours, so the next photo is there when the arrow is pressed.
  useEffect(() => {
    if (at === null) return;
    for (const neighbour of [photos[at - 1], photos[at + 1]]) {
      const rendition = neighbour ? largestRendition(neighbour.renditions) : null;
      if (rendition) new Image().src = rendition.url;
    }
  }, [at, photos]);

  const go = (target: number) => {
    if (target >= 0 && target < photos.length) onIndexChange(target);
  };

  const onKeyDown = (event: KeyboardEvent) => {
    if (at === null || event.altKey || event.ctrlKey || event.metaKey) return;
    const target =
      event.key === "ArrowLeft"
        ? at - 1
        : event.key === "ArrowRight"
          ? at + 1
          : event.key === "Home"
            ? 0
            : event.key === "End"
              ? photos.length - 1
              : null;
    if (target === null) return;
    event.preventDefault();
    go(target);
  };

  const onPointerDown = (event: PointerEvent) => {
    swipe.current = { x: event.clientX, y: event.clientY };
  };
  const onPointerUp = (event: PointerEvent) => {
    const start = swipe.current;
    swipe.current = null;
    if (!start || at === null) return;
    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;
    if (Math.abs(dx) >= SWIPE_DISTANCE && Math.abs(dx) > Math.abs(dy) * 1.5) {
      go(dx < 0 ? at + 1 : at - 1);
    }
  };

  const rendition = current ? largestRendition(current.renditions) : null;

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent size="xl" className="h-full max-w-6xl" onKeyDown={onKeyDown}>
        <DialogTitle className="sr-only">{m.photos_lightbox_label({ album })}</DialogTitle>
        <DialogDescription className="sr-only">{m.photos_lightbox_hint()}</DialogDescription>
        {current && rendition && at !== null && (
          <div className="flex h-full flex-col gap-2 p-2 pt-12">
            <div
              className="relative min-h-0 flex-1 touch-pan-y"
              onPointerDown={onPointerDown}
              onPointerUp={onPointerUp}
              onPointerCancel={() => (swipe.current = null)}
            >
              <img
                key={current.id}
                src={rendition.url}
                srcSet={photoSrcSet(current.renditions)}
                sizes="100vw"
                width={rendition.width}
                height={rendition.height}
                alt={altOf(current, at)}
                draggable={false}
                className="h-full w-full object-contain"
              />
              <Button
                variant="outline"
                size="icon"
                className="absolute top-1/2 left-1 -translate-y-1/2 motion-reduce:transition-none aria-disabled:opacity-50"
                // `aria-disabled`, not `disabled`: a focused button that becomes disabled would drop focus and
                // with it the arrow keys.
                aria-disabled={at === 0}
                onClick={() => go(at - 1)}
                aria-label={m.photos_lightbox_previous()}
              >
                <Icon icon={ChevronLeftIcon} />
              </Button>
              <Button
                variant="outline"
                size="icon"
                className="absolute top-1/2 right-1 -translate-y-1/2 motion-reduce:transition-none aria-disabled:opacity-50"
                aria-disabled={at === photos.length - 1}
                onClick={() => go(at + 1)}
                aria-label={m.photos_lightbox_next()}
              >
                <Icon icon={ChevronRightIcon} />
              </Button>
            </div>
            <div className="text-center" aria-live="polite">
              {current.caption && <p className="m-0">{current.caption}</p>}
              <p className="m-0 text-sm text-muted-foreground">
                {m.photos_lightbox_position({ current: at + 1, total: photos.length })}
              </p>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
