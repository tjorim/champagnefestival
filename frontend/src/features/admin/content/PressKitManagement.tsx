/**
 * PressKitManagement: add, edit, reorder, publish and delete the downloads of the public press kit page (#1806).
 *
 * Self-contained like FaqManagement (own query and mutations). A download is a Dutch title (French and English
 * optional, falling back to Dutch), an optional description and one file (an image, a PDF or a ZIP). The file is
 * uploaded after the item is saved; an item needs one before it can be published, and a file that is not
 * published cannot be downloaded by anyone. The order is manual: the arrows send the complete new order in one
 * request, like the FAQ. A new download is an unpublished draft.
 */
import {
  deletePressKitItem,
  reorderPressKitItems,
  createPressKitItem,
  updatePressKitItem,
} from "@/api-client/press-kit";

import { useCallback, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDownIcon, ChevronUpIcon, DownloadIcon, PencilIcon, TrashIcon } from "lucide-react";
import { AdminEmptyState } from "@/components/admin/AdminEmptyState";
import {
  AdminDescription,
  AdminField,
  AdminInput,
  AdminLabel,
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
import { Icon } from "@/components/Icon";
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
import type { PressKitItemCreate, PressKitItemOut, PressKitItemUpdate } from "@/api-types";
import { useConfirmDialog } from "@/hooks/useConfirmDialog";
import { adminRequest, adminTransport, downloadFileOrThrow } from "@/lib/api/adminApi";
import { fetchPressKitItemsAdmin } from "@/lib/api/adminFetch";
import { apiErrorMessage } from "@/lib/api/apiErrors";
import "./contentApiErrors";
import { fileTypeLabel, formatFileSize } from "@/lib/press-kit/pressKitFile";
import { invalidateAdmin } from "@/lib/query/queryInvalidation";
import { queryKeys } from "@/lib/query/queryKeys";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import { auditRecordId, focusAuditRecord } from "../shared/auditRecordLink";
import { createAppColumnHelper, useAppTable } from "../shared/useAdminTable";

interface PressKitFormState {
  title: LocalizedText;
  description: LocalizedText;
  /** A newly chosen file, uploaded after the item is saved. */
  file: File | null;
}

const emptyForm: PressKitFormState = {
  title: EMPTY_LOCALIZED_TEXT,
  description: EMPTY_LOCALIZED_TEXT,
  file: null,
};

const columnHelper = createAppColumnHelper<PressKitItemOut>();

/** Blank translations are sent as `null`, which clears them on update. */
function toPayload(form: PressKitFormState): PressKitItemCreate {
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

function toForm(item: PressKitItemOut): PressKitFormState {
  return {
    title: { nl: item.title_nl, fr: item.title_fr ?? "", en: item.title_en ?? "" },
    description: {
      nl: item.description_nl ?? "",
      fr: item.description_fr ?? "",
      en: item.description_en ?? "",
    },
    file: null,
  };
}

/** "PDF · 1.2 MB" for an item with a file, else `null`. */
function fileSummary(item: PressKitItemOut): string | null {
  return item.file_type && item.file_size !== null
    ? `${fileTypeLabel(item.file_type)} · ${formatFileSize(item.file_size, getLocale())}`
    : null;
}

export default function PressKitManagement() {
  const queryClient = useQueryClient();
  const itemsKey = queryKeys.admin.pressKitItems;
  const itemsQuery = useQuery({ queryKey: itemsKey, queryFn: fetchPressKitItemsAdmin });
  const items = useMemo(
    () => [...(itemsQuery.data ?? [])].sort((a, b) => a.position - b.position),
    [itemsQuery.data],
  );

  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<PressKitFormState>(emptyForm);
  const [error, setError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const { confirm, confirmDialog } = useConfirmDialog({ admin: true });

  const refresh = useCallback(
    () =>
      void invalidateAdmin(queryClient, [itemsKey, queryKeys.pressKitAll, queryKeys.contentPages]),
    [queryClient, itemsKey],
  );

  const saveMutation = useMutation({
    mutationFn: ({
      id,
      data,
    }: { id: null; data: PressKitItemCreate } | { id: string; data: PressKitItemUpdate }) =>
      id === null
        ? createPressKitItem(data, { request: adminTransport(m.admin_error_add_press_kit_item()) })
        : updatePressKitItem(id, data, {
            request: adminTransport(m.admin_error_update_press_kit_item()),
          }),
    onSettled: refresh,
    retry: false,
  });

  const fileMutation = useMutation({
    mutationFn: async ({ id, file }: { id: string; file: File }) => {
      const body = new FormData();
      body.append("file", file);
      await adminRequest(
        `/api/press-kit/${encodeURIComponent(id)}/file`,
        { method: "POST", body },
        m.admin_error_press_kit_file(),
      );
    },
    onSettled: refresh,
    retry: false,
  });

  const reorderMutation = useMutation({
    mutationFn: (orderedIds: string[]) =>
      reorderPressKitItems(
        { ordered_ids: orderedIds },
        { request: adminTransport(m.admin_error_reorder_press_kit_items()) },
      ),
    onSettled: refresh,
    retry: false,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      deletePressKitItem(id, { request: adminTransport(m.admin_error_delete_press_kit_item()) }),
    onSettled: refresh,
    retry: false,
  });

  const editing = items.find((item) => item.id === editingId);
  const storedFile = editing ? fileSummary(editing) : null;

  const openAdd = useCallback(() => {
    setEditingId(null);
    setForm(emptyForm);
    setError(null);
    setShowModal(true);
  }, []);

  const openEdit = useCallback((item: PressKitItemOut) => {
    setEditingId(item.id);
    setForm(toForm(item));
    setError(null);
    setShowModal(true);
  }, []);

  const handleSave = useCallback(async () => {
    if (!hasDutch(form.title)) return setError(m.admin_press_kit_title_required());
    setError(null);

    let saved: PressKitItemOut;
    try {
      saved = await saveMutation.mutateAsync(
        editingId ? { id: editingId, data: toPayload(form) } : { id: null, data: toPayload(form) },
      );
    } catch (err) {
      setError(apiErrorMessage(err, m.admin_content_error_save()));
      return;
    }
    // From here on the item exists: a failed upload must not make the next save create a second one.
    setEditingId(saved.id);
    if (form.file) {
      try {
        await fileMutation.mutateAsync({ id: saved.id, file: form.file });
      } catch (err) {
        setForm((previous) => ({ ...previous, file: null }));
        setError(
          `${m.admin_press_kit_saved_without_file()} ${apiErrorMessage(err, m.admin_error_press_kit_file())}`,
        );
        return;
      }
    }
    setShowModal(false);
  }, [form, editingId, saveMutation, fileMutation]);

  const handleSetPublished = useCallback(
    async (item: PressKitItemOut, published: boolean) => {
      setRowError(null);
      try {
        await saveMutation.mutateAsync({ id: item.id, data: { published } });
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_content_error_save()));
      }
    },
    [saveMutation],
  );

  const handleMove = useCallback(
    async (item: PressKitItemOut, direction: "up" | "down") => {
      const index = items.findIndex((entry) => entry.id === item.id);
      const swapIndex = direction === "up" ? index - 1 : index + 1;
      if (index === -1 || swapIndex < 0 || swapIndex >= items.length) return;
      const ordered = items.map((entry) => entry.id);
      [ordered[index], ordered[swapIndex]] = [ordered[swapIndex]!, ordered[index]!];
      setRowError(null);
      try {
        // One atomic call for the whole list: the backend rejects a stale or partial list outright.
        await reorderMutation.mutateAsync(ordered);
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_error_reorder_press_kit_items()));
      }
    },
    [items, reorderMutation],
  );

  const handleCheckFile = useCallback(async (item: PressKitItemOut) => {
    setRowError(null);
    try {
      await downloadFileOrThrow(
        `/api/press-kit/${encodeURIComponent(item.id)}/file`,
        {},
        m.admin_error_press_kit_file(),
        "download",
      );
    } catch (err) {
      setRowError(apiErrorMessage(err, m.admin_error_press_kit_file()));
    }
  }, []);

  const handleDelete = useCallback(
    async (item: PressKitItemOut) => {
      const confirmed = await confirm({
        title: m.admin_press_kit_delete_title(),
        body: m.admin_press_kit_delete_confirm({ title: item.title_nl }),
        confirmLabel: m.admin_delete(),
        errorFallback: m.admin_error_delete_press_kit_item(),
      });
      if (!confirmed) return;
      setRowError(null);
      try {
        await deleteMutation.mutateAsync(item.id);
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_error_delete_press_kit_item()));
      }
    },
    [confirm, deleteMutation],
  );

  const isMutating =
    saveMutation.isPending ||
    fileMutation.isPending ||
    reorderMutation.isPending ||
    deleteMutation.isPending;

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
          id: "reorder",
          header: "",
          enableSorting: false,
          cell: ({ row }) => (
            <div className="flex flex-col">
              <Button
                size="sm"
                variant="link"
                className="p-0 text-content"
                disabled={row.index === 0 || isMutating}
                onClick={() => handleMove(row.original, "up")}
                aria-label={m.admin_faq_move_up_named({ name: row.original.title_nl })}
                title={m.admin_faq_move_up_named({ name: row.original.title_nl })}
              >
                <Icon icon={ChevronUpIcon} />
              </Button>
              <Button
                size="sm"
                variant="link"
                className="p-0 text-content"
                disabled={row.index === items.length - 1 || isMutating}
                onClick={() => handleMove(row.original, "down")}
                aria-label={m.admin_faq_move_down_named({ name: row.original.title_nl })}
                title={m.admin_faq_move_down_named({ name: row.original.title_nl })}
              >
                <Icon icon={ChevronDownIcon} />
              </Button>
            </div>
          ),
        }),
        columnHelper.display({
          id: "content",
          header: "",
          enableSorting: false,
          cell: ({ row }) => {
            const item = row.original;
            const summary = fileSummary(item);
            return (
              <div className="min-w-0">
                <div className="font-semibold wrap-break-word">
                  {item.title_nl}
                  {!item.published && (
                    <Badge variant="secondary" className="ms-2 text-tiny">
                      {m.admin_content_unpublished_badge()}
                    </Badge>
                  )}
                  {!summary && (
                    <Badge variant="outline" className="ms-1 text-tiny">
                      {m.admin_press_kit_no_file_badge()}
                    </Badge>
                  )}
                  {languageBadge("NL", true)}
                  {languageBadge("FR", Boolean(item.title_fr))}
                  {languageBadge("EN", Boolean(item.title_en))}
                </div>
                {summary && <div className="text-subtle text-sm">{summary}</div>}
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
                {item.file_type && (
                  <RowActionButton
                    icon={DownloadIcon}
                    label={m.admin_press_kit_download_checked({ name })}
                    disabled={isMutating}
                    onClick={() => handleCheckFile(item)}
                  />
                )}
                <PublishUnpublishButton
                  published={item.published}
                  name={name}
                  // A download without a file cannot be published (the backend refuses it too).
                  disabled={isMutating || (!item.published && !item.file_type)}
                  onPublish={() => handleSetPublished(item, true)}
                  onUnpublish={() => handleSetPublished(item, false)}
                />
              </RowActions>
            );
          },
        }),
      ]),
    [
      isMutating,
      items.length,
      openEdit,
      handleMove,
      handleCheckFile,
      handleSetPublished,
      handleDelete,
    ],
  );

  const table = useAppTable({ data: items, columns, getRowId: (row) => row.id }, () => ({}));

  return (
    <>
      <Card tone="secondary">
        <CardHeader className="flex items-center justify-between">
          <span className="font-semibold">{m.admin_content_press_kit_section()}</span>
          <AdminAddButton onClick={openAdd}>{m.admin_add_press_kit_item()}</AdminAddButton>
        </CardHeader>
        <CardContent className="p-0">
          <p className="m-4 text-sm text-subtle">{m.admin_press_kit_help()}</p>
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
            <AdminEmptyState>{m.admin_no_press_kit_items()}</AdminEmptyState>
          ) : (
            <div className="w-full">
              <Table>
                <TableBody>
                  {table.getRowModel().rows.map((row) => (
                    <TableRow
                      key={row.id}
                      id={auditRecordId("press_kit_item", row.original.id)}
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
              {editingId ? m.admin_edit_press_kit_item() : m.admin_add_press_kit_item()}
            </DialogTitle>
          </DialogHeader>
          <DialogBody>
            {error && (
              <Alert variant="danger" className="py-1 mb-4 text-sm">
                {error}
              </Alert>
            )}

            <p className="text-sm text-subtle mb-4">{m.admin_press_kit_text_help()}</p>
            <LocalizedInputs
              idPrefix="press-kit-title"
              label={(language) => m.admin_press_kit_title_label_in({ language })}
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
              idPrefix="press-kit-description"
              label={(language) => m.admin_press_kit_description_label_in({ language })}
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
            <AdminField className="mb-2" controlId="press-kit-file">
              <AdminLabel>{m.admin_press_kit_file_label()}</AdminLabel>
              <AdminDescription>{m.admin_press_kit_file_help()}</AdminDescription>
              <p className="m-0 mb-2 text-sm text-subtle">
                {storedFile
                  ? m.admin_press_kit_file_current({
                      type: fileTypeLabel(editing?.file_type ?? ""),
                      size: formatFileSize(editing?.file_size ?? 0, getLocale()),
                    })
                  : m.admin_press_kit_file_none()}
              </p>
              <AdminInput
                type="file"
                accept="image/png,image/jpeg,image/webp,application/pdf,application/zip,.png,.jpg,.jpeg,.webp,.pdf,.zip"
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
              disabled={saveMutation.isPending || fileMutation.isPending}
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
