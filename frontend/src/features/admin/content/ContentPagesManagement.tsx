/**
 * ContentPagesManagement: edit and publish the managed text pages (History, Practical information; #1802).
 *
 * Self-contained like FaqManagement (own query and mutations). The pages are seeded as unpublished drafts and
 * cannot be created or deleted here: each one has fixed, translated URLs. Dutch text is required to publish,
 * French and English are optional translations (a language shows only when its title and text are both filled,
 * otherwise visitors read Dutch). The text is Markdown, previewed through the renderer and sanitiser the
 * public page and the privacy policy use.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PencilIcon } from "lucide-react";
import { AdminEmptyState } from "@/components/admin/AdminEmptyState";
import {
  LANGUAGES,
  LocalizedInputs,
  type Language,
  type LocalizedText,
} from "@/components/admin/LocalizedFields";
import { PublishUnpublishButton, RowActionButton, RowActions } from "@/components/admin/RowActions";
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
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import type { ContentPageOut, ContentPageUpdate, PolicyRenderOut } from "@/api-types";
import { navigationItems, pageLinkPath } from "@/config/navigation";
import { fetchContentPagesAdmin } from "@/lib/api/adminFetch";
import { fetchJsonOrThrow } from "@/lib/api/adminApi";
import { apiErrorMessage } from "@/lib/api/apiErrors";
import { invalidateAdmin } from "@/lib/query/queryInvalidation";
import { queryKeys } from "@/lib/query/queryKeys";
import { m } from "@/paraglide/messages";
import { auditRecordId, focusAuditRecord } from "../shared/auditRecordLink";
import { useAppTable, createAppColumnHelper } from "../shared/useAdminTable";

interface PageFormState {
  title: LocalizedText;
  body: LocalizedText;
}

const columnHelper = createAppColumnHelper<ContentPageOut>();

function toForm(page: ContentPageOut): PageFormState {
  return {
    title: { nl: page.title_nl, fr: page.title_fr ?? "", en: page.title_en ?? "" },
    body: { nl: page.body_nl, fr: page.body_fr ?? "", en: page.body_en ?? "" },
  };
}

/** The text the backend stores: no blank lines around it, but the first line's indentation stays (Markdown code). */
function tidyBody(value: string): string {
  return value.replace(/^(?:[ \t]*\r?\n)+/, "").trimEnd();
}

/** Blank translations are sent as `null`, which clears them. */
function toUpdate(form: PageFormState): ContentPageUpdate {
  const title = (value: string) => value.trim() || null;
  const body = (value: string) => tidyBody(value) || null;
  return {
    title_nl: form.title.nl.trim(),
    title_fr: title(form.title.fr),
    title_en: title(form.title.en),
    body_nl: tidyBody(form.body.nl),
    body_fr: body(form.body.fr),
    body_en: body(form.body.en),
  };
}

/** The Dutch path of the page, for the list. The slugs are fixed per page key (see `navigationItems`). */
function pagePath(key: string): string | undefined {
  const item = navigationItems.find((entry) => entry.kind === "page" && entry.id === key);
  return item?.kind === "page" ? pageLinkPath(item, "nl") : undefined;
}

/** The sanitised HTML of *markdown*, from the public renderer, debounced while typing. */
function useMarkdownPreview(markdown: string): string {
  const [rendered, setRendered] = useState({ source: "", html: "" });
  useEffect(() => {
    if (!markdown.trim()) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      fetchJsonOrThrow<PolicyRenderOut>(
        "/api/policies/render",
        { method: "POST", body: JSON.stringify({ markdown }) },
        m.admin_error_render_preview(),
      )
        .then((result) => {
          if (!cancelled) setRendered({ source: markdown, html: result.html });
        })
        .catch(() => {
          if (!cancelled) setRendered({ source: "", html: "" });
        });
    }, 400);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [markdown]);
  // Only the rendering of this very text is shown: after a language switch or an edit the panel is
  // empty until the new rendering arrives, never the previous language's.
  return rendered.source === markdown ? rendered.html : "";
}

