import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createSampleApi } from "../api/sample/sampleApi";
import { App } from "../App";
import { ApiProvider } from "../lib/api";
import { ask, type Answer, type Message, type Ref } from "./ask";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const ref = (kind: Ref["kind"], id: string, more: Partial<Ref> = {}): Ref => ({ kind, id, label: id, payer_id: "PY02", document_id: null, ...more });
const CLAIM = ref("claim", "C020691");
const RULE = ref("rule", "PY02-D04-2", { document_id: "PY02_harbor_bulletin_2026-08" });
const says = (text: string, more: Partial<Answer> = {}): Answer => ({ text, sources: [], links: [], ...more });

type Reply = Answer | Promise<Answer> | { status: number; message: string };
let sent: { messages: Message[]; claim_id: string | null }[] = [];
function server(...replies: Reply[]) {
  sent = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    expect(url).toBe("/api/assistant");
    sent.push(JSON.parse(init.body as string));
    const reply = await (replies.length > 1 ? replies.shift()! : replies[0]!);
    return "status" in reply
      ? { ok: false, status: reply.status, json: async () => ({ error: { code: "x", message: reply.message } }) }
      : { ok: true, json: async () => reply };
  }));
}

const seen = { url: "" };
function Spy() {
  const { pathname, search } = useLocation();
  useEffect(() => { seen.url = pathname + search; });
  return null;
}

async function openAt(url: string) {
  const user = userEvent.setup();
  render(
    <ApiProvider api={createSampleApi({ delay: 0 })}>
      <MemoryRouter initialEntries={[url]}><App /><Spy /></MemoryRouter>
    </ApiProvider>,
  );
  await user.click(screen.getByRole("button", { name: "Ask a question" }));
  return user;
}

const panel = () => screen.getByRole("dialog", { name: "Assistant" });

