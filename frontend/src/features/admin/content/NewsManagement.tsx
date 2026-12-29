/**
 * NewsManagement: add, edit, publish and delete the press mentions of the public "In the news" page (#1805).
 *
 * Self-contained like FaqManagement (own query and mutations). A mention is a link to an article on another
 * site: the Dutch title, the outlet, the article's date and an http(s) address are required, the other
 * languages and the excerpt are optional translations (a missing one shows the Dutch text), and an optional
 * image is uploaded after the mention is saved. The list is ordered by the article's date, newest first, so
 * editing the date reorders it. A new mention is an unpublished draft until it is published.
 */
import { deleteNewsItem, createNewsItem, updateNewsItem, clearNewsImage } from "@/api-client/news";

import { useCallback, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PencilIcon, TrashIcon } from "lucide-react";
import { AdminEmptyState } from "@/components/admin/AdminEmptyState";
import {
  AdminDescription,
  AdminField,
  AdminInput,
  AdminLabel,
  ADMIN_CONTROL_CLASS,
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
import type { NewsItemCreate, NewsItemOut, NewsItemUpdate } from "@/api-types";
import { useConfirmDialog } from "@/hooks/useConfirmDialog";
import { adminRequest, adminTransport } from "@/lib/api/adminApi";
import { fetchNewsItemsAdmin } from "@/lib/api/adminFetch";
import { apiErrorMessage } from "@/lib/api/apiErrors";
import "./contentApiErrors";
import { formatDate } from "@/lib/format/dateUtils";
import { managedNewsImage } from "@/lib/news/newsImage";
import { invalidateAdmin } from "@/lib/query/queryInvalidation";
import { queryKeys } from "@/lib/query/queryKeys";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import { auditRecordId, focusAuditRecord } from "../shared/auditRecordLink";
import { createAppColumnHelper, useAppTable } from "../shared/useAdminTable";

interface NewsFormState {
  title: LocalizedText;
  excerpt: LocalizedText;
  outlet: string;
  publishedOn: string;
  url: string;
  /** A newly chosen image, uploaded after the mention is saved. */
  file: File | null;
  /** The stored image is removed when the form is saved (ignored while a new file is chosen). */
  removeImage: boolean;
}

const emptyForm: NewsFormState = {
  title: EMPTY_LOCALIZED_TEXT,
  excerpt: EMPTY_LOCALIZED_TEXT,
  outlet: "",
  publishedOn: "",
  url: "",
  file: null,
  removeImage: false,
};

const columnHelper = createAppColumnHelper<NewsItemOut>();

/** Blank translations are sent as `null`, which clears them on update. */
function toPayload(form: NewsFormState): NewsItemCreate {
  const text = (value: string) => value.trim() || null;
  return {
    title_nl: form.title.nl.trim(),
    title_fr: text(form.title.fr),
    title_en: text(form.title.en),
    outlet: form.outlet.trim(),
    published_on: form.publishedOn,
    url: form.url.trim(),
    excerpt_nl: text(form.excerpt.nl),
    excerpt_fr: text(form.excerpt.fr),
    excerpt_en: text(form.excerpt.en),
  };
}

function toForm(item: NewsItemOut): NewsFormState {
  return {
    title: { nl: item.title_nl, fr: item.title_fr ?? "", en: item.title_en ?? "" },
    excerpt: { nl: item.excerpt_nl ?? "", fr: item.excerpt_fr ?? "", en: item.excerpt_en ?? "" },
    outlet: item.outlet,
    publishedOn: item.published_on,
    url: item.url,
    file: null,
    removeImage: false,
  };
}

/** The same rule as the backend: an absolute http(s) address, no spaces. The server decides. */
function isWebAddress(value: string): boolean {
  return /^https?:\/\/\S+$/i.test(value.trim());
}

export default function NewsManagement() {
  const queryClient = useQueryClient();
  const itemsKey = queryKeys.admin.newsItems;
  const itemsQuery = useQuery({ queryKey: itemsKey, queryFn: fetchNewsItemsAdmin });
  const items = useMemo(() => itemsQuery.data ?? [], [itemsQuery.data]);

  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<NewsFormState>(emptyForm);
  const [error, setError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const { confirm, confirmDialog } = useConfirmDialog({ admin: true });

  const refresh = useCallback(
    () => void invalidateAdmin(queryClient, [itemsKey, queryKeys.newsAll]),
    [queryClient, itemsKey],
  );

  const saveMutation = useMutation({
    mutationFn: ({
      id,
      data,
    }: { id: null; data: NewsItemCreate } | { id: string; data: NewsItemUpdate }) =>
      id === null
        ? createNewsItem(data, { request: adminTransport(m.admin_error_add_news_item()) })
        : updateNewsItem(id, data, { request: adminTransport(m.admin_error_update_news_item()) }),
    onSettled: refresh,
    retry: false,
  });

  const imageMutation = useMutation({
    mutationFn: async ({ id, file }: { id: string; file: File | null }) => {
      if (file) {
        const body = new FormData();
        body.append("file", file);
        await adminRequest(
          `/api/news/${encodeURIComponent(id)}/image`,
          { method: "POST", body },
          m.admin_error_news_image(),
        );
      } else {
        await clearNewsImage(id, { request: adminTransport(m.admin_error_news_image()) });
      }
    },
    onSettled: refresh,
    retry: false,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      deleteNewsItem(id, { request: adminTransport(m.admin_error_delete_news_item()) }),
    onSettled: refresh,
    retry: false,
  });

  const editing = items.find((item) => item.id === editingId);
  const storedImage = managedNewsImage(editing?.image);

  const openAdd = useCallback(() => {
    setEditingId(null);
    setForm(emptyForm);
    setError(null);
    setShowModal(true);
  }, []);

  const openEdit = useCallback((item: NewsItemOut) => {
    setEditingId(item.id);
    setForm(toForm(item));
    setError(null);
    setShowModal(true);
  }, []);

  const handleSave = useCallback(async () => {
    if (!hasDutch(form.title)) return setError(m.admin_news_title_required());
    if (!form.outlet.trim()) return setError(m.admin_news_outlet_required());
    if (!form.publishedOn) return setError(m.admin_news_date_required());
    if (!form.url.trim()) return setError(m.admin_news_url_required());
    if (!isWebAddress(form.url)) return setError(m.admin_news_url_invalid());
    setError(null);

    let saved: NewsItemOut;
    try {
      saved = await saveMutation.mutateAsync(
        editingId ? { id: editingId, data: toPayload(form) } : { id: null, data: toPayload(form) },
      );
    } catch (err) {
      setError(apiErrorMessage(err, m.admin_content_error_save()));
      return;
    }
    // From here on the mention exists: a failed image must not make the next save create a second one.
    setEditingId(saved.id);
    try {
      if (form.file) await imageMutation.mutateAsync({ id: saved.id, file: form.file });
      else if (form.removeImage && saved.image)
        await imageMutation.mutateAsync({ id: saved.id, file: null });
    } catch (err) {
      setForm((previous) => ({ ...previous, file: null, removeImage: false }));
      setError(
        `${m.admin_news_saved_without_image()} ${apiErrorMessage(err, m.admin_error_news_image())}`,
      );
      return;
    }
    setShowModal(false);
  }, [form, editingId, saveMutation, imageMutation]);

  const handleSetPublished = useCallback(
    async (item: NewsItemOut, published: boolean) => {
      setRowError(null);
      try {
        await saveMutation.mutateAsync({ id: item.id, data: { published } });
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_content_error_save()));
      }
    },
    [saveMutation],
  );

  const handleDelete = useCallback(
    async (item: NewsItemOut) => {
      const confirmed = await confirm({
        title: m.admin_news_delete_title(),
        body: m.admin_news_delete_confirm({ title: item.title_nl }),
        confirmLabel: m.admin_delete(),
        errorFallback: m.admin_error_delete_news_item(),
      });
      if (!confirmed) return;
      setRowError(null);
      try {
        await deleteMutation.mutateAsync(item.id);
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_error_delete_news_item()));
      }
    },
    [confirm, deleteMutation],
  );

  const isMutating = saveMutation.isPending || imageMutation.isPending || deleteMutation.isPending;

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
            const item = row.original;
            const image = managedNewsImage(item.image);
            return (
              <div className="flex items-start gap-3">
                {image && (
                  <img
                    src={image}
                    alt=""
                    className="h-12 w-20 shrink-0 rounded border border-border object-cover"
                  />
                )}
                <div className="min-w-0">
                  <div className="font-semibold wrap-break-word">
                    {item.title_nl}
                    {!item.published && (
                      <Badge variant="secondary" className="ms-2 text-tiny">
                        {m.admin_content_unpublished_badge()}
                      </Badge>
                    )}
                    {languageBadge("NL", true)}
                    {languageBadge("FR", Boolean(item.title_fr))}
                    {languageBadge("EN", Boolean(item.title_en))}
                  </div>
                  <div className="text-subtle text-sm">
                    {item.outlet} · {formatDate(item.published_on, getLocale())}
                  </div>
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
            const item = row.original;
            const name = item.title_nl;
            return (
              <RowActions
                destructive={
                  <RowActionButton
                    destructive
                    icon={TrashIcon}
                    label={m.admin_delete_item({ name })}
                    disabled={isMutating}
                    onClick={() => handleDelete(item)}
                  />
                }
              >
                <RowActionButton
                  icon={PencilIcon}
                  label={m.admin_edit_item({ name })}
                  disabled={isMutating}
                  onClick={() => openEdit(item)}
                />
                <PublishUnpublishButton
                  published={item.published}
                  name={name}
                  disabled={isMutating}
                  onPublish={() => handleSetPublished(item, true)}
                  onUnpublish={() => handleSetPublished(item, false)}
                />
              </RowActions>
            );
          },
        }),
      ]),
    [isMutating, openEdit, handleSetPublished, handleDelete],
  );

  const table = useAppTable({ data: items, columns, getRowId: (row) => row.id }, () => ({}));

  return (
    <>
      <Card tone="secondary">
        <CardHeader className="flex items-center justify-between">
          <span className="font-semibold">{m.admin_content_news_section()}</span>
          <AdminAddButton onClick={openAdd}>{m.admin_add_news_item()}</AdminAddButton>
        </CardHeader>
        <CardContent className="p-0">
          {rowError && (
            <Alert variant="danger" className="m-4 py-1 text-sm">
              {rowError}
            </Alert>
          )}
          {itemsQuery.isError ? (
            <Alert variant="danger" className="m-4 py-1 text-sm">
              {m.admin_error_load_data()}
            </Alert>
          ) : itemsQuery.isPending ? (
            <div className="text-center py-12">
              <Spinner size="sm" role="status">
                <span className="sr-only">{m.admin_loading()}</span>
              </Spinner>
            </div>
          ) : items.length === 0 ? (
            <AdminEmptyState>{m.admin_no_news_items()}</AdminEmptyState>
          ) : (
            <div className="w-full">
              <Table>
                <TableBody>
                  {table.getRowModel().rows.map((row) => (
                    <TableRow
                      key={row.id}
                      id={auditRecordId("news_item", row.original.id)}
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

      <Dialog
        open={showModal}
        onOpenChange={(open) => {
          if (!open) setShowModal(false);
        }}
      >
        <DialogContent admin size="lg">
          <DialogHeader>
            <DialogTitle>
              {editingId ? m.admin_edit_news_item() : m.admin_add_news_item()}
            </DialogTitle>
          </DialogHeader>
          <DialogBody>
            {error && (
              <Alert variant="danger" className="py-1 mb-4 text-sm">
                {error}
              </Alert>
            )}

            <p className="text-sm text-subtle mb-4">{m.admin_news_text_help()}</p>
            <LocalizedInputs
              idPrefix="news-title"
              label={(language) => m.admin_news_title_label_in({ language })}
              values={form.title}
              maxLength={300}
              onChange={(language, text) =>
                setForm((previous) => ({
                  ...previous,
                  title: { ...previous.title, [language]: text },
                }))
              }
            />
            <AdminField className="mb-4" controlId="news-outlet">
              <AdminLabel>{m.admin_news_outlet_label()}</AdminLabel>
              <AdminInput
                type="text"
                maxLength={200}
                value={form.outlet}
                className={ADMIN_CONTROL_CLASS}
                onChange={(event) =>
                  setForm((previous) => ({ ...previous, outlet: event.target.value }))
                }
              />
            </AdminField>
            <AdminField className="mb-4" controlId="news-date">
              <AdminLabel>{m.admin_news_date_label()}</AdminLabel>
              <AdminInput
                type="date"
                value={form.publishedOn}
                className={ADMIN_CONTROL_CLASS}
                onChange={(event) =>
                  setForm((previous) => ({ ...previous, publishedOn: event.target.value }))
                }
              />
            </AdminField>
            <AdminField className="mb-4" controlId="news-url">
              <AdminLabel>{m.admin_news_url_label()}</AdminLabel>
              <AdminDescription>{m.admin_news_url_help()}</AdminDescription>
              <AdminInput
                type="url"
                maxLength={2048}
                value={form.url}
                className={ADMIN_CONTROL_CLASS}
                onChange={(event) =>
                  setForm((previous) => ({ ...previous, url: event.target.value }))
                }
              />
            </AdminField>
            <LocalizedInputs
              idPrefix="news-excerpt"
              label={(language) => m.admin_news_excerpt_label_in({ language })}
              values={form.excerpt}
              multiline
              maxLength={2000}
              onChange={(language, text) =>
                setForm((previous) => ({
                  ...previous,
                  excerpt: { ...previous.excerpt, [language]: text },
                }))
              }
            />
            <AdminField className="mb-2" controlId="news-image">
              <AdminLabel>{m.admin_news_image_label()}</AdminLabel>
              <AdminDescription>{m.admin_news_image_help()}</AdminDescription>
              {storedImage && (
                <div className="flex flex-wrap items-center gap-3">
                  {!form.removeImage && (
                    <img
                      src={storedImage}
                      alt={m.admin_news_image_current()}
                      className="h-20 w-auto rounded border border-border bg-muted object-contain"
                    />
                  )}
                  {form.removeImage && (
                    <p role="status" className="m-0 text-sm text-subtle">
                      {m.admin_news_image_removed()}
                    </p>
                  )}
                  <Button
                    type="button"
                    size="sm"
                    variant={form.removeImage ? "secondary" : "outline-danger"}
                    onClick={() =>
                      setForm((previous) => ({ ...previous, removeImage: !previous.removeImage }))
                    }
                  >
                    {form.removeImage ? m.admin_news_image_keep() : m.admin_news_image_remove()}
                  </Button>
                </div>
              )}
              <AdminInput
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={(event) => {
                  const file = event.target.files?.[0] ?? null;
                  setForm((previous) => ({ ...previous, file }));
                }}
              />
            </AdminField>
          </DialogBody>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setShowModal(false)}>
              {m.admin_action_cancel()}
            </Button>
            <Button
              variant="warning"
              onClick={handleSave}
              disabled={saveMutation.isPending || imageMutation.isPending}
            >
              {m.admin_save()}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      {confirmDialog}
    </>
  );
}
