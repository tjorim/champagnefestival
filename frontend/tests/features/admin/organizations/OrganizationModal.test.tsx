import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import OrganizationModal from "@/features/admin/organizations/OrganizationModal";
import type { Organization } from "@/api-types";
import { createTestQueryClient } from "../../../utils/queryClient";

vi.mock("@/paraglide/messages", () => ({
  m: new Proxy({}, { get: (_target, key) => () => String(key) }),
}));

const existingOrganization: Organization = {
  id: 1,
  name: "Maison",
  image: "/logo.svg",
  website: "",
  archived_at: null,
  type: "vendor",
  contact_person_id: null,
  contact_person: null,
  description_nl: "Hallo",
  description_fr: "Bonjour",
  description_en: "Hello",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function setup(initial: Organization | null = existingOrganization) {
  const onSave = vi.fn();
  render(
    <QueryClientProvider client={createTestQueryClient()}>
      <OrganizationModal
        show
        initial={initial}
        onSave={onSave}
        onLogoSaved={vi.fn()}
        onHide={vi.fn()}
      />
    </QueryClientProvider>,
  );
  return onSave;
}

describe("organization description editor", () => {
  it("starts a new organization without an image and refuses to save without one", async () => {
    const onSave = setup(null);
    expect(screen.getByLabelText("organization_image_label")).toHaveValue("");
    fireEvent.change(screen.getByLabelText("admin_content_name_placeholder"), {
      target: { value: "Nieuw" },
    });
    fireEvent.click(screen.getByRole("button", { name: "admin_save" }));
    await waitFor(() => expect(screen.getByText("admin_item_image_required")).toBeInTheDocument());
    expect(onSave).not.toHaveBeenCalled();
  });
  it("requires an explicit temporary-image choice and saves it as public content", async () => {
    const onSave = setup();
    fireEvent.change(screen.getByLabelText("organization_image_label"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "admin_save" }));
    await waitFor(() => expect(screen.getByText("admin_item_image_required")).toBeInTheDocument());
    expect(onSave).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "organization_use_placeholder" }));
    fireEvent.click(screen.getByRole("button", { name: "admin_save" }));
    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith(
        expect.objectContaining({ image: "/images/organization-placeholder.svg" }),
        1,
      ),
    );
  });
  it("loads and saves descriptions in every language", async () => {
    const onSave = setup();
    expect(screen.getByLabelText("admin_item_description_nl")).toHaveValue("Hallo");
    fireEvent.change(screen.getByLabelText("admin_item_description_en"), {
      target: { value: "Updated" },
    });
    fireEvent.click(screen.getByRole("button", { name: "admin_save" }));
    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith(
        expect.objectContaining({
          description_nl: "Hallo",
          description_fr: "Bonjour",
          description_en: "Updated",
        }),
        1,
      ),
    );
  });
  it("rejects translations without Dutch text and allows clearing all texts", async () => {
    const onSave = setup();
    fireEvent.change(screen.getByLabelText("admin_item_description_nl"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "admin_save" }));
    expect(await screen.findByText("admin_item_description_original_required")).toBeInTheDocument();
    expect(onSave).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("admin_item_description_fr"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("admin_item_description_en"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "admin_save" }));
    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith(
        expect.objectContaining({
          description_nl: null,
          description_fr: null,
          description_en: null,
        }),
        1,
      ),
    );
  });
});
