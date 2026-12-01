import {
  auditRecordId,
  focusAuditRecord,
  isAuditRecordTarget,
} from "@/features/admin/shared/auditRecordLink";
import { AdminEmptyState } from "@/components/admin/AdminEmptyState";
import {
  AdminAddButton,
  ArchiveRestoreButton,
  RowActionButton,
  RowActions,
} from "@/components/admin/RowActions";
import { CircleIcon, PencilIcon, SquareIcon, TrashIcon, TriangleAlertIcon } from "lucide-react";
import { Icon } from "@/components/Icon";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { PresentationList, PresentationListItem } from "@/components/ui/presentation-list";
import { getLocale } from "@/paraglide/runtime";
import { m } from "@/paraglide/messages";
import type { Room, TableType, Venue } from "@/api-types";
import { safeRoomColor } from "@/lib/venue/layoutUtils";
import { isArchived, isOffered } from "@/lib/archive";

export interface VenueCardActions {
  openEditVenue: (venue: Venue) => void;
  handleRestoreVenue: (id: string) => void;
  setConfirmArchiveVenueId: (id: string) => void;
  setConfirmDeleteVenueId: (id: string) => void;
  openAddRoom: (venueId: string) => void;
  openEditRoom: (room: Room) => void;
  handleArchiveRoom: (roomId: string) => void;
  handleRestoreRoom: (roomId: string) => void;
  setConfirmDeleteRoomId: (id: string) => void;
  openAddTableType: (venueId: string) => void;
  openEditTableType: (tableType: TableType) => void;
  handleArchiveTableType: (id: string) => void;
  handleRestoreTableType: (id: string) => void;
  setConfirmDeleteTableTypeId: (id: string) => void;
}

/**
 * What still refers to a record decides whether Delete or Archive is offered
 * (docs/frontend-ui.md): a record that is used can only be archived.
 */
export interface VenueCardUsage {
  /** An edition is held at this venue. */
  venueUsedByEdition: boolean;
  /** Rooms that a layout uses. */
  roomIdsWithLayouts: ReadonlySet<string>;
  /** Table types that a table uses. */
  tableTypeIdsInUse: ReadonlySet<string>;
}

interface VenueCardProps {
  venue: Venue;
  rooms: Room[];
  tableTypes: TableType[];
  actions: VenueCardActions;
  usage: VenueCardUsage;
  /** Whether archived rooms and table types are listed. */
  showArchived: boolean;
}

