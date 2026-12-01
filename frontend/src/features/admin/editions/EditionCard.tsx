import { formatDate, formatDateRange, formatTime } from "@/lib/format/dateUtils";
import {
  auditRecordId,
  focusAuditRecord,
  isAuditRecordTarget,
} from "@/features/admin/shared/auditRecordLink";
import { AdminEmptyState } from "@/components/admin/AdminEmptyState";
import {
  AdminAddButton,
  PublishUnpublishButton,
  RowActionButton,
  RowActions,
} from "@/components/admin/RowActions";
import ConfirmModal from "@/components/ConfirmModal";
import { editionDisplayName } from "@/lib/editions/editionName";
import {
  ChevronDownIcon,
  ChevronRightIcon,
  CoffeeIcon,
  MapPinIcon,
  PencilIcon,
  ShoppingBasketIcon,
  TrashIcon,
  TriangleAlertIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Icon } from "@/components/Icon";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { PresentationList, PresentationListItem } from "@/components/ui/presentation-list";
import { Spinner } from "@/components/ui/spinner";
import { getLocale } from "@/paraglide/runtime";
import { cn } from "@/lib/utils";
import { m } from "@/paraglide/messages";
import { apiErrorMessage } from "@/lib/api/apiErrors";
import { deleteEditionById, setEditionPublished } from "@/lib/api/editionsApi";
import {
  deleteEditionEvent,
  fetchEditionEvents,
  saveEditionEvent,
  setEventPublished,
} from "@/lib/api/eventsApi";
import { categoryLabel, useEventCategories } from "@/hooks/useCategories";
import { queryKeys } from "@/lib/query/queryKeys";
import EditionArtwork from "./EditionArtwork";
import EditionModal from "./EditionModal";
import EditionPollModal from "./EditionPollModal";
import EventModal from "./EventModal";
import EventProductsModal from "./EventProductsModal";
import type { Edition } from "@/api-types";
import type { Organization, Venue } from "@/api-types";
import type { Event } from "@/api-types";
import type { EventFormData } from "@/types/event";

interface EditionCardProps {
  edition: Edition;
  venues: Venue[];
  organizations: Organization[];
  organizationsPending?: boolean;
  onDeleted: (id: string) => void;
  onUpdated: (edition: Edition) => void;
  onEventMutation?: () => void;
}

function editionTypeBadge(type: Edition["edition_type"]): { label: string; bg: BadgeVariant } {
  switch (type) {
    case "bourse":
      return { label: m.admin_edition_type_bourse(), bg: "info" };
    case "capsule_exchange":
      return { label: m.admin_edition_type_capsule_exchange(), bg: "primary" };
    default:
      return { label: m.admin_edition_type_festival(), bg: "warning" };
  }
}

