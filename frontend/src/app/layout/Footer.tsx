import { cn } from "@/lib/utils";
import { useTodayKey } from "@/hooks/useTodayKey";
import { Link } from "@tanstack/react-router";
import { isCurrentPath } from "@/config/navigation";
import { useNavigationItems } from "./useNavigationItems";
import { useCurrentPath } from "./PublicShellContext";
import { getLocale } from "@/paraglide/runtime";
import { localizedPublicPath } from "@/config/localePath";
import { m } from "@/paraglide/messages";

const Footer = () => {
  const { pages, sections } = useNavigationItems();
  const currentPath = useCurrentPath();
  const privacyPath = localizedPublicPath("/privacy", getLocale());
  const privacyIsCurrent = isCurrentPath(privacyPath, currentPath);
  const currentYear = Number(useTodayKey().slice(0, 4));

  return (
    <footer className="site-footer">
      <div className="site-container mx-auto w-full">
        <nav
          aria-label={m.footer_navigation_label()}
          className="mb-6 flex flex-wrap justify-center gap-x-6 gap-y-2 site-md:justify-start"
        >
          {[...pages, ...sections].map((link) => (
            <a
              key={link.id}
              href={link.href}
              className={cn(
                "text-inverse footer-link",
                // The current page is underlined, so it is not marked by colour alone.
                link.current ? "underline underline-offset-4" : "no-underline",
              )}
              aria-current={link.current ? "page" : undefined}
            >
              {link.label}
            </a>
          ))}
        </nav>
        <div className="flex flex-wrap -mx-3 *:w-full *:px-column-gutter items-center">
          <div className="site-md:w-6/12 mb-4 site-md:mb-0 text-center site-md:text-left">
            <p className="mb-0">
              &copy; {currentYear} {m.festival_name()}. {m.footer_rights()}
            </p>
          </div>
          <div className="site-md:w-6/12 flex flex-wrap items-baseline justify-center gap-x-4 gap-y-1 site-md:justify-end">
            <a
              href={privacyPath}
              className={cn(
                "text-inverse footer-link",
                privacyIsCurrent ? "underline underline-offset-4" : "no-underline",
              )}
              aria-current={privacyIsCurrent ? "page" : undefined}
            >
              {m.footer_privacy()}
            </a>
            {/* Staff entry point: a plain small footer link rather than a header button. */}
            <Link to="/admin" className="text-inverse text-sm no-underline footer-link">
              {m.admin_title()}
            </Link>
          </div>
        </div>
      </div>
    </footer>
  );
};

export default Footer;
