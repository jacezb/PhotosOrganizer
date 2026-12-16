import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { EventsPage } from "./pages/EventsPage";

let mergedBody: Record<string, unknown> | null = null;
let batchThumbCalls: { ids: number[]; signal?: AbortSignal }[] = [];

beforeEach(() => {
  mergedBody = null;
  batchThumbCalls = [];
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
              source_folders: ["2025/Bergamo"],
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
              source_folders: ["2025/Como"],
            },
          ],
        });
      }
      if (url === "/api/events/merge" && init?.method === "POST") {
        mergedBody = JSON.parse(init.body as string);
        return json({ merged_into: 1, count: 2 });
      }
      if (url.startsWith("/api/events/1?")) {
        const u = new URL(url, "http://localhost");
        const offset = Number(u.searchParams.get("offset") ?? "0");
        if (offset >= 60) {
          return json({
            id: 1,
            name: "Trip A",
            start: "2025-05-01T10:00:00",
            end: "2025-05-01T12:00:00",
            status: "gps",
            location: { country: "Poland", region: null, city: "Krakow", place: null },
            total_members: 130,
            offset,
            limit: 60,
            members: [
              {
                id: 20,
                taken_at: "2025-05-01T11:00:00",
                date_source: "exif",
                media_kind: "photo",
                lat: 50.0,
                lon: 19.9,
                loc_source: "gps",
                country: "Poland",
                region: null,
                city: "Krakow",
                place: null,
                width: 1000,
                height: 800,
                camera: null,
                dup_group_id: null,
                event_group_id: 1,
                thumb_url: "/api/thumbs/20?v=ccc",
                files: [{ path: "C:\\c.jpg", size: 100, kind: "photo" }],
              },
            ],
          });
        }
        return json({
          id: 1,
          name: "Trip A",
          start: "2025-05-01T10:00:00",
          end: "2025-05-01T12:00:00",
          status: "gps",
          location: { country: "Poland", region: null, city: "Krakow", place: null },
          total_members: 130,
          offset: 0,
          limit: 60,
          members: [
            {
              id: 10,
              taken_at: "2025-05-01T10:00:00",
              date_source: "exif",
              media_kind: "photo",
              lat: 50.0,
              lon: 19.9,
              loc_source: "gps",
              country: "Poland",
              region: null,
              city: "Krakow",
              place: null,
              width: 1000,
              height: 800,
              camera: null,
              dup_group_id: null,
              event_group_id: 1,
              thumb_url: "/api/thumbs/10?v=aaa",
              files: [{ path: "C:\\a.jpg", size: 100, kind: "photo" }],
            },
            {
              id: 11,
              taken_at: "2025-05-01T10:05:00",
              date_source: "exif",
              media_kind: "photo",
              lat: 50.0,
              lon: 19.9,
              loc_source: "gps",
              country: "Poland",
              region: null,
              city: "Krakow",
              place: null,
              width: 1000,
              height: 800,
              camera: null,
              dup_group_id: null,
              event_group_id: 1,
              thumb_url: "/api/thumbs/11?v=bbb",
              files: [{ path: "C:\\b.jpg", size: 100, kind: "photo" }],
            },
          ],
        });
      }
      if (url === "/api/thumbs/batch" && init?.method === "POST") {
        const body = JSON.parse(init.body as string) as { asset_ids: number[] };
        batchThumbCalls.push({ ids: body.asset_ids, signal: init.signal ?? undefined });
        return json({
          thumbs: {
            "10": "data:image/jpeg;base64,AAA",
            "11": "data:image/jpeg;base64,BBB",
            "20": "data:image/jpeg;base64,CCC",
          },
        });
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
  expect(screen.getByText("2025/Bergamo")).toBeInTheDocument();
  expect(screen.getByText("2025/Como")).toBeInTheDocument();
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

  // Pick Trip B's name in the merge modal and confirm
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByLabelText("Trip B (2 item(s))"));
  await user.click(within(dialog).getByRole("button", { name: "Merge 2 groups" }));
  await waitFor(() =>
    expect(mergedBody).toEqual({ group_ids: [1, 2], target_group_id: 2, name: "Trip B" }),
  );
});

test("Inspect / Split loads thumbnails via POST /api/thumbs/batch", async () => {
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
  const inspectButtons = screen.getAllByRole("button", { name: "Inspect / Split" });
  await user.click(inspectButtons[0]);

  const dialog = await screen.findByRole("dialog");
  const img11 = await within(dialog).findByAltText("asset 11");
  expect(img11).toHaveAttribute("src", "data:image/jpeg;base64,BBB");
  expect(batchThumbCalls[0]?.ids).toEqual([10, 11]);
  expect(batchThumbCalls[0]?.signal).toBeInstanceOf(AbortSignal);

  // Jump directly to page 3 via Pagination
  await user.click(within(dialog).getByRole("button", { name: "3" }));
  const img20 = await within(dialog).findByAltText("asset 20");
  expect(img20).toHaveAttribute("src", "data:image/jpeg;base64,CCC");
  expect(batchThumbCalls[0]?.signal?.aborted).toBe(true);
});
