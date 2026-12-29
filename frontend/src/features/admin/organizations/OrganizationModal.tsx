import type { TranslationRequest } from "@/api-types";
import { adminTransport } from "@/lib/api/adminApi";
import {
  getOrganizationTranslationCapabilities,
  suggestOrganizationTranslation,
} from "@/api-client/organizations";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import OrganizationTranslationSuggestion from "@/components/OrganizationTranslationSuggestion";
import OrganizationLogoUpload from "@/components/OrganizationLogoUpload";
import {
  ADMIN_CONTROL_CLASS,
  ADMIN_LABEL_CLASS,
  AdminField,
  AdminLabel,
  AdminInput,
  AdminTextarea,
  AdminError,
  AdminSelect,
  AdminOption,
} from "@/components/admin/AdminFields";
import { LoaderCircleIcon, SaveIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Icon } from "@/components/Icon";
import { useEffect, useLayoutEffect, useMemo, useState } from "react";
import { useForm, useSelector } from "@tanstack/react-form";
import { useQuery } from "@tanstack/react-query";

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogBody,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Combobox,
  ComboboxInput,
  ComboboxContent,
  ComboboxList,
  ComboboxItem,
  ComboboxEmpty,
} from "@/components/ui/combobox";
import { isDraftDirty, useDirtyDismiss, useEditorSession } from "@/hooks/useDirtyDismiss";
import { m } from "@/paraglide/messages";
import { queryKeys } from "@/lib/query/queryKeys";
import type { Organization, OrganizationCreate } from "@/api-types";
import { fetchAdminPersonOptions, type PersonOption } from "../shared/adminRegistrationApi";

interface OrganizationModalProps {
  show: boolean;
  initial: Organization | null; // null = new organisation
  saving?: boolean;
  /** The editable fields, and the id of the organisation being edited (null when creating). */
  onSave: (body: OrganizationCreate, id: number | null) => void;
  /** An uploaded logo changed the organisation on the server. */
  onLogoSaved: () => void;
  onHide: () => void;
}

function suggestTranslation(request: TranslationRequest, signal: AbortSignal) {
  return suggestOrganizationTranslation(request, {
    request: adminTransport(m.translation_error()),
    signal,
  });
}

function loadTranslationCapabilities(signal: AbortSignal) {
  return getOrganizationTranslationCapabilities({
    request: adminTransport(m.admin_api_request_failed()),
    signal,
  });
}

