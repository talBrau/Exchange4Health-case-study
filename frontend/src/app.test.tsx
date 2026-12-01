import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, type Api } from "./api/client";
import { documents } from "./api/sample/documents";
import { rules } from "./api/sample/rules";
import { createSampleApi } from "./api/sample/sampleApi";
import { App } from "./App";
import { ApiProvider } from "./lib/api";

afterEach(cleanup);

const seen = { url: "" };
function LocationSpy() {
  const location = useLocation();
  useEffect(() => {
    seen.url = location.pathname + location.search;
  });
  return null;
}

function renderApp(url: string, api: Api = createSampleApi({ delay: 0 })) {
  render(
    <ApiProvider api={api}>
      <MemoryRouter initialEntries={[url]}>
        <App />
        <LocationSpy />
      </MemoryRouter>
    </ApiProvider>,
  );
  return api;
}

const drawer = () => screen.getByRole("dialog", { name: /Claim/ });

describe("claim drawer", () => {
  it("accept then undo restores the claim, and shows the other claim that changed", async () => {
    const user = userEvent.setup();
    const api = renderApp("/claims?claim=C020441");

    await user.click(await within(drawer()).findByRole("button", { name: "Accept" }));
    await within(drawer()).findByText("Accepted", { exact: false });
    expect((await api.getClaim("C020441")).units).toBe(7);
    expect((await api.getClaim("C020441")).status).toBe("ready");
    expect(within(drawer()).getByText("Resolved")).toBeTruthy();
    expect(within(drawer()).getByRole("button", { name: "C020975" })).toBeTruthy();
    expect((await api.getClaim("C020975")).codes).toEqual(["D02"]);

    await user.click(within(drawer()).getByRole("button", { name: "Undo" }));
    await within(drawer()).findByRole("button", { name: "Accept" });
    const after = await api.getClaim("C020441");
    expect(after.units).toBe(8);
    expect(after.status).toBe("suggested_fix");
    expect(after.findings.every((f) => !f.resolved)).toBe(true);
    expect((await api.getClaim("C020975")).codes).toEqual([]);
  });

  it("submitting with open findings needs a confirmation that names them", async () => {
    const user = userEvent.setup();
    const api = renderApp("/claims?claim=C019937");

    await user.click(await within(drawer()).findByRole("button", { name: /Submit to/ }));
    const confirm = await screen.findByRole("dialog", { name: /open finding/ });
    expect(within(confirm).getByText("D02")).toBeTruthy();
    expect((await api.getClaim("C019937")).state).toBe("open");

    await user.click(within(confirm).getByRole("button", { name: "Submit anyway" }));
    await waitFor(async () => expect((await api.getClaim("C019937")).state).toBe("submitted"));
  });

  it("an edit is saved, shown with its original value, and undone", async () => {
    const user = userEvent.setup();
    const api = renderApp("/claims?claim=C019937");

    await user.click(await within(drawer()).findByRole("button", { name: "Edit" }));
    expect((within(drawer()).getByRole("button", { name: /Submit to/ }) as HTMLButtonElement).disabled).toBe(true);
    const modifier = within(drawer()).getByLabelText("Modifier");
    await user.clear(modifier);
    await user.type(modifier, "U9");
    await user.click(within(drawer()).getByRole("button", { name: "Save and check" }));
    await within(drawer()).findByText("Edited", { exact: false });
    expect((await api.getClaim("C019937")).edits).toMatchObject([{ field: "modifier", current: "U9" }]);

    await user.click(within(drawer()).getByRole("button", { name: "Undo" }));
    await waitFor(async () => expect((await api.getClaim("C019937")).edits).toEqual([]));
  });

  it("sends only the changed fields, and keeps the form open when the edit is refused", async () => {
    const user = userEvent.setup();
    const sample = createSampleApi({ delay: 0 });
    const editClaim = vi.fn<Api["editClaim"]>().mockRejectedValue(new ApiError(422, "invalid_edit", "C1 is not a submitted claim."));
    renderApp("/claims?claim=C019937", { ...sample, editClaim });

    await user.click(await within(drawer()).findByRole("button", { name: "Edit" }));
    await user.selectOptions(within(drawer()).getByLabelText("Type"), "7");
    await user.type(within(drawer()).getByLabelText("Corrects claim"), "C1");
    await user.click(within(drawer()).getByRole("button", { name: "Save and check" }));
    await within(drawer()).findByText("C1 is not a submitted claim.");
    expect(editClaim).toHaveBeenCalledWith("C019937", { frequency_code: 7, original_claim_id: "C1" });
    expect(within(drawer()).getByLabelText("Corrects claim")).toBeTruthy();

    await user.click(within(drawer()).getByRole("button", { name: "Cancel" }));
    expect(within(drawer()).queryByRole("alert")).toBeNull();
  });

  it("shows every finding, with why, next step and an example remark", async () => {
    const user = userEvent.setup();
    renderApp("/claims?claim=C020537");
    for (const code of ["D09", "D07", "D10"]) await within(drawer()).findByRole("button", { name: new RegExp(`^${code}`) });
    expect(within(drawer()).getByText("Claim has 9 units. Verified visits support 8.")).toBeTruthy();
    await user.click(within(drawer()).getByRole("button", { name: /^D10/ }));
    expect(within(drawer()).getByText(/fixed increments/)).toBeTruthy();
    expect(within(drawer()).getByText(/whole hours/)).toBeTruthy();
    expect(within(drawer()).getByText(/41 claims/)).toBeTruthy();
  });

  it("the API refuses a submit with findings unless confirmed", async () => {
    const api = createSampleApi({ delay: 0 });
    await expect(api.submitClaim("C019937", false)).rejects.toMatchObject({ status: 409, code: "has_findings" });
    await expect(api.submitClaim("C019937", true)).resolves.toMatchObject({ state: "submitted" });
    await expect(api.submitClaim("C019937", true)).rejects.toBeInstanceOf(ApiError);
  });
});

