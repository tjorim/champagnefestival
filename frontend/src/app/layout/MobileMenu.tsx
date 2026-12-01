import { Dialog } from "@base-ui/react/dialog";
import { Link } from "@tanstack/react-router";
import { MenuIcon, ShieldCheckIcon, XIcon } from "lucide-react";
import { useState } from "react";
import { useNavigationItems } from "./useNavigationItems";
import { cn } from "@/lib/utils";
import { m } from "@/paraglide/messages";
import BrandWordmark from "./BrandWordmark";

interface MobileMenuProps {
  /** Extra classes for the trigger, e.g. to hide it from the desktop breakpoint. */
  triggerClassName?: string;
}

/**
 * Slide-in navigation sheet for narrow screens: the page links and sections as
 * large tap targets, with the staff-only admin entry kept out of the crowded header.
 */
const MobileMenu = ({ triggerClassName }: MobileMenuProps) => {
  const { pages, sections, grouped } = useNavigationItems();
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger
        className={cn("icon-link site-menu-button gap-1.5", triggerClassName)}
        aria-label={m.admin_toggle_navigation()}
      >
        <MenuIcon aria-hidden="true" className="size-5" />
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Backdrop className="fixed inset-0 z-dialog bg-foreground/50 transition-opacity duration-300 data-ending-style:opacity-0 data-starting-style:opacity-0 motion-reduce:transition-none" />
        <Dialog.Popup className="site-mobile-menu-panel fixed inset-y-0 right-0 z-popup m-0 flex w-full max-w-sm flex-col gap-8 overflow-y-auto rounded-none p-6 transition-transform duration-300 data-ending-style:translate-x-full data-starting-style:translate-x-full motion-reduce:transition-none">
          <div className="flex items-start justify-between gap-4">
            <Dialog.Title className="m-0 text-base">
              <BrandWordmark />
            </Dialog.Title>
            <Dialog.Close className="icon-link text-inherit" aria-label={m.close()}>
              <XIcon aria-hidden="true" />
            </Dialog.Close>
          </div>
          <nav aria-label={m.nav_main_label()} className="flex flex-col gap-6">
            {pages.length > 0 && (
              <ul className="m-0 flex list-none flex-col gap-1 p-0">
                {pages.map((link) => (
                  <li key={link.id}>
                    <a
                      href={link.href}
                      className="site-mobile-link text-xl"
                      aria-current={link.current ? "page" : undefined}
                      onClick={close}
                    >
                      {link.label}
                    </a>
                  </li>
                ))}
              </ul>
            )}
            {sections.length > 0 && (
              <div className="flex flex-col gap-1">
                {grouped && (
                  <p
                    id="site-mobile-sections"
                    className="site-mobile-link site-mobile-heading m-0 text-sm"
                  >
                    {m.nav_this_edition()}
                  </p>
                )}
                <ul
                  aria-labelledby={grouped ? "site-mobile-sections" : undefined}
                  className="m-0 flex list-none flex-col gap-1 p-0"
                >
                  {sections.map((link) => (
                    <li key={link.id}>
                      <a href={link.href} className="site-mobile-link text-xl" onClick={close}>
                        {link.label}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </nav>
          <Link
            to="/admin"
            className="site-mobile-link inline-flex items-center gap-2 text-sm"
            onClick={close}
          >
            <ShieldCheckIcon aria-hidden="true" className="size-4" />
            {m.admin_title()}
          </Link>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
};

export default MobileMenu;