describe("assistant", () => {
  it("opens on every page with three examples", async () => {
    server(says("ok"));
    for (const url of ["/claims", "/payers", "/documents/PY02_harbor_bulletin_2026-08", "/nowhere"]) {
      await openAt(url);
      expect(within(panel()).getAllByRole("button", { name: /\?$/ })).toHaveLength(3);
      cleanup();
    }
  });

  it("asks an example, shows the answer with links and sources, and keeps the list's filters", async () => {
    server(says("C020691 breaks PY02-D04-2.", { links: [CLAIM, RULE], sources: [CLAIM, RULE, ref("search", "q", { label: "2 claims: code=D04" })] }));
    const user = await openAt("/claims?payer=PY02");
    await user.click(screen.getByRole("button", { name: "Why would C020691 be denied?" }));
    const [link] = await within(panel()).findAllByRole("link", { name: "C020691" });
    expect(within(panel()).getAllByRole("link", { name: "PY02-D04-2" })[0]!.getAttribute("href"))
      .toBe("/documents/PY02_harbor_bulletin_2026-08?rule=PY02-D04-2");
    expect(within(panel()).getByText("2 claims: code=D04").tagName).toBe("SPAN");
    expect(sent[0]).toEqual({ messages: [{ role: "user", text: "Why would C020691 be denied?" }], claim_id: null });
    await user.click(link!);
    expect(seen.url).toBe("/claims?payer=PY02&claim=C020691");
    expect(await screen.findByRole("dialog", { name: "Claim C020691" })).toBeTruthy();
  });

  it("knows the open claim and sends the conversation", async () => {
    server(says("Wrong modifier."), says("Accept U2."));
    const user = await openAt("/claims?claim=C020441");
    expect(within(panel()).getByText("C020441")).toBeTruthy();
    await user.keyboard("Why this claim?{Enter}");
    await screen.findByText("Wrong modifier.");
    await user.keyboard("How do I fix it?{Enter}");
    await screen.findByText("Accept U2.");
    expect(sent[1]).toEqual({
      claim_id: "C020441",
      messages: [
        { role: "user", text: "Why this claim?" },
        { role: "assistant", text: "Wrong modifier." },
        { role: "user", text: "How do I fix it?" },
      ],
    });
  });

  it("never renders HTML or links the model wrote", async () => {
    const text = '<img src=x onerror="alert(1)"> [here](javascript:alert(1)) <a href="https://x.test">go</a>\n- **one** C999999\n- two';
    server(says(text));
    const user = await openAt("/payers");
    await user.keyboard("Hi{Enter}");
    await screen.findByText("two");
    expect(panel().querySelectorAll("img, a, script")).toHaveLength(0);
    expect(panel().textContent).toContain('<img src=x onerror="alert(1)"> [here](javascript:alert(1))');
    expect(panel().querySelector("li strong")!.textContent).toBe("one");
  });

  it("links whole ids only", async () => {
    server(says("XC020691 C0206911 C020691-D04 (C020691).", { links: [CLAIM] }));
    const user = await openAt("/payers");
    await user.keyboard("Hi{Enter}");
    await waitFor(() => expect(within(panel()).getAllByRole("link")).toHaveLength(1));
  });

  it("shows an error and keeps the question", async () => {
    server({ status: 503, message: "The AI has no API key." });
    const user = await openAt("/claims");
    await user.keyboard("Hello{Enter}");
    expect((await screen.findByRole("alert")).textContent).toContain("no API key");
    expect((within(panel()).getByLabelText("Question") as HTMLTextAreaElement).value).toBe("Hello");
  });

  it("a new chat drops an answer that is still on its way", async () => {
    let arrive: (answer: Answer) => void = () => {};
    server(new Promise<Answer>((resolve) => { arrive = resolve; }));
    const user = await openAt("/claims");
    await user.keyboard("Hello{Enter}");
    expect(await within(panel()).findByText("Looking up…")).toBeTruthy();
    await user.click(within(panel()).getByRole("button", { name: "New chat" }));
    arrive(says("Too late"));
    await new Promise((r) => setTimeout(r, 10));
    expect(screen.queryByText("Too late")).toBeNull();
    expect(screen.queryByText("Looking up…")).toBeNull();
    expect(within(panel()).getAllByRole("button", { name: /\?$/ })).toHaveLength(3);
  });

  it("stop drops the answer and gives the question back", async () => {
    let arrive: (answer: Answer) => void = () => {};
    server(new Promise<Answer>((resolve) => { arrive = resolve; }));
    const user = await openAt("/claims");
    await user.keyboard("Hello{Enter}");
    await user.click(await within(panel()).findByRole("button", { name: "Stop" }));
    arrive(says("Too late"));
    await new Promise((r) => setTimeout(r, 10));
    expect(screen.queryByText("Too late")).toBeNull();
    expect((within(panel()).getByLabelText("Question") as HTMLTextAreaElement).value).toBe("Hello");
  });

  it("Escape closes it, gives focus back, and the conversation is still there", async () => {
    server(says("An answer."));
    const user = await openAt("/claims");
    expect(document.activeElement).toBe(within(panel()).getByLabelText("Question"));
    await user.keyboard("Hello{Enter}");
    await screen.findByText("An answer.");
    await user.keyboard("{Escape}");
    const button = screen.getByRole("button", { name: "Ask a question" });
    expect(document.activeElement).toBe(button);
    await user.keyboard("{Enter}");
    expect(screen.getByText("An answer.")).toBeTruthy();
  });

  it("is reachable from inside an open claim, and Escape in it leaves the claim open", async () => {
    server(says("ok"));
    const user = await openAt("/claims?claim=C020441");
    await user.keyboard("{Escape}");
    const drawer = await screen.findByRole("dialog", { name: "Claim C020441" });
    within(drawer).getByRole("button", { name: "Ask about this claim" }).focus();
    await user.keyboard("{Enter}");
    expect(document.activeElement).toBe(within(panel()).getByLabelText("Question"));
    await user.keyboard("{Escape}");
    expect(screen.getByRole("dialog", { name: "Claim C020441" })).toBeTruthy();
    expect(screen.queryByRole("dialog", { name: "Assistant" })).toBeNull();
  });

  it("sends a long conversation from a question to a question, within the limit", async () => {
    server(says("ok"));
    const long = Array.from({ length: 41 }, (_, i): Message => ({ role: i % 2 ? "assistant" : "user", text: "x".repeat(9000) }));
    await ask(long, null);
    const { messages } = sent[0]!;
    expect(messages).toHaveLength(19);
    expect([messages[0]!.role, messages[18]!.role, messages[0]!.text.length]).toEqual(["user", "user", 8000]);
  });
});