export default function ContentPagesManagement() {
  const queryClient = useQueryClient();
  const pagesKey = queryKeys.admin.contentPages;
  const pagesQuery = useQuery({ queryKey: pagesKey, queryFn: fetchContentPagesAdmin });
  const pages = useMemo(() => pagesQuery.data ?? [], [pagesQuery.data]);

  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [form, setForm] = useState<PageFormState | null>(null);
  const [language, setLanguage] = useState<Language>("nl");
  const [error, setError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);

  const saveMutation = useMutation({
    mutationFn: ({ key, data }: { key: string; data: ContentPageUpdate }) =>
      fetchJsonOrThrow<ContentPageOut>(
        `/api/content-pages/${encodeURIComponent(key)}`,
        { method: "PUT", body: JSON.stringify(data) },
        m.admin_error_update_content_page(),
      ),
    onSettled: () => void invalidateAdmin(queryClient, [pagesKey, queryKeys.contentPages]),
    retry: false,
  });

  const editing = pages.find((page) => page.key === editingKey);
  const preview = useMarkdownPreview(form?.body[language] ?? "");

  const openEdit = useCallback((page: ContentPageOut) => {
    setEditingKey(page.key);
    setForm(toForm(page));
    setLanguage("nl");
    setError(null);
  }, []);

  const closeEdit = useCallback(() => {
    setEditingKey(null);
    setForm(null);
  }, []);

  const handleSave = useCallback(async () => {
    if (!editingKey || !form) return;
    if (!form.title.nl.trim()) {
      setError(m.admin_content_page_title_required());
      return;
    }
    setError(null);
    try {
      await saveMutation.mutateAsync({ key: editingKey, data: toUpdate(form) });
      closeEdit();
    } catch (err) {
      setError(apiErrorMessage(err, m.admin_error_update_content_page()));
    }
  }, [editingKey, form, saveMutation, closeEdit]);

  const handleSetPublished = useCallback(
    async (page: ContentPageOut, published: boolean) => {
      setRowError(null);
      try {
        await saveMutation.mutateAsync({ key: page.key, data: { published } });
      } catch (err) {
        setRowError(apiErrorMessage(err, m.admin_error_update_content_page()));
      }
    },
    [saveMutation],
  );

  const translated = (label: string, done: boolean) => (
    <Badge key={label} variant={done ? "success" : "outline"} className="ms-1 text-tiny">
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
            const page = row.original;
            const path = pagePath(page.key);
            return (
              <>
                <div className="font-semibold">
                  {page.title_nl}
                  {!page.published && (
                    <Badge variant="secondary" className="ms-2 text-tiny">
                      {m.admin_content_unpublished_badge()}
                    </Badge>
                  )}
                  {translated("NL", Boolean(page.body_nl.trim()))}
                  {translated("FR", Boolean(page.title_fr && page.body_fr))}
                  {translated("EN", Boolean(page.title_en && page.body_en))}
                </div>
                {path &&
                  (page.published ? (
                    <a className="text-sm" href={path}>
                      {path}
                    </a>
                  ) : (
                    <span className="text-subtle text-sm">{path}</span>
                  ))}
              </>
            );
          },
        }),
        columnHelper.display({
          id: "actions",
          header: "",
          enableSorting: false,
          cell: ({ row }) => {
            const page = row.original;
            return (
              <RowActions>
                <RowActionButton
                  icon={PencilIcon}
                  label={m.admin_edit_item({ name: page.title_nl })}
                  disabled={saveMutation.isPending}
                  onClick={() => openEdit(page)}
                />
                <PublishUnpublishButton
                  published={page.published}
                  name={page.title_nl}
                  disabled={saveMutation.isPending}
                  onPublish={() => handleSetPublished(page, true)}
                  onUnpublish={() => handleSetPublished(page, false)}
                />
              </RowActions>
            );
          },
        }),
      ]),
    [saveMutation.isPending, openEdit, handleSetPublished],
  );

  const table = useAppTable({ data: pages, columns, getRowId: (row) => row.key }, () => ({}));

  return (
    <>
      <Card tone="secondary">
        <CardHeader>
          <span className="font-semibold">{m.admin_content_pages_section()}</span>
        </CardHeader>
        <CardContent className="p-0">
          <p className="m-4 text-sm text-subtle">{m.admin_content_pages_help()}</p>
          {rowError && (
            <Alert variant="danger" className="m-4 py-1 text-sm">
              {rowError}
            </Alert>
          )}
          {pagesQuery.isError ? (
            <Alert variant="danger" className="m-4 py-1 text-sm">
              {m.admin_error_load_data()}
            </Alert>
          ) : pagesQuery.isPending ? (
            <div className="py-12 text-center">
              <Spinner size="sm" role="status">
                <span className="sr-only">{m.admin_loading()}</span>
              </Spinner>
            </div>
          ) : pages.length === 0 ? (
            <AdminEmptyState>{m.admin_no_content_pages()}</AdminEmptyState>
          ) : (
            <div className="w-full">
              <Table>
                <TableBody>
                  {table.getRowModel().rows.map((row) => (
                    <TableRow
                      key={row.id}
                      id={auditRecordId("content_page", row.original.key)}
                      tabIndex={-1}
                      ref={focusAuditRecord}
                      className={!row.original.published ? "opacity-50" : undefined}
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
        open={editing !== undefined && form !== null}
        onOpenChange={(open) => {
          if (!open) closeEdit();
        }}
      >
        <DialogContent admin size="lg">
          <DialogHeader>
            <DialogTitle>
              {m.admin_edit_content_page()}
              {editing ? `: ${editing.title_nl}` : ""}
            </DialogTitle>
          </DialogHeader>
          <DialogBody>
            {error && (
              <Alert variant="danger" className="mb-4 py-1 text-sm">
                {error}
              </Alert>
            )}
            {form && (
              <>
                <ToggleGroup
                  value={[language]}
                  onValueChange={(values) => {
                    const next = LANGUAGES.find((entry) => entry.language === values[0]);
                    if (next) setLanguage(next.language);
                  }}
                  aria-label={m.language_select()}
                  variant="outline"
                  size="sm"
                  className="mb-4"
                >
                  {LANGUAGES.map(({ language: code }) => (
                    <ToggleGroupItem key={code} value={code}>
                      {code.toUpperCase()}
                    </ToggleGroupItem>
                  ))}
                </ToggleGroup>
                <LocalizedInputs
                  idPrefix="content-page-title"
                  label={(name) => m.admin_content_page_title_label_in({ language: name })}
                  values={form.title}
                  language={language}
                  maxLength={200}
                  onChange={(code, text) =>
                    setForm(
                      (previous) =>
                        previous && { ...previous, title: { ...previous.title, [code]: text } },
                    )
                  }
                />
                <LocalizedInputs
                  idPrefix="content-page-body"
                  label={(name) => m.admin_content_page_body_label_in({ language: name })}
                  values={form.body}
                  language={language}
                  multiline
                  rows={12}
                  maxLength={200000}
                  onChange={(code, text) =>
                    setForm(
                      (previous) =>
                        previous && { ...previous, body: { ...previous.body, [code]: text } },
                    )
                  }
                />
                <section aria-labelledby="content-page-preview-label">
                  <p id="content-page-preview-label" className="mb-1 text-sm text-subtle">
                    {m.admin_content_page_preview_label()}
                  </p>
                  <div
                    className="min-h-32 rounded-md border border-border bg-muted p-4"
                    lang={language}
                    // Trusted: `preview` is the sanitised HTML the backend's shared render_markdown()
                    // returned, the renderer the public page uses.
                    dangerouslySetInnerHTML={{ __html: preview }}
                  />
                </section>
              </>
            )}
          </DialogBody>
          <DialogFooter>
            <Button variant="secondary" onClick={closeEdit}>
              {m.admin_action_cancel()}
            </Button>
            <Button variant="warning" onClick={handleSave} disabled={saveMutation.isPending}>
              {m.admin_save()}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
