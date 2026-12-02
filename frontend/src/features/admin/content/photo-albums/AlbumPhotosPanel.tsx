/**
 * AlbumPhotosPanel: the photos of one album in the admin (#1807): upload several at once (one request per file, a
 * result per file), edit alt texts and captions in Dutch, French and English, move photos earlier or later (the
 * first one is the cover) and delete them. The server resizes each upload, strips its metadata and keeps only the
 * resized renditions, and refuses an upload over the edition's budget with a reason shown here.
 */

import { useCallback, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeftIcon, ChevronRightIcon, PencilIcon, TrashIcon } from "lucide-react";
import {
  AdminDescription,
  AdminField,
  AdminInput,
  AdminLabel,
} from "@/components/admin/AdminFields";
import { AdminEmptyState } from "@/components/admin/AdminEmptyState";
import {
  EMPTY_LOCALIZED_TEXT,
  LocalizedInputs,
  type LocalizedText,
} from "@/components/admin/LocalizedFields";
import { RowActionButton, RowActions } from "@/components/admin/RowActions";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";
import type {
  AlbumPhotoOut,
  AlbumPhotoUpdate,
  PhotoAlbumDetailOut,
  PhotoAlbumOut,
} from "@/api-types";
import { useConfirmDialog } from "@/hooks/useConfirmDialog";
import { fetchJsonOrThrow, fetchVoidOrThrow } from "@/lib/api/adminApi";
import { fetchPhotoAlbumAdmin, fetchPhotoStorageAdmin } from "@/lib/api/adminFetch";
import { apiErrorMessage } from "@/lib/api/apiErrors";
import { formatFileSize } from "@/lib/press-kit/pressKitFile";
import { invalidateAdmin } from "@/lib/query/queryInvalidation";
import { queryKeys } from "@/lib/query/queryKeys";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import { AdminPhotoImage } from "./AdminPhotoImage";
import { useAlbumPhotoUploads, type UploadEntry } from "./useAlbumPhotoUploads";

interface PhotoTextsForm {
  photo: AlbumPhotoOut;
  number: number;
  alt: LocalizedText;
  caption: LocalizedText;
}

function textsOf(photo: AlbumPhotoOut, number: number): PhotoTextsForm {
  return {
    photo,
    number,
    alt: { nl: photo.alt_nl ?? "", fr: photo.alt_fr ?? "", en: photo.alt_en ?? "" },
    caption: { nl: photo.caption_nl ?? "", fr: photo.caption_fr ?? "", en: photo.caption_en ?? "" },
  };
}

/** Blank texts are sent as `null`, which clears them. */
function toPayload(form: PhotoTextsForm): AlbumPhotoUpdate {
  const text = (value: string) => value.trim() || null;
  return {
    alt_nl: text(form.alt.nl),
    alt_fr: text(form.alt.fr),
    alt_en: text(form.alt.en),
    caption_nl: text(form.caption.nl),
    caption_fr: text(form.caption.fr),
    caption_en: text(form.caption.en),
  };
}

function statusLabel(status: UploadEntry["status"]): string {
  switch (status) {
    case "queued":
      return m.admin_photo_upload_queued();
    case "uploading":
      return m.admin_photo_upload_uploading();
    case "done":
      return m.admin_photo_upload_done();
    case "duplicate":
      return m.admin_photo_upload_duplicate();
    case "failed":
      return m.admin_photo_upload_failed();
  }
}

function UploadResults({
  entries,
  onRetry,
  onClear,
}: {
  entries: readonly UploadEntry[];
  onRetry: (id: number) => void;
  onClear: () => void;
}) {
  const done = entries.filter((e) => e.status === "done" || e.status === "duplicate").length;
  const failed = entries.filter((e) => e.status === "failed").length;
  return (
    <section aria-label={m.admin_photo_upload_results()} className="mb-4">
      <p className="m-0 mb-2 text-sm" role="status">
        {m.admin_photo_upload_summary({ done, total: entries.length, failed })}
      </p>
      <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm">
        {entries.map((entry) => (
          <li key={entry.id} className="flex flex-wrap items-center gap-2">
            <span className="min-w-0 wrap-break-word font-semibold">{entry.name}</span>
            <Badge
              variant={
                entry.status === "failed"
                  ? "danger"
                  : entry.status === "done" || entry.status === "duplicate"
                    ? "success"
                    : "secondary"
              }
              className="text-tiny"
            >
              {statusLabel(entry.status)}
            </Badge>
            {entry.error && <span className="text-destructive">{entry.error}</span>}
            {entry.status === "failed" && (
              <Button
                size="xs"
                variant="outline"
                onClick={() => onRetry(entry.id)}
                aria-label={m.admin_photo_upload_retry({ name: entry.name })}
              >
                {m.admin_photo_upload_retry_button()}
              </Button>
            )}
          </li>
        ))}
      </ul>
      {done > 0 && (
        <Button size="xs" variant="ghost" className="mt-2" onClick={onClear}>
          {m.admin_photo_upload_clear()}
        </Button>
      )}
    </section>
  );
}