export default function OrganizationModal({
  show,
  initial,
  saving,
  onSave,
  onLogoSaved,
  onHide,
}: OrganizationModalProps) {
  const [descriptionError, setDescriptionError] = useState(false);
  const [personQuery, setPersonQuery] = useState("");
  const [debouncedPersonQuery, setDebouncedPersonQuery] = useState("");
  // The item as it was when the editor opened, so a background refresh neither
  // rewrites untouched fields nor moves the baseline for the discard prompt.
  const { record, sessionId } = useEditorSession(show, String(initial?.id ?? ""), initial);

  // Derived rather than a static template: `useForm` re-applies `defaultValues`
  // on every render, so a template that disagrees with what `form.reset(record)`
  // stored gets re-applied and blanks the form. See EventModal for the details.
  const defaultValues = useMemo(() => {
    const cp = record?.contact_person;
    return {
      name: record?.name ?? "",
      image: record?.image ?? "",
      website: record?.website ?? "",
      description_nl: record?.description_nl ?? "",
      description_fr: record?.description_fr ?? "",
      description_en: record?.description_en ?? "",
      type: record?.type ?? "vendor",
      contactOption: cp ?? null,
    };
  }, [record]);

  const form = useForm({
    defaultValues,
    onSubmit: ({ value }) => {
      const hasTranslatedDescription = Boolean(
        value.description_fr.trim() || value.description_en.trim(),
      );
      if (hasTranslatedDescription && !value.description_nl.trim()) {
        setDescriptionError(true);
        return;
      }
      setDescriptionError(false);
      // The id is the server's: null creates, a number replaces that organisation.
      onSave(
        {
          name: value.name.trim(),
          image: value.image.trim(),
          website: value.website.trim(),
          description_nl: value.description_nl.trim() || null,
          description_fr: value.description_fr.trim() || null,
          description_en: value.description_en.trim() || null,
          type: value.type,
          contact_person_id: value.contactOption?.id ?? null,
        },
        record?.id ?? null,
      );
    },
  });

  // Every editing session starts from the record again, discarding edits that were
  // abandoned by closing the modal: `defaultValues` alone cannot do that because the
  // library keeps the fields a user has touched.
  useLayoutEffect(() => {
    if (show) form.reset(defaultValues);
    // `sessionId` covers reopening the same record, which leaves `defaultValues` unchanged.
  }, [show, sessionId, form, defaultValues]);
  const [wasShown, setWasShown] = useState(show);
  if (show !== wasShown) {
    setWasShown(show);
    if (show) {
      setDescriptionError(false);
      setPersonQuery("");
      setDebouncedPersonQuery("");
    }
  }
  const dirty = useSelector(form.atom, (s) => isDraftDirty(s.values, defaultValues));
  const { requestClose, confirmDialog } = useDirtyDismiss({
    dirty,
    busy: saving,
    onDismiss: onHide,
  });

  useEffect(() => {
    if (!show) return;
    const timer = setTimeout(() => {
      setDebouncedPersonQuery(personQuery.trim());
    }, 300);
    return () => clearTimeout(timer);
  }, [personQuery, show]);

  const personOptionsQuery = useQuery({
    queryKey: queryKeys.admin.itemModalPeople(debouncedPersonQuery),
    queryFn: ({ signal }) => fetchAdminPersonOptions(debouncedPersonQuery, signal),
    enabled: show && debouncedPersonQuery.length > 0,
    staleTime: 30 * 1000,
    retry: false,
  });

  const personOptions = personOptionsQuery.data ?? [];
  const loadingPersons = personOptionsQuery.isFetching;

  return (
    <Dialog
      open={show}
      onOpenChange={(open) => {
        if (!open) void requestClose();
      }}
    >
      <DialogContent admin size="lg" aria-busy={saving}>
        <DialogHeader>
          <DialogTitle>
            {initial ? m.admin_content_edit_item() : m.admin_content_add_item()}
          </DialogTitle>
        </DialogHeader>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void form.handleSubmit();
          }}
          noValidate
        >
          <DialogBody>
            <p className="text-sm text-subtle mb-4">{m.organization_setup_help()}</p>
            <AdminField className="mb-4" controlId="item-name">
              <AdminLabel className={ADMIN_LABEL_CLASS}>
                {m.admin_content_name_placeholder()}
              </AdminLabel>
              <form.Field
                name="name"
                validators={[
                  {
                    run: ({ value }) => (!value?.trim() ? m.admin_item_name_required() : undefined),
                    triggers: ["change"],
                  },
                ]}
              >
                {(field) => {
                  const showErr = field.meta.isTouched && field.errors.length > 0;
                  return (
                    <>
                      <AdminInput
                        className={ADMIN_CONTROL_CLASS}
                        autoFocus
                        value={field.value}
                        onChange={(e) => field.handleChange(e.target.value)}
                        onBlur={field.handleBlur}
                        aria-invalid={showErr}
                      />
                      {showErr && <AdminError>{field.errors[0]?.message}</AdminError>}
                    </>
                  );
                }}
              </form.Field>
            </AdminField>
            <AdminField className="mb-4" controlId="item-type">
              <AdminLabel className={ADMIN_LABEL_CLASS}>{m.admin_item_type()}</AdminLabel>
              <form.Field name="type">
                {(field) => (
                  <AdminSelect
                    className={ADMIN_CONTROL_CLASS}
                    value={field.value}
                    onValueChange={(e) => {
                      if (e === "vendor" || e === "producer" || e === "sponsor")
                        field.handleChange(e);
                    }}
                    onBlur={field.handleBlur}
                  >
                    <AdminOption value="vendor">{m.admin_item_vendor()}</AdminOption>
                    <AdminOption value="producer">{m.admin_item_producer()}</AdminOption>
                    <AdminOption value="sponsor">{m.admin_item_sponsor()}</AdminOption>
                  </AdminSelect>
                )}
              </form.Field>
            </AdminField>
            <AdminField controlId="item-contact-person">
              <AdminLabel className={ADMIN_LABEL_CLASS}>{m.admin_item_contact_person()}</AdminLabel>
              <p className="text-sm text-muted-foreground">{m.manager_contact_hint()}</p>
              <form.Field name="contactOption">
                {(field) => (
                  <Combobox
                    items={personOptions}
                    value={field.value}
                    onValueChange={(option) => field.handleChange(option)}
                    onInputValueChange={setPersonQuery}
                    filter={null}
                    itemToStringLabel={(option: PersonOption) => option.name}
                    isItemEqualToValue={(a: PersonOption, b: PersonOption) => a.id === b.id}
                  >
                    <ComboboxInput
                      id="item-contact-person"
                      aria-label={m.admin_item_contact_person()}
                      showClear
                      onBlur={field.handleBlur}
                      placeholder={m.admin_search_person_placeholder()}
                      aria-busy={loadingPersons}
                    >
                      {loadingPersons && (
                        <LoaderCircleIcon
                          className="size-4 animate-spin text-muted-foreground"
                          aria-hidden="true"
                        />
                      )}
                    </ComboboxInput>
                    <ComboboxContent>
                      {!loadingPersons && (
                        <ComboboxEmpty>{m.admin_people_no_results()}</ComboboxEmpty>
                      )}
                      <ComboboxList>
                        {(opt: PersonOption) => (
                          <ComboboxItem key={opt.id} value={opt}>
                            <div>
                              <div>{opt.name}</div>
                              {[opt.email, opt.phone].filter(Boolean).join(" · ") && (
                                <small className="text-muted-foreground">
                                  {[opt.email, opt.phone].filter(Boolean).join(" · ")}
                                </small>
                              )}
                            </div>
                          </ComboboxItem>
                        )}
                      </ComboboxList>
                    </ComboboxContent>
                  </Combobox>
                )}
              </form.Field>
            </AdminField>
            {initial?.id ? (
              <OrganizationLogoUpload
                key={initial.id}
                admin
                url={`/api/organizations/${initial.id}/logo`}
                onSaved={(result) => {
                  if ("image" in result && result.image) form.setFieldValue("image", result.image);
                  onLogoSaved();
                }}
              />
            ) : null}
            <p className="text-sm text-subtle mb-4">{m.organization_image_help()}</p>
            <Button
              type="button"
              variant="outline"
              onClick={() => form.setFieldValue("image", "/images/organization-placeholder.svg")}
            >
              {m.organization_use_placeholder()}
            </Button>
            <AdminField className="mb-4" controlId="item-image">
              <AdminLabel className={ADMIN_LABEL_CLASS}>{m.organization_image_label()}</AdminLabel>
              <form.Field
                name="image"
                validators={[
                  {
                    run: ({ value }) =>
                      !value?.trim() ? m.admin_item_image_required() : undefined,
                    triggers: ["change"],
                  },
                ]}
              >
                {(field) => {
                  const showErr = field.meta.isTouched && field.errors.length > 0;
                  return (
                    <>
                      <AdminInput
                        className={ADMIN_CONTROL_CLASS}
                        value={field.value}
                        onChange={(e) => field.handleChange(e.target.value)}
                        onBlur={field.handleBlur}
                        aria-invalid={showErr}
                      />
                      {showErr && <AdminError>{field.errors[0]?.message}</AdminError>}
                    </>
                  );
                }}
              </form.Field>
            </AdminField>
            <AdminField className="mb-4" controlId="item-website">
              <AdminLabel className={ADMIN_LABEL_CLASS}>{m.admin_item_website_url()}</AdminLabel>
              <form.Field
                name="website"
                validators={[
                  {
                    run: ({ value }) =>
                      value && !/^https?:\/\/.+/.test(value)
                        ? m.admin_item_url_invalid()
                        : undefined,
                    triggers: ["change"],
                  },
                ]}
              >
                {(field) => {
                  const showErr = field.meta.isTouched && field.errors.length > 0;
                  return (
                    <>
                      <AdminInput
                        type="url"
                        className={ADMIN_CONTROL_CLASS}
                        placeholder="https://…"
                        value={field.value}
                        onChange={(e) => field.handleChange(e.target.value)}
                        onBlur={field.handleBlur}
                        aria-invalid={showErr}
                      />
                      {showErr && <AdminError>{field.errors[0]?.message}</AdminError>}
                    </>
                  );
                }}
              </form.Field>
            </AdminField>
            <p className="text-sm text-subtle mb-4">{m.admin_item_description_help()}</p>
            {descriptionError && (
              <AdminError>{m.admin_item_description_original_required()}</AdminError>
            )}
            <Tabs key={sessionId} defaultValue="nl">
              <TabsList aria-label={m.admin_editor_text()}>
                {(["nl", "fr", "en"] as const).map((language) => (
                  <TabsTrigger key={language} value={language}>
                    {{ nl: m.admin_language_nl, fr: m.admin_language_fr, en: m.admin_language_en }[
                      language
                    ]()}
                  </TabsTrigger>
                ))}
              </TabsList>
              {(["nl", "fr", "en"] as const).map((language) => (
                <TabsContent key={language} value={language} keepMounted>
                  <AdminField className="mb-4" controlId={`item-description-${language}`}>
                    <AdminLabel>
                      {{
                        nl: m.admin_item_description_nl,
                        fr: m.admin_item_description_fr,
                        en: m.admin_item_description_en,
                      }[language]()}
                    </AdminLabel>
                    <form.Field name={`description_${language}`}>
                      {(field) => (
                        <AdminTextarea
                          maxLength={600}
                          value={field.value}
                          onChange={(event) => field.handleChange(event.target.value)}
                          onBlur={field.handleBlur}
                        />
                      )}
                    </form.Field>
                    <form.Subscribe
                      selector={(state) =>
                        [
                          state.values.description_nl,
                          state.values[`description_${language}`],
                        ] as const
                      }
                    >
                      {([sourceText, targetText]) => (
                        <OrganizationTranslationSuggestion
                          key={`${show}-${initial?.id ?? "new"}-${language}`}
                          scope="organizations"
                          loadCapabilities={loadTranslationCapabilities}
                          suggestDraft={suggestTranslation}

                          source="nl"
                          target={language}
                          text={sourceText}
                          targetText={targetText}
                          onDraft={(text) => form.setFieldValue(`description_${language}`, text)}
                          admin
                        />
                      )}
                    </form.Subscribe>
                  </AdminField>
                </TabsContent>
              ))}
            </Tabs>
          </DialogBody>
          <DialogFooter>
            <Button variant="outline" size="sm" onClick={() => void requestClose()}>
              {m.close()}
            </Button>
            <Button type="submit" variant="warning" size="sm" disabled={saving}>
              <Icon icon={SaveIcon} />
              {m.admin_save()}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
      {confirmDialog}
    </Dialog>
  );
}
