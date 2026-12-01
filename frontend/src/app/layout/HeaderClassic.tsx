import { cn } from "@/lib/utils";
import LanguageSwitcher from "./LanguageSwitcher";
import { useNavigationItems } from "./useNavigationItems";
import BrandWordmark from "./BrandWordmark";
import MobileMenu from "./MobileMenu";
import { NavigationSectionsMenu } from "./NavigationSectionsMenu";
import { useLandingAnchorBase } from "./PublicShellContext";

/** Pre-refresh header design, kept for the classic/new preview switcher. */
const HeaderClassic = () => {
  const { pages, sections, grouped } = useNavigationItems();
  const anchorBase = useLandingAnchorBase();
  return (
    <nav className="fixed inset-x-0 top-0 z-1030 bg-muted text-foreground shadow py-2">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-3">
        <a href={`${anchorBase}#welcome`} className="flex items-center text-base no-underline">
          <BrandWordmark />
        </a>

        <div className="hidden items-center gap-3 lg:flex">
          {pages.map((link) => (
            <a
              key={link.id}
              href={link.href}
              className={cn(
                "text-sm text-foreground",
                link.current ? "underline underline-offset-4" : "no-underline",
              )}
              aria-current={link.current ? "page" : undefined}
            >
              {link.label}
            </a>
          ))}
          {grouped ? (
            <NavigationSectionsMenu
              links={sections}
              triggerClassName="inline-flex items-center text-sm text-foreground"
            />
          ) : (
            sections.map((link) => (
              <a key={link.id} href={link.href} className="text-sm text-foreground no-underline">
                {link.label}
              </a>
            ))
          )}
        </div>

        <div className="flex items-center gap-3">
          <LanguageSwitcher />
          <MobileMenu triggerClassName="lg:hidden" />
        </div>
      </div>
    </nav>
  );
};

export default HeaderClassic;
