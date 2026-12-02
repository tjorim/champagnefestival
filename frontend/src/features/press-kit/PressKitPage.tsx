import { DownloadIcon } from "lucide-react";
import { useLandingAnchorBase } from "@/app/layout/PublicShellContext";
import { Alert } from "@/components/ui/alert";
import { ButtonLink } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { PageColumn } from "@/components/PageColumn";
import { useContentPage } from "@/features/content-pages/useContentPages";
import { fileTypeLabel, formatFileSize, pressKitDownloadHref } from "@/lib/press-kit/pressKitFile";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import type { PressKitItemPublicOut } from "@/api-types";
import { usePublishedPressKit } from "./usePressKit";

function DownloadRow({ item }: { item: PressKitItemPublicOut }) {
  const href = pressKitDownloadHref(item.download_url);
  const type = fileTypeLabel(item.file_type);
  const size = formatFileSize(item.file_size, getLocale());
  return (
    <li className="flex flex-col gap-3 rounded-lg border border-border p-4 site-md:flex-row site-md:items-center site-md:justify-between">
      <div className="flex min-w-0 flex-col gap-1">
        <h3 className="m-0 text-xl font-semibold text-highlight wrap-break-word">{item.title}</h3>
        {item.description && <p className="m-0 wrap-break-word">{item.description}</p>}
        <p className="m-0 text-subtle">
          {type} · {size}
        </p>
      </div>
      {href && (
        <ButtonLink href={href} download variant="outline-primary" className="shrink-0">
          <DownloadIcon aria-hidden="true" />
          {m.press_download()}
          <span className="sr-only">
            {" "}
            {item.title} ({type}, {size})
          </span>
        </ButtonLink>
      )}
    </li>
  );
}

/**
 * The press kit (#1806): the managed introduction text (the content page `press`, when published),
 * the published downloads in their order with file type and size, and a link to the contact section.
 * No registration action. A download is a plain link to the guarded API route, which answers only
 * while the item is published.
 */
export default function PressKitPage() {
  const downloads = usePublishedPressKit();
  const intro = useContentPage("press");
  const anchorBase = useLandingAnchorBase();
  const items = downloads.data ?? [];
  const page = intro.data ?? null;
  const pending = downloads.isPending || intro.isPending;

  return (
    <PageColumn>
      <div id="press-kit">
        {pending && (
          <div className="py-12 text-center">
            <Spinner role="status" aria-label={m.ui_loading()} />
          </div>
        )}
        {downloads.isError && <Alert variant="danger">{m.press_error()}</Alert>}
        {!pending && !downloads.isError && !page && items.length === 0 && (
          <p className="text-subtle">{m.press_empty()}</p>
        )}
        {page && (
          // Trusted: the backend renders and sanitises this Markdown with an explicit allowlist
          // (app.services.policy_markdown), the same renderer as the other text pages. A language
          // without a translation gets Dutch; `lang` marks that.
          <div
            className="mb-8"
            lang={page.locale}
            dangerouslySetInnerHTML={{ __html: page.html }}
          />
        )}
        {items.length > 0 && (
          <section aria-labelledby="press-kit-downloads" className="mb-8">
            <h2 id="press-kit-downloads" className="mb-4 text-2xl text-highlight">
              {m.press_downloads_heading()}
            </h2>
            <ul className="m-0 flex list-none flex-col gap-4 p-0">
              {items.map((item) => (
                <DownloadRow key={item.id} item={item} />
              ))}
            </ul>
          </section>
        )}
        {!pending && (
          <p>
            <a
              href={`${anchorBase}#contact`}
              className="text-highlight underline underline-offset-4"
            >
              {m.press_contact()}
            </a>
          </p>
        )}
      </div>
    </PageColumn>
  );
}