export default function EditionCard({
  edition,
  venues,
  organizations,
  organizationsPending,
  onDeleted,
  onUpdated,
  onEventMutation,
}: EditionCardProps) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(() =>
    edition.events?.some((event) => isAuditRecordTarget("event", event.id)),
  );
  const [saveError, setSaveError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [editionModalOpen, setEditionModalOpen] = useState(false);
  const [eventModalOpen, setEventModalOpen] = useState(false);
  const [editingEvent, setEditingEvent] = useState<Event | null>(null);
  const [productsModalOpen, setProductsModalOpen] = useState(false);
  const [productsEvent, setProductsEvent] = useState<Event | null>(null);
  const [pollOptionsModalOpen, setPollOptionsModalOpen] = useState(false);
  const editionEventsQueryKey = queryKeys.admin.editionEvents(edition.id);
  const { data: categories } = useEventCategories();

  const eventsQuery = useQuery({
    queryKey: editionEventsQueryKey,
    queryFn: () => fetchEditionEvents(edition.id),
    staleTime: Infinity,
    retry: false,
    enabled: open,
  });

  const deleteEditionMutation = useMutation({
    mutationFn: () => deleteEditionById(edition.id),
    retry: false,
  });
  const publishMutation = useMutation({
    mutationFn: (published: boolean) => setEditionPublished(edition.id, published),
    retry: false,
  });
  const saveEventMutation = useMutation({
    mutationFn: ({
      formData,
      editingEventId,
    }: {
      formData: EventFormData;
      editingEventId?: string;
    }) => saveEditionEvent({ editionId: edition.id, editingEventId, formData }),
    retry: false,
  });
  const publishEventMutation = useMutation({
    mutationFn: ({ eventId, published }: { eventId: string; published: boolean }) =>
      setEventPublished(eventId, published),
    retry: false,
  });
  const deleteEventMutation = useMutation({
    mutationFn: (eventId: string) => deleteEditionEvent(eventId),
    retry: false,
  });

  const sortedEvents = useMemo(
    () =>
      [...(eventsQuery.data ?? edition.events ?? [])].sort((a, b) =>
        `${a.date} ${a.start_time}`.localeCompare(`${b.date} ${b.start_time}`),
      ),
    [eventsQuery.data, edition.events],
  );
  const dates = edition.dates.length > 0 ? edition.dates : sortedEvents.map((event) => event.date);
  const locale = getLocale();
  const typeDisplay = editionTypeBadge(edition.edition_type);
  const displayName = editionDisplayName(edition);

  function openAddEvent() {
    setEditingEvent(null);
    setEventModalOpen(true);
  }

  function openEditEvent(event: Event) {
    setEditingEvent(event);
    setEventModalOpen(true);
  }

  function openProducts(event: Event) {
    setProductsEvent(event);
    setProductsModalOpen(true);
  }

  async function handleEventSaved(formData: EventFormData) {
    setSaveError("");
    try {
      await saveEventMutation.mutateAsync({ formData, editingEventId: editingEvent?.id });
      queryClient.invalidateQueries({ queryKey: editionEventsQueryKey });
      setEventModalOpen(false);
      await onEventMutation?.();
    } catch (error) {
      setSaveError(apiErrorMessage(error, m.admin_content_error_save()));
    }
  }

  async function handleRemoveEvent(eventId: string) {
    setSaveError("");
    try {
      await deleteEventMutation.mutateAsync(eventId);
      queryClient.invalidateQueries({ queryKey: editionEventsQueryKey });
      await onEventMutation?.();
    } catch (error) {
      setSaveError(apiErrorMessage(error, m.admin_content_error_save()));
    }
  }

  async function handleSetEventPublished(eventId: string, published: boolean) {
    setSaveError("");
    try {
      await publishEventMutation.mutateAsync({ eventId, published });
      queryClient.invalidateQueries({ queryKey: editionEventsQueryKey });
      await onEventMutation?.();
    } catch (error) {
      setSaveError(apiErrorMessage(error, m.admin_content_error_save()));
    }
  }

  async function handleSetPublished(published: boolean) {
    setSaveError("");
    try {
      onUpdated(await publishMutation.mutateAsync(published));
    } catch (error) {
      setSaveError(apiErrorMessage(error, m.admin_content_error_save()));
    }
  }

  async function handleDelete() {
    await deleteEditionMutation.mutateAsync();
    onDeleted(edition.id);
  }

  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <Card
        tone="secondary"
        className="mb-2"
        id={auditRecordId("edition", edition.id)}
        tabIndex={-1}
        ref={focusAuditRecord}
      >
        <CardHeader className="flex justify-between items-center gap-2 flex-wrap py-2">
          <CollapsibleTrigger
            render={
              <Button
                variant="link"
                className="text-highlight no-underline p-0 text-left font-semibold"
              />
            }
          >
            <Icon icon={open ? ChevronDownIcon : ChevronRightIcon} />
            {displayName}
          </CollapsibleTrigger>
          <span className="flex items-center gap-2 flex-wrap">
            <Badge variant={typeDisplay.bg}>{typeDisplay.label}</Badge>
            {dates.length > 0 ? (
              <span className="text-subtle text-sm">
                {formatDateRange([...new Set(dates)], locale)}
              </span>
            ) : (
              <span className="text-subtle text-sm">
                {m.admin_edition_dates_defined_by_events()}
              </span>
            )}
          </span>
          <Badge variant={edition.is_current ? "success" : "secondary"}>
            {edition.is_current
              ? m.admin_content_edition_current()
              : m.admin_content_edition_not_current()}
          </Badge>
          {!edition.is_current && !edition.published && (
            <Badge variant="secondary">{m.admin_content_unpublished_badge()}</Badge>
          )}
          <Badge variant="secondary">
            {m.admin_edition_events({ count: sortedEvents.length })}
          </Badge>
          {(edition.producers?.length ?? 0) > 0 && (
            <Badge variant="secondary">
              {m.admin_edition_producers({ count: edition.producers!.length })}
            </Badge>
          )}
          {(edition.sponsors?.length ?? 0) > 0 && (
            <Badge variant="secondary">
              {m.admin_edition_sponsors({ count: edition.sponsors!.length })}
            </Badge>
          )}
          {eventsQuery.isFetching && (
            <Spinner label={m.admin_loading_events()} size="sm" variant="warning" />
          )}
          {saveError && (
            <span className="text-destructive text-sm">
              <Icon icon={TriangleAlertIcon} className="me-1" />
              {saveError}
            </span>
          )}
          <RowActions
            destructive={
              <RowActionButton
                destructive
                icon={TrashIcon}
                label={m.admin_delete_item({ name: displayName })}
                onClick={() => setConfirmDelete(true)}
              />
            }
          >
            <RowActionButton
              icon={CoffeeIcon}
              label={m.admin_poll_modal_title({ edition: displayName })}
              onClick={() => setPollOptionsModalOpen(true)}
            />
            <RowActionButton
              icon={PencilIcon}
              label={m.admin_edit_item({ name: displayName })}
              onClick={() => setEditionModalOpen(true)}
            />
            {/* Offered on every edition, so one published in advance (it goes public once it has
                ended and is no longer current) can always be seen and undone. */}
            <PublishUnpublishButton
              published={edition.published}
              name={displayName}
              disabled={publishMutation.isPending}
              onPublish={() => handleSetPublished(true)}
              onUnpublish={() => handleSetPublished(false)}
            />
          </RowActions>
        </CardHeader>

        <CollapsibleContent render={<CardContent className="pt-2 pb-2" />}>
          {(() => {
            const venue = venues.find((value) => value.id === edition.venue.id);
            if (!venue) return null;
            return (
              <p className="text-subtle text-sm mb-2">
                <Icon icon={MapPinIcon} className="me-1" />
                {[venue.name, venue.address, venue.city, venue.country].filter(Boolean).join(", ")}
                {venue.archived_at !== null && (
                  <Badge variant="secondary" className="ms-2 text-micro">
                    {m.admin_archived_badge()}
                  </Badge>
                )}
              </p>
            );
          })()}

          {(
            [
              [m.admin_edition_lineup_producers(), edition.producers ?? []],
              [m.admin_edition_lineup_sponsors(), edition.sponsors ?? []],
              [m.admin_edition_lineup_vendors(), edition.vendors ?? []],
              [
                m.admin_edition_co_organizer_label(),
                edition.co_organizer ? [edition.co_organizer] : [],
              ],
            ] as const
          ).map(([label, items]) =>
            items.length > 0 ? (
              <p key={label} className="mb-1 text-sm">
                <span className="font-medium">{label}</span>
                {" · "}
                {new Intl.ListFormat(getLocale()).format(items.map((item) => item.name))}
              </p>
            ) : null,
          )}

          <div className="flex justify-between items-center mb-1">
            <h6 className="text-highlight mb-0 text-sm">{m.admin_content_edition_schedule()}</h6>
            <AdminAddButton variant="outline" onClick={openAddEvent}>
              {m.admin_content_edition_add_event()}
            </AdminAddButton>
          </div>

          {eventsQuery.isPending ? (
            <div className="text-subtle text-sm py-2">
              <Spinner size="sm" className="me-2" />
              {m.admin_loading_events()}
            </div>
          ) : sortedEvents.length === 0 ? (
            <AdminEmptyState>{m.admin_content_edition_no_events()}</AdminEmptyState>
          ) : (
            <PresentationList flush className="mb-1">
              {sortedEvents.map((event) => (
                <PresentationListItem
                  key={event.id}
                  id={auditRecordId("event", event.id)}
                  tabIndex={-1}
                  ref={focusAuditRecord}
                  className={cn(
                    "flex justify-between items-center gap-2 py-1 px-0",
                    !event.published && "opacity-50",
                  )}
                >
                  <span className="flex items-center gap-2 flex-wrap">
                    <Badge variant="secondary" className="text-micro">
                      {formatDate(event.date, locale)}
                    </Badge>
                    <span className="text-subtle text-sm">
                      {formatTime(event.start_time, locale)}
                      {event.end_time ? `–${formatTime(event.end_time, locale)}` : ""}
                    </span>
                    <span>{event.title}</span>
                    {!event.published && (
                      <Badge variant="secondary" className="text-micro">
                        {m.admin_content_unpublished_badge()}
                      </Badge>
                    )}
                    <Badge variant="info" className="capitalize text-micro">
                      {categoryLabel(categories, event.category) ?? m.admin_edition_uncategorised()}
                    </Badge>
                    {event.registration_required && (
                      <Badge variant="warning" className="text-micro">
                        {m.schedule_registration()}
                      </Badge>
                    )}
                  </span>
                  <span className="flex gap-1 shrink-0">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => openProducts(event)}
                      aria-label={`${m.admin_content_edition_manage_products()} ${event.title}`}
                      title={m.admin_content_edition_manage_products()}
                    >
                      <Icon icon={ShoppingBasketIcon} />
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => openEditEvent(event)}
                      aria-label={m.admin_edit_event({ title: event.title })}
                    >
                      <Icon icon={PencilIcon} />
                    </Button>
                    <PublishUnpublishButton
                      published={event.published}
                      name={event.title}
                      disabled={publishEventMutation.isPending}
                      onPublish={() => handleSetEventPublished(event.id, true)}
                      onUnpublish={() => handleSetEventPublished(event.id, false)}
                    />
                    <Button
                      size="sm"
                      variant="outline-danger"
                      onClick={() => handleRemoveEvent(event.id)}
                      aria-label={m.admin_delete_event({ title: event.title })}
                    >
                      <Icon icon={TrashIcon} />
                    </Button>
                  </span>
                </PresentationListItem>
              ))}
            </PresentationList>
          )}

          {/* After the schedule: events are what organisers edit most, artwork rarely. */}
          <EditionArtwork edition={edition} onUpdated={onUpdated} />
        </CollapsibleContent>

        <EditionModal
          show={editionModalOpen}
          initial={edition}
          venues={venues}
          organizations={organizations}
          organizationsPending={organizationsPending}
          onSaved={(updated) => {
            onUpdated(updated);
            setEditionModalOpen(false);
          }}
          onHide={() => setEditionModalOpen(false)}
        />
        <EventModal
          show={eventModalOpen}
          edition={edition}
          initial={editingEvent}

          saving={saveEventMutation.isPending}
          onSave={handleEventSaved}
          onHide={() => setEventModalOpen(false)}
        />
        <EventProductsModal
          show={productsModalOpen}
          event={productsEvent}

          onHide={() => setProductsModalOpen(false)}
          onProductsChanged={() =>
            queryClient.invalidateQueries({ queryKey: editionEventsQueryKey })
          }
        />
        <EditionPollModal
          show={pollOptionsModalOpen}
          edition={edition}

          onHide={() => setPollOptionsModalOpen(false)}
        />
      </Card>
      {confirmDelete && (
        <ConfirmModal
          admin
          show
          title={m.admin_edition_delete_title()}
          body={m.admin_edition_delete_confirm({ name: displayName })}
          confirmLabel={m.admin_delete()}
          errorFallback={m.admin_edition_delete_failed()}
          onConfirm={handleDelete}
          onHide={() => setConfirmDelete(false)}
        />
      )}
    </Collapsible>
  );
}
