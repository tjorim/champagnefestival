import { ChevronDownIcon, ChevronRightIcon } from "lucide-react";
import { Icon } from "@/components/Icon";
import { Button } from "@/components/ui/button";
import { m } from "@/paraglide/messages";

/**
 * The one "show archived" control (docs/frontend-ui.md, "Active, archived,
 * published, current and revoked"). Lists hide archived rows by default; this
 * toggle reveals them below the rows that are offered. It renders nothing when
 * there is nothing archived to show.
 */
export function ShowArchivedToggle({
  count,
  shown,
  onShownChange,
  className,
}: {
  count: number;
  shown: boolean;
  onShownChange: (shown: boolean) => void;
  className?: string;
}) {
  if (count === 0) return null;
  return (
    <Button
      type="button"
      variant="link"
      size="sm"
      className={className ?? "text-subtle px-0"}
      aria-expanded={shown}
      onClick={() => onShownChange(!shown)}
    >
      <Icon icon={shown ? ChevronDownIcon : ChevronRightIcon} />
      {shown ? m.admin_hide_archived({ count }) : m.admin_show_archived({ count })}
    </Button>
  );
}