describe("proposal review", () => {
  it("disables Approve when a check fails after an edit", async () => {
    const user = userEvent.setup();
    renderApp("/proposals/P1");

    const approve = await screen.findByRole("button", { name: "Approve" });
    await waitFor(() => expect((approve as HTMLButtonElement).disabled).toBe(false));

    await user.click(screen.getAllByRole("button", { name: "Edit" })[1]!);
    const modifier = screen.getByLabelText("modifier");
    await user.clear(modifier);
    await user.type(modifier, "U9");
    await user.click(screen.getByRole("button", { name: "Save and check" }));

    await screen.findByText("Settings not valid");
    expect((screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("approving ends the old rule and clears the affected claims", async () => {
    const api = createSampleApi({ delay: 0 });
    const result = await api.decide("P1", { action: "approve" });
    expect(result.changed_claims).toContain("C019445");
    expect((await api.getClaim("C019445")).status).toBe("ready");
    expect((await api.getClaim("C021287")).codes).toEqual(["D02"]);
    const harbor = await api.getPayer("PY02");
    expect(harbor.rules.find((r) => r.id === "PY02-D04-1")?.effective_to).toBe("2026-08-31");
    expect(harbor.rule_set_version).toBe(2);
  });
});

describe("claims list", () => {
  it("keeps filters in the URL, so a reload shows the same list", async () => {
    const user = userEvent.setup();
    renderApp("/claims");
    await screen.findAllByRole("button", { name: /Open claim/ });

    await user.selectOptions(screen.getByLabelText("Payer"), "PY02");
    await user.selectOptions(screen.getByLabelText("Code"), "D04");
    await waitFor(() => expect(screen.getAllByRole("button", { name: /Open claim/ })).toHaveLength(5));
    const url = seen.url;
    expect(url).toContain("payer=PY02");
    expect(url).toContain("code=D04");

    // "Reload": a fresh app on the same URL.
    cleanup();
    renderApp(url);
    await waitFor(() => expect(screen.getAllByRole("button", { name: /Open claim/ })).toHaveLength(5));
    expect((screen.getByLabelText("Payer") as HTMLSelectElement).value).toBe("PY02");
    expect((screen.getByLabelText("Code") as HTMLSelectElement).value).toBe("D04");
  });
});

describe("sample data", () => {
  it("every rule quote is found in its document", () => {
    for (const rule of rules) {
      if (rule.source.kind !== "document") continue;
      const doc = documents.find((d) => d.id === (rule.source as { document_id: string }).document_id);
      expect(doc?.text, rule.id).toContain(rule.source.quote);
    }
  });
});
