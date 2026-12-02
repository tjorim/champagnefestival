/**
 * PhotoAlbumsManagement: create, edit, publish and delete the photo albums of the public gallery, and open one to
 * manage its photos (#1807).
 *
 * Self-contained like PressKitManagement (own queries and mutations). An album belongs to one edition for good and
 * has a Dutch title (French and English optional, falling back to Dutch) and an optional description. It starts as
 * an unpublished draft without photos; the photos are managed in the panel under the list (`AlbumPhotosPanel`) and
 * an album needs one before it can be published. Visitors see an album only while it is published, its edition is
 * published and it has a photo.
 */

import { useCallback, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImagesIcon, PencilIcon, TrashIcon } from "lucide-react";
import { AdminEmptyState } from "@/components/admin/AdminEmptyState";
import {
  AdminDescription,
  AdminField,
  AdminLabel,
  AdminOption,
  AdminSelect,
} from "@/components/admin/AdminFields";
import {
  EMPTY_LOCALIZED_TEXT,
  LocalizedInputs,
  hasDutch,
  type LocalizedText,
} from "@/components/admin/LocalizedFields";
import {
  AdminAddButton,
  PublishUnpublishButton,
  RowActionButton,
  RowActions,
} from "@/components/admin/RowActions";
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
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import type {
  Edition,
  PhotoAlbumCreate,
  PhotoAlbumDetailOut,
  PhotoAlbumOut,
  PhotoAlbumUpdate,
} from "@/api-types";
import { photoCountText } from "@/features/photos/photoText";
import { useConfirmDialog } from "@/hooks/useConfirmDialog";
import { fetchJsonOrThrow, fetchVoidOrThrow } from "@/lib/api/adminApi";
import { fetchPhotoAlbumsAdmin } from "@/lib/api/adminFetch";
import { apiErrorMessage } from "@/lib/api/apiErrors";
import "./contentApiErrors";
import { fetchEditions } from "@/lib/api/editionsApi";
import { editionDisplayNameWithType } from "@/lib/editions/editionName";
import { formatFileSize } from "@/lib/press-kit/pressKitFile";
import { invalidateAdmin } from "@/lib/query/queryInvalidation";
import { queryKeys } from "@/lib/query/queryKeys";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import { auditRecordId, focusAuditRecord } from "../shared/auditRecordLink";
import { createAppColumnHelper, useAppTable } from "../shared/useAdminTable";
import { AlbumPhotosPanel } from "./photo-albums/AlbumPhotosPanel";

interface AlbumFormState {
  editionId: string;
  title: LocalizedText;
  description: LocalizedText;
}

const emptyForm: AlbumFormState = {
  editionId: "",
  title: EMPTY_LOCALIZED_TEXT,
  description: EMPTY_LOCALIZED_TEXT,
};

const columnHelper = createAppColumnHelper<PhotoAlbumOut>();

/** Blank translations are sent as `null`, which clears them on update. */
function toFields(form: AlbumFormState) {
  const text = (value: string) => value.trim() || null;
  return {
    title_nl: form.title.nl.trim(),
    title_fr: text(form.title.fr),
    title_en: text(form.title.en),
    description_nl: text(form.description.nl),
    description_fr: text(form.description.fr),
    description_en: text(form.description.en),
  };
}

function toForm(album: PhotoAlbumOut): AlbumFormState {
  return {
    editionId: album.edition_id,
    title: { nl: album.title_nl, fr: album.title_fr ?? "", en: album.title_en ?? "" },
    description: {
      nl: album.description_nl ?? "",
      fr: album.description_fr ?? "",
      en: album.description_en ?? "",
    },
  };
}

