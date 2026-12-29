import {
  listStampCardTypes,
  archiveStampCardType,
  createStampCardType,
  restoreStampCardType,
  updateStampCardType,
} from "@/api-client/stamp-cards";
import { getSettings, updateSettings } from "@/api-client/settings";
import { adminTransport } from "@/lib/api/adminApi";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { m } from "@/paraglide/messages";
import {
  stampKeys,
  stampTypeName,
  stampTypeNameText,
  type StampCardType,
  type StampCardTypeWrite,
} from "@/lib/editions/stampCards";
import { apiErrorMessage } from "@/lib/api/apiErrors";
import { queryKeys } from "@/lib/query/queryKeys";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import {
  AdminField,
  AdminLabel,
  AdminInput,
  AdminSelect,
  AdminOption,
} from "@/components/admin/AdminFields";
import AdminEditorDialog from "@/components/admin/AdminEditorDialog";
import {
  AdminAddButton,
  ArchiveRestoreButton,
  RowActionButton,
  RowActions,
} from "@/components/admin/RowActions";
import { ShowArchivedToggle } from "@/components/admin/ShowArchivedToggle";
import { isArchived, partitionArchived } from "@/lib/archive";
import { PencilIcon } from "lucide-react";

const empty: StampCardTypeWrite = {
  name_nl: "",
  name_fr: null,
  name_en: null,
  reward_label_nl: "",
  reward_label_fr: null,
  reward_label_en: null,
  box_count: 10,
};

function TypeEditor({
  value,

  onClose,
}: {
  value: StampCardType | null;

  onClose: () => void;
}) {
  const client = useQueryClient();
  const baseline = value ?? empty;
  const [draft, setDraft] = useState<StampCardTypeWrite>({ ...baseline });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const {
        name_nl,
        name_fr,
        name_en,
        reward_label_nl,
        reward_label_fr,
        reward_label_en,
        box_count,
      } = draft;
      const body = {
        name_nl,
        name_fr,
        name_en,
        reward_label_nl,
        reward_label_fr,
        reward_label_en,
        box_count,
      };
      const options = { request: adminTransport(m.stamp_error()) };
      await (value
        ? updateStampCardType(value.id, body, options)
        : createStampCardType(body, options));
      await client.invalidateQueries({ queryKey: stampKeys.types });
      onClose();
    } catch (err) {
      setError(apiErrorMessage(err, m.stamp_error()));
    } finally {
      setBusy(false);
    }
  }
  return (
    <AdminEditorDialog
      title={value ? m.stamp_edit_type() : m.stamp_add_type()}
      busy={busy}
      dirty={JSON.stringify(draft) !== JSON.stringify(baseline)}
      onClose={onClose}
      footer={
        <Button type="submit" form="stamp-type-form" disabled={busy}>
          {m.admin_save()}
        </Button>
      }
    >
      <form
        id="stamp-type-form"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
        className="flex flex-col gap-4"
      >
        {error && <Alert variant="danger">{error}</Alert>}
        {(["nl", "fr", "en"] as const).map((locale) => (
          <div className="grid gap-4 md:grid-cols-2" key={locale}>
            <AdminField>
              <AdminLabel>{m.stamp_name({ locale })}</AdminLabel>
              <AdminInput
                required={locale === "nl"}
                maxLength={200}
                value={draft[`name_${locale}`] ?? ""}
                disabled={busy}
                onChange={(event) =>
                  setDraft({ ...draft, [`name_${locale}`]: event.target.value || null })
                }
              />
            </AdminField>
            <AdminField>
              <AdminLabel>{m.stamp_reward_label({ locale })}</AdminLabel>
              <AdminInput
                required={locale === "nl"}
                maxLength={200}
                value={draft[`reward_label_${locale}`] ?? ""}
                disabled={busy}
                onChange={(event) =>
                  setDraft({ ...draft, [`reward_label_${locale}`]: event.target.value || null })
                }
              />
            </AdminField>
          </div>
        ))}
        <AdminField>
          <AdminLabel>{m.stamp_boxes()}</AdminLabel>
          <AdminInput
            type="number"
            min={1}
            max={1000000}
            step={1}
            required
            value={draft.box_count}
            disabled={busy}
            onChange={(event) => setDraft({ ...draft, box_count: Number(event.target.value) })}
          />
        </AdminField>
        <p className="text-sm text-subtle">{m.stamp_snapshot_note()}</p>
      </form>
    </AdminEditorDialog>
  );
}

