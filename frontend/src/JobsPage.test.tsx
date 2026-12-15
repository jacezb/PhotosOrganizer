import { MantineProvider } from "@mantine/core";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { JobsPage } from "./pages/JobsPage";

class FakeEventSource {
  static instance: FakeEventSource | null = null;
  onmessage: ((e: MessageEvent) => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(_url: string) {
    FakeEventSource.instance = this;
  }
  close() {}
}

beforeEach(() => {
  FakeEventSource.instance = null;
  vi.stubGlobal("EventSource", FakeEventSource);
});

afterEach(() => vi.unstubAllGlobals());

test("failed job shows Restart button and calls restart API", async () => {
  const fetchMock = vi.fn(async () =>
    new Response(JSON.stringify({ id: 2, kind: "llm", restarted_from: 1 }), { status: 202 }),
  );
  vi.stubGlobal("fetch", fetchMock);

  render(
    <MantineProvider>
      <JobsPage />
    </MantineProvider>,
  );

  act(() => {
    FakeEventSource.instance?.onmessage?.({
      data: JSON.stringify([
        { id: 1, kind: "llm", status: "failed", done: 1, total: 5, current: null, error: "API error" },
        { id: 3, kind: "scan", status: "done", done: 10, total: 10, current: null, error: null },
      ]),
    } as MessageEvent);
  });

  const btn = await screen.findByRole("button", { name: "Restart" });
  expect(screen.getAllByRole("button", { name: "Restart" })).toHaveLength(1);
  fireEvent.click(btn);

  await waitFor(() =>
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/jobs/1/restart",
      expect.objectContaining({ method: "POST" }),
    ),
  );
});
