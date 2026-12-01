import type { ReactNode } from "react";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { localizedPublicPath } from "@/config/localePath";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";

interface PageHeaderProps {
  title: string;
  /** Optional one-line introduction under the title. */
  lead?: ReactNode;
}

/**
 * Compact header of an inner page: a breadcrumb back to the landing page, the page title as
 * the document's `h1` and an optional lead. It carries no call to action, as the festival is
 * free to enter. Themes restyle it through the `site-page-header` rules in their stylesheets.
 */
export function PageHeader({ title, lead }: PageHeaderProps) {
  return (
    <header className="site-page-header pt-10 pb-2">
      <div className="site-container mx-auto w-full">
        <div className="flex flex-wrap -mx-3 *:w-full *:px-column-gutter justify-center">
          <div className="site-content-column site-md:w-content-md site-lg:w-content-lg">
            <Breadcrumb
              aria-label={m.page_breadcrumb_label()}
              className="site-page-breadcrumb mb-3"
            >
              <BreadcrumbList className="m-0 list-none p-0 text-inherit">
                <BreadcrumbItem>
                  <BreadcrumbLink
                    render={<a href={localizedPublicPath("/", getLocale())} />}
                    className="text-inherit underline underline-offset-4 opacity-80 hover:opacity-100"
                  >
                    {m.festival_name()}
                  </BreadcrumbLink>
                </BreadcrumbItem>
                <BreadcrumbSeparator />
                <BreadcrumbItem>
                  <BreadcrumbPage className="text-inherit">{title}</BreadcrumbPage>
                </BreadcrumbItem>
              </BreadcrumbList>
            </Breadcrumb>
            <h1 className="site-page-title mb-2 text-highlight">{title}</h1>
            {lead && <p className="site-page-lead mb-0 opacity-80">{lead}</p>}
          </div>
        </div>
      </div>
    </header>
  );
}