export default function StampCardTypes() {
  const client = useQueryClient();
  const types = useQuery({
    queryKey: stampKeys.types,
    queryFn: ({ signal }) =>
      listStampCardTypes({ request: adminTransport(m.stamp_error()), signal }),
  });
  const settings = useQuery({
    queryKey: queryKeys.admin.settings,
    queryFn: ({ signal }) => getSettings({ request: adminTransport(m.stamp_error()), signal }),
  });
  const [editing, setEditing] = useState<StampCardType | null | undefined>(undefined);
  const [archivedShown, setArchivedShown] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function selectType(id: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await updateSettings(
        { stamp_card_type_id: id || null },
        { request: adminTransport(m.stamp_error()) },
      );
      await client.invalidateQueries({ queryKey: queryKeys.admin.settings });
    } catch (err) {
      setError(apiErrorMessage(err, m.stamp_error()));
    } finally {
      setBusy(false);
    }
  }
  // Archive and restore are convergent: repeating one changes nothing (docs/retry-safety.md).
  async function setArchived(type: StampCardType, archived: boolean) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await (archived ? archiveStampCardType : restoreStampCardType)(type.id, {
        request: adminTransport(m.stamp_error()),
      });
      await client.invalidateQueries({ queryKey: stampKeys.types });
    } catch (err) {
      setError(apiErrorMessage(err, archived ? m.stamp_error_archive() : m.stamp_error_restore()));
    } finally {
      setBusy(false);
    }
  }
  const { offered, archived } = partitionArchived(types.data ?? []);
  const listed = archivedShown ? [...offered, ...archived] : offered;
  return (
    <Card tone="secondary" className="mt-4">
      <CardHeader>{m.stamp_types()}</CardHeader>
      <CardContent className="flex flex-col gap-4">
        {(types.isPending || settings.isPending) && <p role="status">{m.admin_loading()}</p>}
        {(error || types.isError || settings.isError) && (
          <Alert variant="danger">
            {error || apiErrorMessage(types.error ?? settings.error, m.stamp_error())}
            <Button
              variant="outline"
              onClick={() => {
                void types.refetch();
                void settings.refetch();
              }}
            >
              {m.admin_retry()}
            </Button>
          </Alert>
        )}
        {types.data && settings.data && (
          <>
            <AdminField>
              <AdminLabel>{m.stamp_default_type()}</AdminLabel>
              <AdminSelect
                value={settings.data.stamp_card_type_id ?? ""}
                disabled={busy}
                onValueChange={(id) => void selectType(id)}
              >
                <AdminOption value="">{m.stamp_no_default()}</AdminOption>
                {types.data.map((type) => (
                  <AdminOption key={type.id} value={type.id} disabled={isArchived(type)}>
                    {stampTypeName(type)}
                    {isArchived(type) ? ` (${m.admin_archived_badge()})` : ""}
                  </AdminOption>
                ))}
              </AdminSelect>
            </AdminField>
            {settings.data.stamp_card_type_id &&
              (() => {
                const selected = types.data.find(
                  (type) => type.id === settings.data?.stamp_card_type_id,
                );
                return selected !== undefined && isArchived(selected);
              })() && <Alert variant="warning">{m.stamp_default_archived()}</Alert>}
            {listed.map((type) => (
              <div key={type.id} className="flex flex-wrap items-center gap-2">
                <span>
                  <span lang={stampTypeNameText(type).lang}>{stampTypeNameText(type).text}</span> (
                  {type.box_count})
                </span>
                {isArchived(type) && <Badge variant="secondary">{m.admin_archived_badge()}</Badge>}
                <RowActions>
                  {!isArchived(type) && (
                    <RowActionButton
                      icon={PencilIcon}
                      label={`${m.stamp_edit_type()}: ${stampTypeName(type)}`}
                      onClick={() => setEditing(type)}
                    />
                  )}
                  <ArchiveRestoreButton
                    archived={isArchived(type)}
                    name={stampTypeName(type)}
                    disabled={busy}
                    onArchive={() => void setArchived(type, true)}
                    onRestore={() => void setArchived(type, false)}
                  />
                </RowActions>
              </div>
            ))}
            <ShowArchivedToggle
              count={archived.length}
              shown={archivedShown}
              onShownChange={setArchivedShown}
              className="self-start text-subtle px-0"
            />
          </>
        )}
        <AdminAddButton size="default" onClick={() => setEditing(null)}>
          {m.stamp_add_type()}
        </AdminAddButton>
        {editing !== undefined && (
          <TypeEditor
            value={editing}

            onClose={() => setEditing(undefined)}
          />
        )}
      </CardContent>
    </Card>
  );
}
