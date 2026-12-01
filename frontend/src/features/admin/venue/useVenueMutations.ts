import { useMutation } from "@tanstack/react-query";
import type {
  AreaOut,
  AreaUpdate,
  LayoutOut,
  RoomOut,
  RoomUpdate,
  TableTypeCreate,
  TableTypeOut,
  TableTypeUpdate,
  VenueOut,
  VenueUpdate,
} from "@/api-types";
import { fetchJsonOrThrow, fetchVoidOrThrow } from "@/lib/api/adminApi";
import {
  refetchAdminTables,
  type AdminTablesCollection,
} from "@/lib/collections/adminTablesCollection";
import {
  captureAdminVenueFence,
  refetchAdminVenueCollections,
  type AdminVenueCollectionName,
  type AdminVenueCollections,
} from "./adminVenueCollections";
import { saveLayoutRevision, restoreLayoutRevision } from "@/lib/api/adminFetch";
import { m } from "@/paraglide/messages";

interface UseVenueMutationsOptions {
  tablesCollection: AdminTablesCollection;
  venueCollections: AdminVenueCollections;
}

export function useVenueMutations({
  tablesCollection,
  venueCollections,
}: UseVenueMutationsOptions) {
  // Every write refetches the collections it touched once it settles (the
  // implicit refetch after a write is deprecated). The fence is taken when the
  // request starts, so a write that settles after sign-out or a collection
  // swap does not refetch into the next session. A table-type capacity change
  // reaches the tables, so `alsoTables` refetches that collection too.
  const refetchAfter = <TVariables>(
    names: readonly AdminVenueCollectionName[],
    alsoTables: boolean | ((variables: TVariables) => boolean) = false,
  ) => ({
    onMutate: () => captureAdminVenueFence(),
    onSettled: (
      _data: unknown,
      _error: unknown,
      variables: TVariables,
      isCurrent: (() => boolean) | undefined,
    ) => {
      const stillCurrent = isCurrent ?? (() => true);
      const refetchTables = typeof alsoTables === "function" ? alsoTables(variables) : alsoTables;
      void Promise.all([
        refetchAdminVenueCollections(venueCollections, names, stillCurrent),
        refetchTables && stillCurrent() ? refetchAdminTables(tablesCollection) : undefined,
      ]);
    },
  });

  const createVenueMutation = useMutation({
    mutationFn: ({
      name,
      address,
      city,
      postalCode,
      country,
      lat,
      lng,
    }: {
      name: string;
      address: string;
      city: string;
      postalCode: string;
      country: string;
      lat: number | null;
      lng: number | null;
    }) =>
      fetchJsonOrThrow<VenueOut>(
        "/api/venues",
        {
          method: "POST",

          body: JSON.stringify({ name, address, city, postal_code: postalCode, country, lat, lng }),
        },
        m.admin_error_add_venue(),
      ),
    ...refetchAfter(["venues"]),
    retry: false,
  });

  const updateVenueMutation = useMutation({
    mutationFn: ({ venueId, ...data }: { venueId: string } & VenueUpdate) =>
      fetchJsonOrThrow<VenueOut>(
        `/api/venues/${venueId}`,
        {
          method: "PUT",

          body: JSON.stringify(data),
        },
        m.admin_content_error_save(),
      ),
    ...refetchAfter(["venues"]),
    retry: false,
  });

  // Archive and restore are their own convergent operations: repeating one changes nothing
  // (docs/retry-safety.md), but nothing here retries a write.
  const setVenueArchivedMutation = useMutation({
    mutationFn: ({ venueId, archived }: { venueId: string; archived: boolean }) =>
      fetchJsonOrThrow<VenueOut>(
        `/api/venues/${venueId}/${archived ? "archive" : "restore"}`,
        { method: "POST" },
        archived ? m.admin_error_archive_venue() : m.admin_error_restore_venue(),
      ),
    ...refetchAfter(["venues"]),
    retry: false,
  });

  const deleteVenueMutation = useMutation({
    mutationFn: (venueId: string) =>
      fetchVoidOrThrow(
        `/api/venues/${venueId}`,
        { method: "DELETE" },
        m.admin_error_delete_venue(),
      ),
    ...refetchAfter(["venues", "rooms", "layouts", "areas"], true),
    retry: false,
  });

  const createRoomMutation = useMutation({
    mutationFn: ({
      venueId,
      name,
      widthM,
      lengthM,
      color,
    }: {
      venueId: string;
      name: string;
      widthM: number;
      lengthM: number;
      color: string;
    }) =>
      fetchJsonOrThrow<RoomOut>(
        "/api/rooms",
        {
          method: "POST",

          body: JSON.stringify({
            venue_id: venueId,
            name,
            width_m: widthM,
            length_m: lengthM,
            color,
          }),
        },
        m.admin_error_add_room(),
      ),
    ...refetchAfter(["rooms"]),
    retry: false,
  });

  const updateRoomMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: RoomUpdate }) =>
      fetchJsonOrThrow<RoomOut>(
        `/api/rooms/${id}`,
        {
          method: "PUT",

          body: JSON.stringify({
            ...(data.venue_id !== undefined && { venue_id: data.venue_id }),
            ...(data.name !== undefined && { name: data.name }),
            ...(data.width_m !== undefined && { width_m: data.width_m }),
            ...(data.length_m !== undefined && { length_m: data.length_m }),
            ...(data.color !== undefined && { color: data.color }),
          }),
        },
        m.admin_error_update_room(),
      ),
    ...refetchAfter(["rooms"]),
    retry: false,
  });

  const setRoomArchivedMutation = useMutation({
    mutationFn: ({ id, archived }: { id: string; archived: boolean }) =>
      fetchJsonOrThrow<RoomOut>(
        `/api/rooms/${id}/${archived ? "archive" : "restore"}`,
        { method: "POST" },
        archived ? m.admin_error_archive_room() : m.admin_error_restore_room(),
      ),
    ...refetchAfter(["rooms"]),
    retry: false,
  });

  const deleteRoomMutation = useMutation({
    mutationFn: (roomId: string) =>
      fetchVoidOrThrow(`/api/rooms/${roomId}`, { method: "DELETE" }, m.admin_error_delete_room()),
    ...refetchAfter(["rooms"]),
    retry: false,
  });

  const createLayoutMutation = useMutation({
    mutationFn: ({ roomId, eventId, label }: { roomId: string; eventId: string; label?: string }) =>
      fetchJsonOrThrow<LayoutOut>(
        "/api/layouts",
        {
          method: "POST",

          body: JSON.stringify({
            room_id: roomId,
            event_id: eventId,
            ...(label?.trim() ? { label: label.trim() } : {}),
          }),
        },
        m.admin_error_add_layout(),
      ),
    ...refetchAfter(["layouts"]),
    retry: false,
  });

  const deleteLayoutMutation = useMutation({
    mutationFn: (layoutId: string) =>
      fetchVoidOrThrow(
        `/api/layouts/${layoutId}`,
        { method: "DELETE" },
        m.admin_error_delete_layout(),
      ),
    ...refetchAfter(["layouts", "areas"], true),
    retry: false,
  });

  // Layout revisions (#1021): save is geometry-only and doesn't touch the
  // live tables/areas, so it needs no invalidation. Restore does —
  // it applies the snapshot back onto the layout's tables/areas.
  const saveLayoutRevisionMutation = useMutation({
    mutationFn: ({
      layoutId,
      label,
      changeNote,
    }: {
      layoutId: string;
      label: string;
      changeNote?: string;
    }) => saveLayoutRevision(layoutId, label, changeNote),
    retry: false,
  });

  const restoreLayoutRevisionMutation = useMutation({
    mutationFn: ({
      layoutId,
      revisionNumber,
      resolveAllocations,
    }: {
      layoutId: string;
      revisionNumber: number;
      resolveAllocations?: boolean;
    }) => restoreLayoutRevision(layoutId, revisionNumber, resolveAllocations),
    ...refetchAfter(["layouts", "areas"], true),
    retry: false,
  });

  const createAreaMutation = useMutation({
    mutationFn: ({
      label,
      icon,
      layoutId,
      widthM,
      lengthM,
      organizationId,
      x,
      y,
      rotation,
    }: {
      label: string;
      icon: string;
      layoutId: string;
      widthM: number;
      lengthM: number;
      organizationId?: number;
      x?: number;
      y?: number;
      rotation?: number;
    }) =>
      fetchJsonOrThrow<AreaOut>(
        "/api/areas",
        {
          method: "POST",

          body: JSON.stringify({
            label,
            icon,
            layout_id: layoutId,
            width_m: widthM,
            length_m: lengthM,
            x: x ?? 10,
            y: y ?? 10,
            rotation: rotation ?? 0,
            organization_id: organizationId ?? null,
          }),
        },
        m.admin_error_add_area(),
      ),
    ...refetchAfter(["areas"]),
    retry: false,
  });

  const assignAreaMutation = useMutation({
    mutationFn: ({ areaId, body }: { areaId: string; body: AreaUpdate }) =>
      fetchJsonOrThrow<AreaOut>(
        `/api/areas/${areaId}`,
        { method: "PUT", body: JSON.stringify(body) },
        m.admin_error_assign_area(),
      ),
    ...refetchAfter(["areas"]),
    retry: false,
  });

  const deleteAreaMutation = useMutation({
    mutationFn: (areaId: string) =>
      fetchVoidOrThrow(`/api/areas/${areaId}`, { method: "DELETE" }, m.admin_error_delete_area()),
    ...refetchAfter(["areas"]),
    retry: false,
  });

  const createTableTypeMutation = useMutation({
    mutationFn: (data: TableTypeCreate) =>
      fetchJsonOrThrow<TableTypeOut>(
        "/api/table-types",
        {
          method: "POST",

          body: JSON.stringify({
            name: data.name,
            venue_id: data.venue_id,
            shape: data.shape,
            width_m: data.width_m,
            length_m: data.length_m,
            height_type: data.height_type,
            capacity: data.capacity,
          }),
        },
        m.admin_error_add_table_type(),
      ),
    ...refetchAfter(["tableTypes"]),
    retry: false,
  });

  const updateTableTypeMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: TableTypeUpdate }) =>
      fetchJsonOrThrow<TableTypeOut>(
        `/api/table-types/${id}`,
        {
          method: "PUT",

          body: JSON.stringify({
            ...(data.name !== undefined && { name: data.name }),
            ...(data.venue_id !== undefined && { venue_id: data.venue_id }),
            ...(data.shape !== undefined && { shape: data.shape }),
            ...(data.width_m !== undefined && { width_m: data.width_m }),
            ...(data.length_m !== undefined && { length_m: data.length_m }),
            ...(data.height_type !== undefined && { height_type: data.height_type }),
            ...(data.capacity !== undefined && { capacity: data.capacity }),
          }),
        },
        m.admin_error_update_table_type(),
      ),
    // A capacity change reaches the capacity of the tables of that type.
    ...refetchAfter<{ id: string; data: TableTypeUpdate }>(
      ["tableTypes"],
      ({ data }) => data.capacity !== undefined,
    ),
    retry: false,
  });

  const setTableTypeArchivedMutation = useMutation({
    mutationFn: ({ id, archived }: { id: string; archived: boolean }) =>
      fetchJsonOrThrow<TableTypeOut>(
        `/api/table-types/${id}/${archived ? "archive" : "restore"}`,
        { method: "POST" },
        archived ? m.admin_error_archive_table_type() : m.admin_error_restore_table_type(),
      ),
    ...refetchAfter(["tableTypes"]),
    retry: false,
  });

  const deleteTableTypeMutation = useMutation({
    mutationFn: (typeId: string) =>
      fetchVoidOrThrow(
        `/api/table-types/${typeId}`,
        { method: "DELETE" },
        m.admin_error_delete_table_type(),
      ),
    ...refetchAfter(["tableTypes"]),
    retry: false,
  });

  return {
    createVenueMutation,
    updateVenueMutation,
    setVenueArchivedMutation,
    deleteVenueMutation,
    createRoomMutation,
    deleteRoomMutation,
    updateRoomMutation,
    setRoomArchivedMutation,
    createLayoutMutation,
    deleteLayoutMutation,
    saveLayoutRevisionMutation,
    restoreLayoutRevisionMutation,
    createAreaMutation,
    assignAreaMutation,
    deleteAreaMutation,
    createTableTypeMutation,
    updateTableTypeMutation,
    setTableTypeArchivedMutation,
    deleteTableTypeMutation,
  };
}
