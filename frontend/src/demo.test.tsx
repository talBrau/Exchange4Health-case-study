import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Api } from "./api/client";
import { createSampleApi } from "./api/sample/sampleApi";
import type { ClaimFilters } from "./api/types";
import { App } from "./App";
import { ApiProvider } from "./lib/api";
import { setValidated } from "./lib/demo";

const READS = new Set(["listClaims", "listAgencies", "getClaim", "listPayers", "getPayer", "getDocument", "listPendingProposals", "getProposal"]);

// Records every call, so a test can check that nothing but reads was sent.
function spied(api: Api) {
  const calls: string[] = [];
  const wrapped = Object.fromEntries(
    Object.entries(api).map(([name, fn]) => [name, (...args: unknown[]) => { calls.push(name); return (fn as (...a: unknown[]) => unknown)(...args); }]),
  ) as unknown as Api;
  return { api: wrapped, writes: () => calls.filter((c) => !READS.has(c)) };
}

function renderApp(url: string, api: Api) {
  render(
    <ApiProvider api={api}>
      <MemoryRouter initialEntries={[url]}>
        <App />
      </MemoryRouter>
    </ApiProvider>,
  );
}

const all: ClaimFilters = { state: "open", status: "", payer: "", agency: "", code: "", q: "", page: 1, page_size: 1 };
const total = async (api: Api, status: ClaimFilters["status"] = "") => (await api.listClaims({ ...all, status })).total;

