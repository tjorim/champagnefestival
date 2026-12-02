import { useCallback, useRef, useState } from "react";
import { adminRequest } from "@/lib/api/adminApi";
import { apiErrorMessage } from "@/lib/api/apiErrors";
import { m } from "@/paraglide/messages";

export type UploadStatus = "queued" | "uploading" | "done" | "duplicate" | "failed";

export interface UploadEntry {
  id: number;
  name: string;
  status: UploadStatus;
  /** The translated reason, only for a failed upload. */
  error?: string;
}

/** How many photos are on their way at once: enough to keep the connection busy, few enough for the server. */
const CONCURRENCY = 2;

/**
 * Uploads several photos to one album, one request per file (#1807). Each file succeeds or fails on its own and the
 * list says which; a failed file can be tried again by itself. That is safe because the server treats the same
 * bytes in the same album as the same photo (`200` instead of `201`, shown as "already in this album"), so a retry
 * after an unknown outcome never adds a photo twice. Nothing is retried automatically.
 */
export function useAlbumPhotoUploads({
  albumId,
  maxBytes,
  onSettled,
}: {
  albumId: string;
  /** The server's limit per photo; a larger file is not sent. */
  maxBytes: number | undefined;
  /** Called after every file, whatever its outcome, so the album can reload. */
  onSettled: () => void;
}) {
  const [entries, setEntries] = useState<UploadEntry[]>([]);
  const files = useRef(new Map<number, File>());
  const waiting = useRef<number[]>([]);
  const active = useRef(0);
  const next = useRef(0);

  const patch = useCallback((id: number, change: Partial<UploadEntry>) => {
    setEntries((previous) =>
      previous.map((entry) => (entry.id === id ? { ...entry, ...change } : entry)),
    );
  }, []);

  const send = useCallback(
    async (id: number) => {
      const file = files.current.get(id);
      if (!file) return;
      if (maxBytes !== undefined && file.size > maxBytes) {
        patch(id, { status: "failed", error: m.api_error_photo_too_large() });
        return;
      }
      patch(id, { status: "uploading", error: undefined });
      try {
        const body = new FormData();
        body.append("file", file);
        const response = await adminRequest(
          `/api/photo-albums/${encodeURIComponent(albumId)}/photos`,
          { method: "POST", body },
          m.admin_error_upload_album_photo(),
        );
        // 201: a new photo. 200: the same bytes were already in the album.
        patch(id, { status: response.status === 200 ? "duplicate" : "done" });
        files.current.delete(id);
      } catch (error) {
        patch(id, {
          status: "failed",
          error: apiErrorMessage(error, m.admin_error_upload_album_photo()),
        });
      }
    },
    [albumId, maxBytes, patch],
  );

  const pump = useCallback(
    function run() {
      while (active.current < CONCURRENCY && waiting.current.length > 0) {
        const id = waiting.current.shift();
        if (id === undefined) break;
        active.current += 1;
        void send(id).finally(() => {
          active.current -= 1;
          onSettled();
          run();
        });
      }
    },
    [send, onSettled],
  );

  const add = useCallback(
    (selected: readonly File[]) => {
      const added = selected.map((file) => {
        const id = next.current++;
        files.current.set(id, file);
        waiting.current.push(id);
        return { id, name: file.name, status: "queued" as const };
      });
      setEntries((previous) => [...previous, ...added]);
      pump();
    },
    [pump],
  );

  const retry = useCallback(
    (id: number) => {
      if (!files.current.has(id)) return;
      patch(id, { status: "queued", error: undefined });
      waiting.current.push(id);
      pump();
    },
    [patch, pump],
  );

  const clearFinished = useCallback(() => {
    setEntries((previous) =>
      previous.filter((entry) => entry.status !== "done" && entry.status !== "duplicate"),
    );
  }, []);

  return { entries, add, retry, clearFinished };
}
