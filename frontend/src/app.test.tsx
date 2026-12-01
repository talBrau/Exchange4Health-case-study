import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, type Api } from "./api/client";
import { documents } from "./api/sample/documents";
import { rules } from "./api/sample/rules";
import { createSampleApi } from "./api/sample/sampleApi";
import type { Proposal } from "./api/types";
import { App } from "./App";
import { tally } from "./lib/tally";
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

describe("proposal review, what the approver must see", () => {
  async function withProposal(change: (p: Proposal) => Partial<Proposal>, over: Partial<Api> = {}) {
    const sample = createSampleApi({ delay: 0 });
    const base = await sample.getProposal("P1");
    const proposal = { ...base, ...change(base) };
    renderApp("/proposals/P1", { ...sample, getProposal: async () => proposal, ...over });
    await screen.findByRole("heading", { level: 1, name: proposal.document.title });
    return proposal;
  }

  it("shows the new policy, what is left without a rule, the message, the source, the claims and the rule", async () => {
    const user = userEvent.setup();
    await withProposal((p) => ({
      message: "No type for that.", quotes: [...p.quotes, "Weekend personal care modifier"],
      checks: [{ name: "priority_known", ok: true, message: "D03 is new" }],
      changes: [{ ...p.changes[0]!, gaps: ["Weekdays: no modifier rule."] }],
    }));
    expect(screen.getByText("T1019 on weekends needs U3.")).toBeTruthy();
    expect(screen.getByText("U2 stays on weekdays.")).toBeTruthy();
    expect(document.querySelector(".date-pill")?.textContent).toBe("From Sep 1, 2026");
    for (const text of ["Weekdays: no modifier rule.", "Not covered by these rules", /A denial code is new/]) {
      expect(screen.getByText(text), String(text)).toBeTruthy();
    }
    const marked = [...document.querySelectorAll("mark")].map((m) => m.textContent).join("");
    expect(marked).toContain("Weekend personal care modifier");
    expect(marked).toContain("Weekday T1019 continues to use U2.");
    expect(screen.queryByText("C021287")).toBeNull();
    await user.click(screen.getByRole("button", { name: "See the claims" }));
    expect(screen.getByText("C021287")).toBeTruthy();
    expect(screen.getAllByText(/Fix: modifier U2/).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Edit" })).toBeNull();
    expect(screen.getByLabelText("Ends: PY02-D04-1").textContent).toMatch(/Modifier U2.*Every day.*Last day Aug 31, 2026/);
    expect(screen.getByLabelText("New: PY02-D04-3").textContent).toMatch(/Modifier U3.*Weekends.*From Sep 1, 2026/);
    expect(screen.getByLabelText("Stays: PY02-D04-2").textContent).toMatch(/Modifier U2.*Weekdays/);
    expect(document.querySelector(".impact-total")?.textContent).toBe("5");
  });

  it("dates that do not line up are shown per sentence", async () => {
    await withProposal((p) => ({
      changes: [{ ...p.changes[0]!, one_date: false, effective_from: null, parts: [
        { rule_id: "PY02-D04-1", kind: "ended", text: "T1019 needs U2.", effective_from: null, effective_to: "2026-08-31" },
        { ...p.changes[0]!.parts[0]!, effective_from: "2026-10-01" },
      ] }],
    }));
    expect([...document.querySelectorAll(".part-dates")].map((d) => d.textContent?.trim())).toEqual(["Last day Aug 31, 2026", "From Oct 1, 2026"]);
  });

  it("a failed check is one sentence and disables Approve", async () => {
    await withProposal(() => ({
      can_approve: false, affected: null,
      checks: [{ name: "up_to_date", ok: false, message: "old" }, { name: "no_conflict", ok: false, message: "x" }],
    }));
    expect(screen.getByRole("alert").textContent).toMatch(/Cannot be approved. The payer's rules changed/);
    expect((screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Deny" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("Deny is one click and changes nothing", async () => {
    const user = userEvent.setup();
    const api = renderApp("/proposals/P1");
    await user.click(await screen.findByRole("button", { name: "Deny" }));
    await screen.findByText(/Denied. Nothing changed/);
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect((await api.getPayer("PY02")).rule_set_version).toBe(1);
    expect((await api.getClaim("C019445")).codes).toEqual(["D04"]);
  });

  it("shows bulletin text as text: no HTML, no links", async () => {
    const text = '<script>window.hacked = 1</script> <img src=x onerror="window.hacked = 1"> [go](javascript:alert(1))';
    await withProposal((p) => ({ document: { ...p.document, text }, message: text }));
    expect(screen.getByLabelText("Document text").textContent).toContain("<script>");
    expect(document.querySelector(".page script, .page img, .page a[href^=javascript]")).toBeNull();
  });

  it("no rule change can only be closed", async () => {
    await withProposal(() => ({ result: "no_change", changes: [], affected: null, can_approve: false }));
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect(screen.getByRole("button", { name: "Close" })).toBeTruthy();
    expect(screen.getByText(/No rule change found/)).toBeTruthy();
  });

  it("says which rule already exists", async () => {
    await withProposal(() => ({ result: "no_change", changes: [], affected: null, can_approve: false, existing: ["T1019 needs U2."] }));
    expect(screen.getByText("This rule already exists")).toBeTruthy();
    expect(screen.getByText("T1019 needs U2.")).toBeTruthy();
    expect(screen.queryByText(/No rule change found/)).toBeNull();
  });
});

describe("claim impact", () => {
  it("counts every claim once, the worse part first", () => {
    const claim = (before: string[], after: string[]) => ({ claim_id: "C", before, after, fix_before: [], fix_after: [] });
    const counted = tally([
      claim(["D04"], []), claim([], ["D04"]), claim(["D04"], ["D03"]), claim(["D02", "D04"], ["D02"]), claim(["D04"], ["D04"]),
      claim(["D02", "D04"], ["D02", "D09"]),
    ]);
    expect(counted.map((g) => [g.label, g.n])).toEqual([
      ["become ready", 1], ["were ready, now have a problem", 1], ["get a new problem", 2], ["keep another problem", 1],
      ["get a different suggested fix", 1],
    ]);
  });
});

describe("add bulletin", () => {
  it("reads a file, waits clearly, and keeps the text when the AI fails", async () => {
    const user = userEvent.setup();
    let fail: (e: Error) => void = () => {};
    const addBulletin = () => new Promise<never>((_, reject) => { fail = reject; });
    renderApp("/payers", { ...createSampleApi({ delay: 0 }), addBulletin });
    await screen.findByRole("button", { name: /^Harbor Medicaid Plan/ });
    await user.click(screen.getByRole("button", { name: "Add bulletin" }));
    await user.upload(screen.getByLabelText("File (.md or .txt)"), new File(["# Notice"], "notice.md"));
    await waitFor(() => expect((screen.getByLabelText("Text") as HTMLTextAreaElement).value).toBe("# Notice"));
    await user.click(screen.getByRole("button", { name: "Read bulletin" }));
    await screen.findByText(/AI is reading the bulletin/);
    fail(new ApiError(503, "no_key", "The AI has no API key."));
    await screen.findByText("The AI has no API key.");
    expect((screen.getByLabelText("Text") as HTMLTextAreaElement).value).toBe("# Notice");
    expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe("notice");
  });

  it("history says which rules the AI proposed and who approved them", async () => {
    const sample = createSampleApi({ delay: 0 });
    renderApp("/payers?payer=PY02&tab=history", {
      ...sample,
      getPayer: async (id) => ({
        ...(await sample.getPayer(id)),
        history: [
          { version: 2, adds: [], ends: [], approval: { proposal_id: "P1", at: "2026-12-01T10:15:00+00:00" } },
          { version: 1, adds: rules, ends: [], approval: null },
        ],
      }),
    });
    await screen.findByText("Approved Dec 1, 2026");
    expect(screen.getByText("Written by hand")).toBeTruthy();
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