beforeEach(() => {
  setValidated(false);
  // Reduced motion: Validate shows the results at once.
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {} }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("validate", () => {
  it("hides results until Validate, then shows the API's counts, without writing anything", async () => {
    const user = userEvent.setup();
    const sample = createSampleApi({ delay: 0 });
    const { api, writes } = spied(sample);
    const open = await total(sample);
    renderApp("/claims?status=ready&code=D04&claim=C020441", api);

    // Status and code in the URL are ignored before Validate, so the list is not narrowed.
    await screen.findByText(`1–20 of ${open}`);
    expect(within(screen.getByRole("main")).queryByRole("columnheader", { name: "Status" })).toBeNull();
    expect(screen.queryByLabelText("Code")).toBeNull();
    const drawer = await screen.findByRole("dialog", { name: /Claim/ });
    await within(drawer).findByText("Visits");
    expect(within(drawer).queryByText("Findings")).toBeNull();
    expect(within(drawer).queryByRole("button", { name: "Accept" })).toBeNull();
    // Not checked yet: the biller can predict this claim or submit it straight away.
    expect(within(drawer).getByRole("button", { name: /Submit/ })).toBeTruthy();
    await user.click(within(drawer).getByRole("button", { name: "Predict" }));
    expect(within(drawer).queryByText("Not checked yet")).toBeNull();
    await user.click(within(drawer).getByRole("button", { name: "Close claim" }));

    await user.click(await screen.findByRole("button", { name: `Predict ${open} claims` }));
    // Now the status filter from the URL applies; Code goes back to all.
    await screen.findByRole("button", { name: "Reset demo" });
    await user.selectOptions(screen.getByLabelText("Code"), "");
    await screen.findByText(new RegExp(`of ${await total(sample, "ready")}$`));
    expect(within(screen.getByRole("main")).getByRole("columnheader", { name: "Status" })).toBeTruthy();
    expect(writes()).toEqual([]);

    await user.click(screen.getByRole("button", { name: "Reset demo" }));
    await screen.findByRole("button", { name: `Predict ${open} claims` });
    expect(writes()).toEqual(["resetDemo"]);
  });

  it("Reset demo puts the server back to its start, also before Predict", async () => {
    const user = userEvent.setup();
    const api = createSampleApi({ delay: 0 });
    const open = await total(api);
    await api.submitClaim("C020441", true);
    renderApp("/claims", api);

    await screen.findByRole("button", { name: `Predict ${open - 1} claims` });
    await user.click(screen.getByRole("button", { name: "Reset demo" }));
    await screen.findByRole("button", { name: `Predict ${open} claims` });
    expect(await total(api)).toBe(open);
  });

  it("shows an error when the reset fails, and keeps the results", async () => {
    const user = userEvent.setup();
    const api = createSampleApi({ delay: 0 });
    api.resetDemo = () => Promise.reject(new Error("Could not reach the server (500)"));
    setValidated(true);
    renderApp("/claims", api);

    await user.click(await screen.findByRole("button", { name: "Reset demo" }));
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", expect.stringContaining("Could not reach the server"));
    expect(screen.queryByRole("button", { name: /^Predict \d+ claims$/ })).toBeNull();
  });

  it("stays unvalidated when a request fails", async () => {
    const user = userEvent.setup();
    const api = createSampleApi({ delay: 0 });
    const list = api.listClaims.bind(api);
    api.listClaims = (f) => (f.status ? Promise.reject(new Error("Could not reach the server (500)")) : list(f));
    renderApp("/claims", api);

    await user.click(await screen.findByRole("button", { name: /^Predict \d+ claims$/ }));
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", expect.stringContaining("Could not reach the server"));
    expect(screen.getByRole("button", { name: /^Predict \d+ claims$/ })).toBeTruthy();
    expect(within(screen.getByRole("main")).queryByRole("columnheader", { name: "Status" })).toBeNull();
  });
});

describe("select all + submit", () => {
  beforeEach(() => setValidated(true));

  it("selects every claim across pages, warns about the ones not ready, and sends nothing", async () => {
    const user = userEvent.setup();
    const sample = createSampleApi({ delay: 0 });
    const { api, writes } = spied(sample);
    const open = await total(sample);
    const ready = await total(sample, "ready");
    const fix = await total(sample, "suggested_fix");
    const review = await total(sample, "needs_review");
    expect(open).toBeGreaterThan(20); // more than one page
    renderApp("/claims", api);

    await user.click(await screen.findByRole("checkbox", { name: `Select all ${open} claims` }));
    await screen.findByText(`${open} selected`);
    await user.click(screen.getByRole("button", { name: "Submit" }));

    const dialog = await screen.findByRole("dialog", { name: `${fix + review} of ${open} claims are not ready` });
    expect(dialog.textContent).toContain(`${review} need`);
    expect(dialog.textContent).toContain(`${fix} ha`);
    await user.click(within(dialog).getByRole("button", { name: `Submit the ${ready} ready` }));

    await screen.findByText(`${ready} claims submitted`);
    expect(screen.getByText("Demo: nothing was sent")).toBeTruthy();
    expect(screen.queryByText(/selected$/)).toBeNull();
    expect(await total(sample)).toBe(open);
    expect(writes()).toEqual([]);
  });

  it("drops the selection when filters change", async () => {
    const user = userEvent.setup();
    renderApp("/claims", createSampleApi({ delay: 0 }));
    const boxes = await screen.findAllByRole("checkbox", { name: /^Select C/ });
    await user.click(boxes[0]!);
    await user.click(boxes[1]!);
    await user.click(boxes[1]!);
    await screen.findByText("1 selected");
    await user.click(screen.getByRole("button", { name: "Ready" }));
    await waitFor(() => expect(screen.queryByText(/selected$/)).toBeNull());
  });

  it("recounts at submit: a claim fixed after selecting submits without a warning", async () => {
    const user = userEvent.setup();
    const api = createSampleApi({ delay: 0 });
    renderApp("/claims?q=C020441", api);
    await user.click(await screen.findByRole("checkbox", { name: "Select C020441" }));
    const claim = await api.getClaim("C020441");
    await api.actOnSuggestion("C020441", claim.suggestions[0]!.id, "accept");

    await user.click(screen.getByRole("button", { name: "Submit" }));
    await screen.findByText("1 claim submitted");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("recounts outside the status filter: a selected claim that changed status still gets the warning", async () => {
    const user = userEvent.setup();
    const api = createSampleApi({ delay: 0 });
    renderApp("/claims?status=suggested_fix&q=C020441", api);
    await user.click(await screen.findByRole("checkbox", { name: "Select C020441" }));
    const claim = await api.getClaim("C020441");
    await api.actOnSuggestion("C020441", claim.suggestions[0]!.id, "accept");
    await api.actOnSuggestion("C020441", claim.suggestions[0]!.id, "undo");
    await api.actOnSuggestion("C020441", claim.suggestions[0]!.id, "dismiss");
    expect((await api.getClaim("C020441")).status).not.toBe("suggested_fix");

    await user.click(screen.getByRole("button", { name: "Submit" }));
    await screen.findByRole("dialog", { name: "1 of 1 claims are not ready" });
  });

  it("does not report success when the selected claims are gone", async () => {
    const user = userEvent.setup();
    const api = createSampleApi({ delay: 0 });
    renderApp("/claims?q=C020441", api);
    await user.click(await screen.findByRole("checkbox", { name: "Select C020441" }));
    await api.submitClaim("C020441", true);

    await user.click(screen.getByRole("button", { name: "Submit" }));
    await screen.findByText("The selected claims are no longer open");
    expect(screen.queryByText(/claims? submitted/)).toBeNull();
  });
});
