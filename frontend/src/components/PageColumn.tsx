import type { ReactNode } from "react";

/** The centred content column of the inner public pages (the archive, the text pages), the same one the privacy policy uses. */
export function PageColumn({ children }: { children: ReactNode }) {
  return (
    <section className="pt-6 pb-12">
      <div className="site-container mx-auto w-full">
        <div className="flex flex-wrap -mx-3 *:w-full *:px-column-gutter justify-center">
          <div className="w-full site-content-column site-md:w-content-md site-lg:w-content-lg">
            {children}
          </div>
        </div>
      </div>
    </section>
  );
}
