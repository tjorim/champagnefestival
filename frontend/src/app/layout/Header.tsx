import { m } from "@/paraglide/messages";
import LanguageSwitcher from "./LanguageSwitcher";
import { useNavigationItems } from "./useNavigationItems";
import BrandWordmark from "./BrandWordmark";
import MobileMenu from "./MobileMenu";
import { NavigationSectionsMenu } from "./NavigationSectionsMenu";
import { useLandingAnchorBase } from "./PublicShellContext";

interface HeaderProps {
  onBrandClick?: () => void;
}

const Header = ({ onBrandClick }: HeaderProps) => {
  const { pages, sections, grouped } = useNavigationItems();
  const anchorBase = useLandingAnchorBase();
  return (
    <header className="site-header fixed z-header flex items-center riviera:site-lg:items-start">
      <div className="site-header-container mx-auto flex w-full items-center justify-between gap-4 px-3 riviera:site-lg:grid riviera:site-lg:p-0">
        <a
          href={`${anchorBase}#welcome`}
          className="site-brand inline-flex items-center no-underline"
          onClick={onBrandClick}
        >
          <BrandWordmark />
        </a>

        <nav
          aria-label={m.nav_main_label()}
          className="site-nav hidden site-lg:flex riviera:site-lg:grid"
        >
          {pages.map((link) => (
            <a
              key={link.id}
              href={link.href}
              className="site-nav-link"
              aria-current={link.current ? "page" : undefined}
            >
              {link.label}
            </a>
          ))}
          {grouped ? (
            <NavigationSectionsMenu links={sections} triggerClassName="site-nav-link" />
          ) : (
            sections.map((link) => (
              <a key={link.id} href={link.href} className="site-nav-link">
                {link.label}
              </a>
            ))
          )}
        </nav>

        <div className="flex items-center gap-2">
          <LanguageSwitcher />
          <MobileMenu triggerClassName="site-lg:hidden" />
        </div>
      </div>
    </header>
  );
};

export default Header;