export default function PhotoAlbumsManagement() {
  const queryClient = useQueryClient();
  const albumsKey = queryKeys.admin.photoAlbums;
  const albumsQuery = useQuery({ queryKey: albumsKey, queryFn: fetchPhotoAlbumsAdmin });
  const editionsQuery = useQuery({
    queryKey: queryKeys.admin.editions,
    queryFn: () => fetchEditions(),
    staleTime: 60 * 1000,
    retry: false,
  });
  const albums = useMemo(() => albumsQuery.data ?? [], [albumsQuery.data]);
  const editions = useMemo<Edition[]>(
    () =>
      [...(editionsQuery.data ?? [])].sort((a, b) => b.year - a.year || a.id.localeCompare(b.id)),
    [editionsQuery.data],
  );
  const editionName = useCallback(
    (editionId: string) => {
      const edition = editions.find((item) => item.id === editionId);
      return edition ? editionDisplayNameWithType(edition) : editionId;
    },
    [editions],
  );

  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [managedId, setManagedId] = useState<string | null>(null);
  const [form, setForm] = useState<AlbumFormState>(emptyForm);
  const [error, setError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const { confirm, confirmDialog } = useConfirmDialog({ admin: true });

  const refresh = useCallback(
    () =>
      void invalidateAdmin(queryClient, [
        albumsKey,
        queryKeys.photoAlbumsAll,
        queryKeys.admin.photoStorage,
      ]),
    [queryClient, albumsKey],
  );

  const saveMutation = useMutation({
    mutationFn: ({ id, data }: { id: string | null; data: PhotoAlbumCreate | PhotoAlbumUpdate }) =>
      fetchJsonOrThrow<PhotoAlbumDetailOut>(
        id ? `/api/photo-albums/${encodeURIComponent(id)}` : "/api/photo-albums",
        { method: id ? "PUT" : "POST", body: JSON.stringify(data) },
        id ? m.admin_error_update_photo_album() : m.admin_error_add_photo_album(),
      ),
    onSettled: refresh,
    retry: false,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      fetchVoidOrThrow(
        `/api/photo-albums/${encodeURIComponent(id)}`,
        { method: "DELETE" },
        m.admin_error_delete_photo_album(),
      ),
    onSettled: refresh,
    retry: false,
  });

  const editing = albums.find((album) => album.id === editingId);
  const managed = albums.find((album) => album.id === managedId);

  const openAdd = useCallback(() => {
    setEditingId(null);
    setForm(emptyForm);
    setError(null);
    setShowModal(true);
  }, []);

  const openEdit = useCallback((album: PhotoAlbumOut) => {
    setEditingId(album.id);
    setForm(toForm(album));
    setError(null);
    setShowModal(true);
  }, []);

  const handleSave = useCallback(async () => {
    if (!hasDutch(form.title)) return setError(m.admin_photo_album_title_required());
    if (!editingId && !form.editionId) return setError(m.admin_photo_album_edition_required());
    setError(null);
    try {
      const saved = await saveMutation.mutateAsync({
        id: editingId,
        data: editingId ? toFields(form) : { edition_id: form.editionId, ...toFields(form) },
      });
      setShowModal(false);
      // A new album is empty: go straight to its photos.
      if (!editingId) setManagedId(saved.id);
    } catch (err) {
      setError(apiErrorMessage(err, m.admin_content_error_save()));
    }
  }, [form, editingId, saveMutation]);

  const handleSetPublished = useCallback(
    async (album: PhotoAlbumOut, published: boolean) => {
      setRowError(null);
      try {
        await saveMutation.mutateAsync({ id: album.id, data: { published } });
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_content_error_save()));
      }
    },
    [saveMutation],
  );

  const handleDelete = useCallback(
    async (album: PhotoAlbumOut) => {
      const confirmed = await confirm({
        title: m.admin_photo_album_delete_title(),
        body: m.admin_photo_album_delete_confirm({ title: album.title_nl }),
        confirmLabel: m.admin_delete(),
        errorFallback: m.admin_error_delete_photo_album(),
      });
      if (!confirmed) return;
      setRowError(null);
      try {
        await deleteMutation.mutateAsync(album.id);
        if (managedId === album.id) setManagedId(null);
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_error_delete_photo_album()));
      }
    },
    [confirm, deleteMutation, managedId],
  );

  const isMutating = saveMutation.isPending || deleteMutation.isPending;

  const languageBadge = (label: string, translated: boolean) => (
    <Badge
      key={label}
      variant={translated ? "success" : "outline"}
      className="ms-1 text-tiny"
      title={translated ? undefined : m.admin_faq_locale_missing_title({ locale: label })}
    >
      {label}
    </Badge>
  );

  const columns = useMemo(
    () =>
      columnHelper.columns([
        columnHelper.display({
          id: "content",
          header: "",
          enableSorting: false,
          cell: ({ row }) => {
            const album = row.original;
            return (
              <div className="min-w-0">
                <div className="font-semibold wrap-break-word">
                  {album.title_nl}
                  {!album.published && (
                    <Badge variant="secondary" className="ms-2 text-tiny">
                      {m.admin_content_unpublished_badge()}
                    </Badge>
                  )}
                  {album.photo_count === 0 && (
                    <Badge variant="outline" className="ms-1 text-tiny">
                      {m.admin_photo_album_no_photos_badge()}
                    </Badge>
                  )}
                  {album.published && !album.edition_published && (
                    <Badge variant="warning" className="ms-1 text-tiny">
                      {m.admin_photo_album_hidden_edition_badge()}
                    </Badge>
                  )}
                  {languageBadge("NL", true)}
                  {languageBadge("FR", Boolean(album.title_fr))}
                  {languageBadge("EN", Boolean(album.title_en))}
                </div>
                <div className="text-subtle text-sm">
                  {editionName(album.edition_id)} · {photoCountText(album.photo_count)} ·{" "}
                  {formatFileSize(album.size_bytes, getLocale())}
                </div>
              </div>
            );
          },
        }),
        columnHelper.display({
          id: "actions",
          header: "",
          enableSorting: false,
          cell: ({ row }) => {
            const album = row.original;
            const name = album.title_nl;
            return (
              <RowActions
                destructive={
                  <RowActionButton
                    destructive
                    icon={TrashIcon}
                    label={m.admin_delete_item({ name })}
                    disabled={isMutating}
                    onClick={() => handleDelete(album)}
                  />
                }
              >
                <RowActionButton
                  icon={ImagesIcon}
                  label={m.admin_photo_album_photos_action({ name })}
                  aria-pressed={managedId === album.id}
                  onClick={() => setManagedId(managedId === album.id ? null : album.id)}
                />
                <RowActionButton
                  icon={PencilIcon}
                  label={m.admin_edit_item({ name })}
                  disabled={isMutating}
                  onClick={() => openEdit(album)}
                />
                <PublishUnpublishButton
                  published={album.published}
                  name={name}
                  // An album without a photo cannot be published (the backend refuses it too).
                  disabled={isMutating || (!album.published && album.photo_count === 0)}
                  onPublish={() => handleSetPublished(album, true)}
                  onUnpublish={() => handleSetPublished(album, false)}
                />
              </RowActions>
            );
          },
        }),
      ]),
    [isMutating, managedId, editionName, openEdit, handleSetPublished, handleDelete],
  );

  const table = useAppTable({ data: albums, columns, getRowId: (row) => row.id }, () => ({}));

  return (
    <>
      <Card tone="secondary">
        <CardHeader className="flex items-center justify-between">
          <span className="font-semibold">{m.admin_content_photo_albums_section()}</span>
          <AdminAddButton onClick={openAdd}>{m.admin_add_photo_album()}</AdminAddButton>
        </CardHeader>
        <CardContent className="p-0">
          <p className="m-4 text-sm text-subtle">{m.admin_photo_albums_help()}</p>
          {rowError && (
            <Alert variant="danger" className="m-4 py-1 text-sm">
              {rowError}
            </Alert>
          )}
          {albumsQuery.isError ? (
            <Alert variant="danger" className="m-4 py-1 text-sm">
              {m.admin_error_load_data()}
            </Alert>
          ) : albumsQuery.isPending ? (
            <div className="text-center py-12">
              <Spinner size="sm" role="status">
                <span className="sr-only">{m.admin_loading()}</span>
              </Spinner>
            </div>
          ) : albums.length === 0 ? (
            <AdminEmptyState>{m.admin_no_photo_albums()}</AdminEmptyState>
          ) : (
            <div className="w-full">
              <Table>
                <TableBody>
                  {table.getRowModel().rows.map((row) => (
                    <TableRow
                      key={row.id}
                      id={auditRecordId("photo_album", row.original.id)}
                      tabIndex={-1}
                      ref={focusAuditRecord}
                    >
                      {row.getVisibleCells().map((cell) => (
                        <TableCell
                          key={cell.id}
                          className={
                            cell.column.id === "actions" ? "w-px whitespace-nowrap" : undefined
                          }
                        >
                          <table.FlexRender cell={cell} />
                        </TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {managed && (
        <AlbumPhotosPanel
          key={managed.id}
          album={managed}
          onClose={() => setManagedId(null)}
          onChanged={refresh}
        />
      )}

      <Dialog
        open={showModal}
        onOpenChange={(open) => {
          if (!open) setShowModal(false);
        }}
      >
        <DialogContent admin size="lg">
          <DialogHeader>
            <DialogTitle>
              {editingId ? m.admin_edit_photo_album() : m.admin_add_photo_album()}
            </DialogTitle>
          </DialogHeader>
          <DialogBody>
            {error && (
              <Alert variant="danger" className="py-1 mb-4 text-sm">
                {error}
              </Alert>
            )}
            <AdminField className="mb-4" controlId="photo-album-edition">
              <AdminLabel>{m.admin_photo_album_edition_label()}</AdminLabel>
              {editing && (
                <AdminDescription>{m.admin_photo_album_edition_fixed()}</AdminDescription>
              )}
              <AdminSelect
                value={form.editionId}
                disabled={Boolean(editing)}
                onValueChange={(value) =>
                  setForm((previous) => ({ ...previous, editionId: value }))
                }
              >
                {!editing && (
                  <AdminOption value="">{m.admin_photo_album_edition_choose()}</AdminOption>
                )}
                {editions.map((edition) => (
                  <AdminOption key={edition.id} value={edition.id}>
                    {editionDisplayNameWithType(edition)}
                  </AdminOption>
                ))}
                {editing && !editions.some((edition) => edition.id === editing.edition_id) && (
                  <AdminOption value={editing.edition_id}>{editing.edition_id}</AdminOption>
                )}
              </AdminSelect>
            </AdminField>

            <p className="text-sm text-subtle mb-4">{m.admin_photo_album_text_help()}</p>
            <LocalizedInputs
              idPrefix="photo-album-title"
              label={(language) => m.admin_photo_album_title_label_in({ language })}
              values={form.title}
              maxLength={200}
              onChange={(language, text) =>
                setForm((previous) => ({
                  ...previous,
                  title: { ...previous.title, [language]: text },
                }))
              }
            />
            <LocalizedInputs
              idPrefix="photo-album-description"
              label={(language) => m.admin_photo_album_description_label_in({ language })}
              values={form.description}
              multiline
              maxLength={2000}
              onChange={(language, text) =>
                setForm((previous) => ({
                  ...previous,
                  description: { ...previous.description, [language]: text },
                }))
              }
            />
          </DialogBody>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setShowModal(false)}>
              {m.admin_action_cancel()}
            </Button>
            <Button variant="warning" onClick={handleSave} disabled={saveMutation.isPending}>
              {m.admin_save()}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {confirmDialog}
    </>
  );
}
