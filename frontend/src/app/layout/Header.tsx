import LanguageSwitcher from "./LanguageSwitcher";
import { useNavigationItems } from "./useNavigationItems";
import BrandWordmark from "./BrandWordmark";
import MobileMenu from "./MobileMenu";
import { useLandingAnchorBase } from "./PublicShellContext";

interface HeaderProps {
  onBrandClick?: () => void;
}

const Header = ({ onBrandClick }: HeaderProps) => {
  const navigationItems = useNavigationItems();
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

        <div className="site-nav hidden site-lg:flex riviera:site-lg:grid">
          {navigationItems.map((item) => (
            <a key={item.href} href={item.href} className="site-nav-link">
              {item.getLabel()}
            </a>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <LanguageSwitcher />
          <MobileMenu triggerClassName="site-lg:hidden" />
        </div>
      </div>
    </header>
  );
};

export default Header;