export function AlbumPhotosPanel({
  album,
  onClose,
  onChanged,
}: {
  album: PhotoAlbumOut;
  onClose: () => void;
  /** Called after any change, so the album list reloads its counts. */
  onChanged: () => void;
}) {
  const queryClient = useQueryClient();
  const locale = getLocale();
  const detailKey = queryKeys.admin.photoAlbum(album.id);
  const detail = useQuery({ queryKey: detailKey, queryFn: () => fetchPhotoAlbumAdmin(album.id) });
  const storage = useQuery({
    queryKey: queryKeys.admin.photoStorage,
    queryFn: fetchPhotoStorageAdmin,
  });
  const photos = useMemo(() => detail.data?.photos ?? [], [detail.data]);
  const used = storage.data?.editions.find((e) => e.edition_id === album.edition_id)?.used_bytes;

  const [editing, setEditing] = useState<PhotoTextsForm | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const { confirm, confirmDialog } = useConfirmDialog({ admin: true });

  const refresh = useCallback(() => {
    void invalidateAdmin(queryClient, [
      detailKey,
      queryKeys.admin.photoStorage,
      queryKeys.admin.photoAlbums,
      queryKeys.photoAlbumsAll,
    ]);
    onChanged();
  }, [queryClient, detailKey, onChanged]);

  const uploads = useAlbumPhotoUploads({
    albumId: album.id,
    maxBytes: storage.data?.max_photo_bytes,
    onSettled: refresh,
  });

  const textsMutation = useMutation({
    mutationFn: ({ photoId, data }: { photoId: string; data: AlbumPhotoUpdate }) =>
      fetchJsonOrThrow<AlbumPhotoOut>(
        `/api/photo-albums/${encodeURIComponent(album.id)}/photos/${encodeURIComponent(photoId)}`,
        { method: "PUT", body: JSON.stringify(data) },
        m.admin_error_update_album_photo(),
      ),
    onSettled: refresh,
    retry: false,
  });

  const reorderMutation = useMutation({
    mutationFn: (orderedIds: string[]) =>
      fetchJsonOrThrow<PhotoAlbumDetailOut>(
        `/api/photo-albums/${encodeURIComponent(album.id)}/photos/reorder`,
        { method: "POST", body: JSON.stringify({ ordered_ids: orderedIds }) },
        m.admin_error_reorder_album_photos(),
      ),
    onSettled: refresh,
    retry: false,
  });

  const deleteMutation = useMutation({
    mutationFn: (photoId: string) =>
      fetchVoidOrThrow(
        `/api/photo-albums/${encodeURIComponent(album.id)}/photos/${encodeURIComponent(photoId)}`,
        { method: "DELETE" },
        m.admin_error_delete_album_photo(),
      ),
    onSettled: refresh,
    retry: false,
  });

  const isMutating =
    textsMutation.isPending || reorderMutation.isPending || deleteMutation.isPending;

  async function handleSaveTexts() {
    if (!editing) return;
    setError(null);
    try {
      await textsMutation.mutateAsync({ photoId: editing.photo.id, data: toPayload(editing) });
      setEditing(null);
    } catch (err) {
      setError(apiErrorMessage(err, m.admin_error_update_album_photo()));
    }
  }

  const handleMove = useCallback(
    async (index: number, direction: -1 | 1) => {
      const target = index + direction;
      if (target < 0 || target >= photos.length) return;
      const ordered = photos.map((photo) => photo.id);
      [ordered[index], ordered[target]] = [ordered[target]!, ordered[index]!];
      setRowError(null);
      try {
        // One atomic call for the whole list: the backend rejects a stale or partial list outright.
        await reorderMutation.mutateAsync(ordered);
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_error_reorder_album_photos()));
      }
    },
    [photos, reorderMutation],
  );

  const handleDelete = useCallback(
    async (photo: AlbumPhotoOut, number: number) => {
      const confirmed = await confirm({
        title: m.admin_photo_delete_title(),
        body: m.admin_photo_delete_confirm({ number }),
        confirmLabel: m.admin_delete(),
        errorFallback: m.admin_error_delete_album_photo(),
      });
      if (!confirmed) return;
      setRowError(null);
      try {
        await deleteMutation.mutateAsync(photo.id);
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_error_delete_album_photo()));
      }
    },
    [confirm, deleteMutation],
  );

  const headingId = `album-photos-${album.id}`;
  return (
    <>
      <Card tone="secondary" role="region" aria-labelledby={headingId} className="mt-4">
        <CardHeader className="flex items-center justify-between">
          <span id={headingId} className="font-semibold">
            {m.admin_photo_panel_heading({ title: album.title_nl })}
          </span>
          <Button variant="secondary" size="sm" onClick={onClose}>
            {m.admin_photo_panel_close()}
          </Button>
        </CardHeader>
        <CardContent>
          {storage.data && (
            <p className="m-0 mb-4 text-sm text-subtle">
              {m.admin_photo_storage_used({
                used: formatFileSize(used ?? 0, locale),
                budget: formatFileSize(storage.data.edition_budget_bytes, locale),
                max: formatFileSize(storage.data.max_photo_bytes, locale),
              })}
            </p>
          )}

          <AdminField className="mb-4" controlId={`album-photo-upload-${album.id}`}>
            <AdminLabel>{m.admin_photo_upload_label()}</AdminLabel>
            <AdminDescription>{m.admin_photo_upload_help()}</AdminDescription>
            <AdminInput
              type="file"
              multiple
              accept="image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp"
              onChange={(event) => {
                uploads.add(Array.from(event.target.files ?? []));
                // So the same files can be chosen again after a failure.
                event.target.value = "";
              }}
            />
          </AdminField>

          {uploads.entries.length > 0 && (
            <UploadResults
              entries={uploads.entries}
              onRetry={uploads.retry}
              onClear={uploads.clearFinished}
            />
          )}

          {rowError && (
            <Alert variant="danger" className="mb-4 py-1 text-sm">
              {rowError}
            </Alert>
          )}
          {detail.isError ? (
            <Alert variant="danger" className="py-1 text-sm">
              {m.admin_error_load_data()}
            </Alert>
          ) : detail.isPending ? (
            <div className="py-8 text-center">
              <Spinner size="sm" role="status">
                <span className="sr-only">{m.admin_loading()}</span>
              </Spinner>
            </div>
          ) : photos.length === 0 ? (
            <AdminEmptyState>{m.admin_no_photos()}</AdminEmptyState>
          ) : (
            <ul className="m-0 grid list-none grid-cols-2 gap-3 p-0 md:grid-cols-3 xl:grid-cols-4">
              {photos.map((photo, index) => {
                const number = index + 1;
                return (
                  <li
                    key={photo.id}
                    className="flex min-w-0 flex-col gap-2 rounded-lg border border-border p-2"
                  >
                    <AdminPhotoImage
                      url={photo.thumbnail_url}
                      alt={m.admin_photo_thumbnail_alt({ number })}
                      className="aspect-4/3 w-full overflow-hidden rounded-md bg-muted"
                    />
                    <div className="flex flex-wrap items-center gap-1 text-sm">
                      <span className="font-semibold">{m.admin_photo_number({ number })}</span>
                      {index === 0 && (
                        <Badge variant="info" className="text-tiny">
                          {m.admin_photo_cover_badge()}
                        </Badge>
                      )}
                      {!photo.alt_nl && (
                        <Badge variant="outline" className="text-tiny">
                          {m.admin_photo_no_alt_badge()}
                        </Badge>
                      )}
                    </div>
                    <RowActions
                      destructive={
                        <RowActionButton
                          destructive
                          icon={TrashIcon}
                          label={m.admin_photo_delete({ number })}
                          disabled={isMutating}
                          onClick={() => handleDelete(photo, number)}
                        />
                      }
                    >
                      <RowActionButton
                        icon={ChevronLeftIcon}
                        label={m.admin_photo_move_earlier({ number })}
                        disabled={index === 0 || isMutating}
                        onClick={() => handleMove(index, -1)}
                      />
                      <RowActionButton
                        icon={ChevronRightIcon}
                        label={m.admin_photo_move_later({ number })}
                        disabled={index === photos.length - 1 || isMutating}
                        onClick={() => handleMove(index, 1)}
                      />
                      <RowActionButton
                        icon={PencilIcon}
                        label={m.admin_photo_edit({ number })}
                        disabled={isMutating}
                        onClick={() => {
                          setError(null);
                          setEditing(textsOf(photo, number));
                        }}
                      />
                    </RowActions>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>

      <Dialog
        open={editing !== null}
        onOpenChange={(open) => {
          if (!open) setEditing(null);
        }}
      >
        <DialogContent admin size="lg">
          <DialogHeader>
            <DialogTitle>{m.admin_photo_edit_title({ number: editing?.number ?? 0 })}</DialogTitle>
          </DialogHeader>
          <DialogBody>
            {error && (
              <Alert variant="danger" className="mb-4 py-1 text-sm">
                {error}
              </Alert>
            )}
            <p className="mb-4 text-sm text-subtle">{m.admin_photo_texts_help()}</p>
            <LocalizedInputs
              idPrefix="album-photo-alt"
              label={(language) => m.admin_photo_alt_label_in({ language })}
              values={editing?.alt ?? EMPTY_LOCALIZED_TEXT}
              maxLength={300}
              onChange={(language, text) =>
                setEditing((previous) =>
                  previous ? { ...previous, alt: { ...previous.alt, [language]: text } } : previous,
                )
              }
            />
            <LocalizedInputs
              idPrefix="album-photo-caption"
              label={(language) => m.admin_photo_caption_label_in({ language })}
              values={editing?.caption ?? EMPTY_LOCALIZED_TEXT}
              multiline
              rows={2}
              maxLength={500}
              onChange={(language, text) =>
                setEditing((previous) =>
                  previous
                    ? { ...previous, caption: { ...previous.caption, [language]: text } }
                    : previous,
                )
              }
            />
          </DialogBody>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setEditing(null)}>
              {m.admin_action_cancel()}
            </Button>
            <Button variant="warning" onClick={handleSaveTexts} disabled={textsMutation.isPending}>
              {m.admin_save()}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {confirmDialog}
    </>
  );
}
