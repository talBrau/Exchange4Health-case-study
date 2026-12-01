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

    const approve = () => screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement;
    await screen.findByRole("heading", { name: /T1019 on weekends needs U3/ });
    expect(approve().disabled).toBe(false);
    expect(screen.queryByText(/Cannot be approved/)).toBeNull();

    await user.click(screen.getByRole("button", { name: "Edit" }));
    const weekends = within(screen.getByRole("group", { name: "Weekends" }));
    await user.clear(weekends.getByLabelText("Modifier"));
    await user.type(weekends.getByLabelText("Modifier"), "u");
    expect(approve().disabled).toBe(true);
    await user.click(screen.getByRole("button", { name: "Save" }));

    await screen.findByText(/A value or date is not valid/);
    expect(approve().disabled).toBe(true);
  });

  it("one date moves the old rule's last day and both new rules' start, in one save", async () => {
    const user = userEvent.setup();
    const sample = createSampleApi({ delay: 0 });
    const editProposal = vi.fn(sample.editProposal);
    renderApp("/proposals/P1", { ...sample, editProposal });
    await user.click(await screen.findByRole("button", { name: "Edit" }));
    const date = screen.getByLabelText("Effective from");
    await user.clear(date);
    await user.type(date, "2027-01-01");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Jan 1, 2027");
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Edit" }));
    expect(editProposal).toHaveBeenCalledTimes(1);
    const [, sent] = editProposal.mock.calls[0]!;
    expect(sent.ends).toEqual([{ id: "PY02-D04-1", effective_to: "2026-12-31" }]);
    expect(sent.adds?.map((a) => [a.effective_from, a.effective_to])).toEqual([["2027-01-01", null], ["2027-01-01", null]]);
  });

  it("approving ends the old rule and clears the affected claims", async () => {
    const api = createSampleApi({ delay: 0 });
    const result = await api.decide("P1", { action: "approve", revision: 0 });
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
    await screen.findByRole("heading", { name: `${proposal.payer.name}, ${proposal.document.title}` });
    return proposal;
  }

  it("shows the message, gaps, notes, checks with a message, edits, the source and the claims", async () => {
    const user = userEvent.setup();
    await withProposal((p) => ({
      message: "No type for that.", unsupported_quotes: ["Weekend personal care modifier"],
      checks: [
        { name: "schema_valid", ok: true, message: null },
        { name: "no_gap", ok: true, message: "PY02-D04-1: no rule" },
        { name: "priority_known", ok: true, message: "D03 is new" },
      ],
      changes: [{
        ...p.changes[0]!, gaps: ["Weekdays: no modifier rule."], notes: [{ text: "Is that right?", quote: "**Weekday** T1019" }],
        edits: [{ label: "Modifier", original: "U3", current: "U9" }],
      }],
    }));
    for (const text of ["Not covered by these rules", "Weekdays: no modifier rule.", "Weekday T1019", "D03 is new", "Sep 1, 2026"]) {
      expect(screen.getByText(text), text).toBeTruthy();
    }
    expect(screen.getByText(/edited by a person/)).toBeTruthy();
    expect(screen.getByText(/A denial code is new/)).toBeTruthy();
    expect(screen.queryByText(/PY02-D04-1: no rule/)).toBeNull();
    const marked = () => [...document.querySelectorAll("mark")].map((m) => m.textContent).join("");
    expect(marked()).toContain("Weekend personal care modifier");
    expect(marked()).toContain("Weekday T1019 continues to use U2.");
    expect(screen.queryByText("C021287")).toBeNull();
    await user.click(screen.getByRole("button", { name: "See the claims" }));
    expect(screen.getByText("C021287")).toBeTruthy();
    expect(screen.getAllByText(/Fix: modifier U2/).length).toBeGreaterThan(0);
  });

  it("several changes: each its own block and Edit, separate dates when they do not line up", async () => {
    const user = userEvent.setup();
    const editProposal = vi.fn<Api["editProposal"]>().mockRejectedValue(new ApiError(409, "decided", "Already approved."));
    await withProposal((p) => ({
      changes: [
        { ...p.changes[0]!, adds: ["PY02-D04-2"], one_date: false, effective_from: null, parts: [
          { ...p.changes[0]!.parts[1]!, kind: "new" },
          { rule_id: "PY02-D04-1", kind: "ended", text: "T1019 needs U2.", label: "", effective_from: null, effective_to: "2026-08-31" },
        ] },
        { ...p.changes[0]!, adds: ["PY02-D04-3"], ends: [], parts: [p.changes[0]!.parts[0]!] },
      ],
    }), { editProposal });
    expect(screen.getByText(/Last day Aug 31, 2026/)).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /^Edit/ })).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: /^Edit: U2/ }));
    const last = screen.getByLabelText("Last day");
    await user.clear(last);
    await user.type(last, "2026-09-15");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Already approved.");
    const [, sent] = editProposal.mock.calls[0]!;
    expect(sent.ends).toEqual([{ id: "PY02-D04-1", effective_to: "2026-09-15" }]);
    expect(sent.adds?.map((a) => [a.id, a.effective_from])).toEqual([["PY02-D04-2", "2026-09-01"]]);
  });

  it("shows bulletin text as text: no HTML, no links", async () => {
    const text = '<script>window.hacked = 1</script> <img src=x onerror="window.hacked = 1"> [go](javascript:alert(1))';
    await withProposal((p) => ({ document: { ...p.document, text }, message: text }));
    expect(screen.getByLabelText("Document text").textContent).toContain("<script>");
    expect(document.querySelector(".page script, .page img, .page a[href^=javascript]")).toBeNull();
  });

  it("a value is edited, shown beside what the AI wrote, and changed back", async () => {
    const user = userEvent.setup();
    renderApp("/proposals/P1");
    const set = async (value: string) => {
      await user.click(await screen.findByRole("button", { name: "Edit" }));
      const modifier = within(screen.getByRole("group", { name: "Weekends" })).getByLabelText("Modifier");
      await user.clear(modifier);
      await user.type(modifier, value);
      await user.click(screen.getByRole("button", { name: "Save" }));
    };
    await set("U9");
    expect((await screen.findByText(/AI wrote/)).textContent).toContain("U3 → U9");
    await set("U3");
    await waitFor(() => expect(screen.queryByText(/AI wrote/)).toBeNull());
  });

  it("the form comes from the settings schema", async () => {
    const user = userEvent.setup();
    const editProposal = vi.fn<Api["editProposal"]>().mockRejectedValue(new ApiError(409, "decided", "Already approved."));
    await withProposal((p) => ({
      adds: [{ ...p.adds[0]!, settings: { days: 45 }, settings_schema: { days: { type: "integer", maximum: 3650 } } }],
      changes: [{ ...p.changes[0]!, adds: ["PY02-D04-2"], fields: ["days"] }],
    }), { editProposal });
    await user.click(screen.getByRole("button", { name: "Edit" }));
    const days = screen.getByLabelText("Days") as HTMLInputElement;
    expect([days.type, days.max]).toEqual(["number", "3650"]);
    expect(document.activeElement).toBe(days);
    await user.clear(days);
    await user.type(days, "60");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Already approved.");
    expect(editProposal).toHaveBeenCalledWith("P1", {
      adds: [{ id: "PY02-D04-2", settings: { days: 60 }, effective_from: "2026-09-01", effective_to: null }],
      ends: [{ id: "PY02-D04-1", effective_to: "2026-08-31" }],
    });
  });

  it("an outdated proposal can only be rejected, and says only that", async () => {
    await withProposal(() => ({
      can_approve: false, affected: null, effect: null,
      checks: [{ name: "up_to_date", ok: false, message: "old" }, { name: "no_conflict", ok: false, message: "x" }],
    }));
    expect(screen.getAllByText("Cannot be approved.")).toHaveLength(1);
    expect(screen.getByText(/rules changed since the AI read this/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Edit" })).toBeNull();
    expect(screen.getByRole("button", { name: "Reject" })).toBeTruthy();
  });

  it("no rule change can only be closed, with a reason", async () => {
    const user = userEvent.setup();
    const decide = vi.fn<Api["decide"]>().mockRejectedValue(new ApiError(409, "decided", "x"));
    await withProposal(() => ({ result: "no_change", adds: [], ends: [], changes: [], affected: null, effect: null, can_approve: false }), { decide });
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Close" }));
    const dialog = screen.getByRole("dialog");
    expect((within(dialog).getByRole("button", { name: "Close" }) as HTMLButtonElement).disabled).toBe(true);
    await user.type(within(dialog).getByLabelText("Reason"), "Nothing new");
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(decide).toHaveBeenCalledWith("P1", { action: "reject", reason: "Nothing new" });
  });

  it("approve sends the revision that is shown", async () => {
    const user = userEvent.setup();
    const decide = vi.fn<Api["decide"]>().mockRejectedValue(new ApiError(409, "changed", "Look at it again."));
    await withProposal(() => ({ revision: 3 }), { decide });
    await user.click(screen.getByRole("button", { name: "Approve" }));
    await screen.findByText("Look at it again.");
    expect(decide).toHaveBeenCalledWith("P1", { action: "approve", revision: 3 });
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
          { version: 2, adds: [], ends: [], approval: { proposal_id: "P1", at: "2026-12-01T10:15:00+00:00", edited: true } },
          { version: 1, adds: rules, ends: [], approval: null },
        ],
      }),
    });
    await screen.findByText("Approved Dec 1, 2026, edited");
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