/** One venue with its rooms and table types. */
export function VenueCard({
  venue,
  rooms,
  tableTypes,
  actions,
  usage,
  showArchived,
}: VenueCardProps) {
  const {
    openEditVenue,
    handleRestoreVenue,
    setConfirmArchiveVenueId,
    setConfirmDeleteVenueId,
    openAddRoom,
    openEditRoom,
    handleArchiveRoom,
    handleRestoreRoom,
    setConfirmDeleteRoomId,
    openAddTableType,
    openEditTableType,
    handleArchiveTableType,
    handleRestoreTableType,
    setConfirmDeleteTableTypeId,
  } = actions;
  const number = new Intl.NumberFormat(getLocale(), { maximumFractionDigits: 3 });
  const venueArchived = isArchived(venue);
  const allVenueRooms = rooms.filter((r) => r.venue_id === venue.id);
  const allVenueTableTypes = tableTypes.filter((tt) => tt.venue_id === venue.id);
  const venueRooms = showArchived ? allVenueRooms : allVenueRooms.filter(isOffered);
  const venueTableTypes = showArchived ? allVenueTableTypes : allVenueTableTypes.filter(isOffered);
  // A venue can be deleted only while nothing refers to it: no edition, room or table type.
  const canDeleteVenue =
    !usage.venueUsedByEdition && allVenueRooms.length === 0 && allVenueTableTypes.length === 0;
  const showProperties =
    !venueArchived ||
    venueRooms.some((room) => isAuditRecordTarget("room", room.id)) ||
    venueTableTypes.some((type) => isAuditRecordTarget("table_type", type.id));
  const locationLine = [venue.address, venue.city, venue.postal_code, venue.country]
    .filter(Boolean)
    .join(", ");
  return (
    <Card
      id={auditRecordId("venue", venue.id)}
      tabIndex={-1}
      ref={focusAuditRecord}
      tone="secondary"
      className={cn(venueArchived && "opacity-75")}
    >
      <CardHeader className="flex items-start justify-between gap-2">
        <div>
          <div className="font-semibold">
            {venue.name}
            {venueArchived && (
              <Badge variant="secondary" className="ms-2 text-tiny">
                {m.admin_archived_badge()}
              </Badge>
            )}
          </div>
          <div className="text-subtle text-sm">{locationLine || "—"}</div>
        </div>
        <RowActions
          className="shrink-0"
          destructive={
            canDeleteVenue ? (
              <RowActionButton
                destructive
                icon={TrashIcon}
                label={m.admin_delete_item({ name: venue.name })}
                onClick={() => setConfirmDeleteVenueId(venue.id)}
              />
            ) : undefined
          }
        >
          <RowActionButton
            icon={PencilIcon}
            label={m.admin_edit_item({ name: venue.name })}
            onClick={() => openEditVenue(venue)}
          />
          <ArchiveRestoreButton
            archived={venueArchived}
            name={venue.name}
            onArchive={() => setConfirmArchiveVenueId(venue.id)}
            onRestore={() => handleRestoreVenue(venue.id)}
          />
        </RowActions>
      </CardHeader>
      {showProperties && (
        <CardContent className="py-2">
          <div className="flex items-center justify-between mb-1">
            <span className="text-subtle text-sm uppercase font-semibold">
              {m.admin_rooms_tab()}
            </span>
            {!venueArchived && (
              <AdminAddButton variant="outline" onClick={() => openAddRoom(venue.id)}>
                {m.admin_room_add()}
              </AdminAddButton>
            )}
          </div>
          {venueRooms.length === 0 ? (
            <AdminEmptyState>{m.admin_room_no_rooms()}</AdminEmptyState>
          ) : (
            <PresentationList flush className="mb-4">
              {venueRooms.map((room) => (
                <PresentationListItem
                  key={room.id}
                  id={auditRecordId("room", room.id)}
                  tabIndex={-1}
                  ref={focusAuditRecord}
                  className={cn(
                    "flex justify-between items-center gap-2 py-1 px-0",
                    isArchived(room) && "opacity-50",
                  )}
                >
                  <span className="flex items-center gap-2">
                    <span
                      aria-hidden="true"
                      className="inline-block size-2.5 rounded-full shrink-0"

                      /* oxlint-disable shadcn/no-inline-styles -- Dynamic floor-plan geometry, interaction state and saved room colors. */
                      style={{ background: safeRoomColor(room.color) }}
                      /* oxlint-enable shadcn/no-inline-styles */
                    />
                    {room.name}
                    {!room.dimensions_placeholder && (
                      <small className="text-subtle">
                        {m.admin_room_dimensions_summary({
                          width: number.format(room.width_m),
                          length: number.format(room.length_m),
                        })}
                      </small>
                    )}
                    {room.dimensions_placeholder && (
                      <span
                        role="img"
                        aria-label={m.admin_room_dimensions_placeholder_badge()}
                        title={m.admin_room_dimensions_placeholder_hint()}
                      >
                        <Icon icon={TriangleAlertIcon} className="text-xs text-warning" />
                      </span>
                    )}
                  </span>
                  {!venueArchived && (
                    <RowActions
                      className="shrink-0"
                      destructive={
                        usage.roomIdsWithLayouts.has(room.id) ? undefined : (
                          <RowActionButton
                            destructive
                            icon={TrashIcon}
                            label={m.admin_delete_item({ name: room.name })}
                            onClick={() => setConfirmDeleteRoomId(room.id)}
                          />
                        )
                      }
                    >
                      {isOffered(room) && (
                        <RowActionButton
                          icon={PencilIcon}
                          label={m.admin_edit_item({ name: room.name })}
                          onClick={() => openEditRoom(room)}
                        />
                      )}
                      <ArchiveRestoreButton
                        archived={isArchived(room)}
                        name={room.name}
                        onArchive={() => handleArchiveRoom(room.id)}
                        onRestore={() => handleRestoreRoom(room.id)}
                      />
                    </RowActions>
                  )}
                </PresentationListItem>
              ))}
            </PresentationList>
          )}

          <div className="flex items-center justify-between mb-1">
            <span className="text-subtle text-sm uppercase font-semibold">
              {m.admin_table_types_tab()}
            </span>
            {!venueArchived && (
              <AdminAddButton variant="outline" onClick={() => openAddTableType(venue.id)}>
                {m.admin_add_table_type()}
              </AdminAddButton>
            )}
          </div>
          {venueTableTypes.length === 0 ? (
            <AdminEmptyState>{m.admin_no_table_types()}</AdminEmptyState>
          ) : (
            <PresentationList flush className="mb-0">
              {venueTableTypes.map((tt) => (
                <PresentationListItem
                  key={tt.id}
                  id={auditRecordId("table_type", tt.id)}
                  tabIndex={-1}
                  ref={focusAuditRecord}
                  className={cn(
                    "flex justify-between items-center gap-2 py-1 px-0",
                    isArchived(tt) && "opacity-50",
                  )}
                >
                  <span className="flex items-center gap-2">
                    <Icon icon={tt.shape === "round" ? CircleIcon : SquareIcon} />
                    <span>
                      {tt.name}
                      <small className="block text-subtle">
                        {tt.shape === "round"
                          ? m.admin_table_shape_round()
                          : m.admin_table_shape_rectangle()}
                        {" · "}
                        {tt.height_type === "high"
                          ? m.admin_table_height_type_high()
                          : m.admin_table_height_type_low()}
                        {" · "}
                        {tt.capacity === 1
                          ? m.admin_table_type_seat()
                          : m.admin_table_type_seats({ count: tt.capacity })}
                      </small>
                    </span>
                  </span>
                  {!venueArchived && (
                    <RowActions
                      className="shrink-0"
                      destructive={
                        usage.tableTypeIdsInUse.has(tt.id) ? undefined : (
                          <RowActionButton
                            destructive
                            icon={TrashIcon}
                            label={m.admin_delete_item({ name: tt.name })}
                            onClick={() => setConfirmDeleteTableTypeId(tt.id)}
                          />
                        )
                      }
                    >
                      {isOffered(tt) && (
                        <RowActionButton
                          icon={PencilIcon}
                          label={m.admin_edit_item({ name: tt.name })}
                          onClick={() => openEditTableType(tt)}
                        />
                      )}
                      <ArchiveRestoreButton
                        archived={isArchived(tt)}
                        name={tt.name}
                        onArchive={() => handleArchiveTableType(tt.id)}
                        onRestore={() => handleRestoreTableType(tt.id)}
                      />
                    </RowActions>
                  )}
                </PresentationListItem>
              ))}
            </PresentationList>
          )}
        </CardContent>
      )}
    </Card>
  );
}
