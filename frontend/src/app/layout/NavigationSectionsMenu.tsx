import { ChevronDownIcon } from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { NavigationLink } from "@/config/navigation";
import { cn } from "@/lib/utils";
import { m } from "@/paraglide/messages";

interface NavigationSectionsMenuProps {
  links: NavigationLink[];
  /** Classes of the trigger, so it looks like the header's other entries in every theme. */
  triggerClassName?: string;
}

/**
 * The landing page's sections under one "This edition" entry, for a header that also carries
 * page links. A menu button with arrow-key navigation; every item is a plain link, so a
 * section is reachable from an inner page too.
 */
export function NavigationSectionsMenu({ links, triggerClassName }: NavigationSectionsMenuProps) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className={cn("gap-1.5", triggerClassName)}>
        {m.nav_this_edition()}
        <ChevronDownIcon aria-hidden="true" className="size-3" />
      </DropdownMenuTrigger>
      <DropdownMenuContent admin={false} align="start" className="min-w-48">
        {links.map((link) => (
          <DropdownMenuItem
            key={link.id}
            nativeButton={false}
            render={<a href={link.href} />}
            className="px-3 py-2 text-inherit no-underline data-highlighted:text-accent-foreground"
          >
            {link.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
