import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { EventsPage } from "./pages/EventsPage";

let mergedBody: Record<string, unknown> | null = null;

beforeEach(() => {
  mergedBody = null;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const json = (body: unknown, status = 200) =>
        new Response(JSON.stringify(body), { status });
      if (url === "/api/settings") {
        return json({
          grouping: { max_gap_days: 3, group_by_meaningful_folder: true },
        });
      }
      if (url === "/api/llm/estimate") {
        return json({ pending_groups: 0, requests_planned: 0, provider: "gemini", model: "gemini" });
      }
      if (url.startsWith("/api/events?")) {
        return json({
          total: 2,
          items: [
            {
              id: 1,
              name: "Trip A",
              start: "2025-05-01T10:00:00",
              end: "2025-05-01T12:00:00",
              status: "gps",
              location: { country: "Poland", region: null, city: "Krakow", place: null },
              count: 3,
              has_gps: true,
              cover_asset_ids: [10],
              loc_sources: ["gps"],
            },
            {
              id: 2,
              name: "Trip B",
              start: "2025-05-02T10:00:00",
              end: "2025-05-02T12:00:00",
              status: "gps",
              location: { country: "Poland", region: null, city: "Krakow", place: null },
              count: 2,
              has_gps: true,
              cover_asset_ids: [20],
              loc_sources: ["gps"],
            },
          ],
        });
      }
      if (url === "/api/events/merge" && init?.method === "POST") {
        mergedBody = JSON.parse(init.body as string);
        return json({ merged_into: 1, count: 2 });
      }
      return json({});
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

test("floating Merge selected and Clear bar appears on selection, merges, and clears", async () => {
  const user = userEvent.setup();
  render(
    <MantineProvider>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <EventsPage />
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  );

  expect(await screen.findByText("Trip A")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Merge selected/ })).not.toBeInTheDocument();

  await user.click(screen.getByLabelText("Trip A"));
  const mergeBtn = await screen.findByRole("button", { name: "Merge selected (1)" });
  expect(mergeBtn).toBeDisabled();

  await user.click(screen.getByLabelText("Trip B"));
  const mergeBtn2 = await screen.findByRole("button", { name: "Merge selected (2)" });
  expect(mergeBtn2).toBeEnabled();

  await user.click(screen.getByRole("button", { name: "Clear" }));
  expect(screen.queryByRole("button", { name: /Merge selected/ })).not.toBeInTheDocument();

  await user.click(screen.getByLabelText("Trip A"));
  await user.click(screen.getByLabelText("Trip B"));
  await user.click(await screen.findByRole("button", { name: "Merge selected (2)" }));
  await waitFor(() => expect(mergedBody).toEqual({ group_ids: [1, 2] }));
});
