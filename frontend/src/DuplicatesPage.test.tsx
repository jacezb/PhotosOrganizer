import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { DuplicatesPage } from "./pages/DuplicatesPage";

let resolvedCalled = false;

let lastResolveBody: Record<string, unknown> | null = null;

beforeEach(() => {
  resolvedCalled = false;
  lastResolveBody = null;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const json = (body: unknown, status = 200) =>
        new Response(JSON.stringify(body), { status });
      if (url === "/api/duplicates/1") {
        return json({
          id: 1,
          kind: "different_resolution",
          status: "manual",
          kept_asset_id: 10,
          kept_asset_ids: [10],
          suggested_asset_id: 10,
          rule_id: null,
          members: [
            {
              id: 10,
              taken_at: "2024-07-12T10:15:00",
              date_source: "exif",
              media_kind: "photo",
              lat: 50.0,
              lon: 19.9,
              loc_source: "gps",
              country: null,
              region: null,
              city: null,
              place: null,
              width: 1600,
              height: 1200,
              camera: "PENTAX K-1",
              dup_group_id: 1,
              event_group_id: null,
              files: [{ path: "C:\\photos\\orig.jpg", size: 500000, kind: "photo" }],
            },
            {
              id: 11,
              taken_at: "2024-07-12T10:15:00",
              date_source: "exif",
              media_kind: "photo",
              lat: null,
              lon: null,
              loc_source: null,
              country: null,
              region: null,
              city: null,
              place: null,
              width: 800,
              height: 600,
              camera: "PENTAX K-1",
              dup_group_id: 1,
              event_group_id: null,
              files: [{ path: "C:\\photos\\small.jpg", size: 100000, kind: "photo" }],
            },
          ],
        });
      }
      if (url.startsWith("/api/duplicates?") && (!init || !init.method)) {
        const u = new URL(url, "http://localhost");
        const st = u.searchParams.get("status");
        if (st === "auto") {
          return json({
            total: 2,
            items: [
              {
                id: 10,
                kind: "exact_binary",
                status: "auto",
                kept_asset_id: 100,
                kept_asset_ids: [100],
                suggested_asset_id: 100,
                rule_id: 1,
                members: [
                  {
                    id: 100,
                    taken_at: "2024-08-01T12:00:00",
                    date_source: "exif",
                    media_kind: "photo",
                    lat: null,
                    lon: null,
                    loc_source: null,
                    country: null,
                    region: null,
                    city: null,
                    place: null,
                    width: 2000,
                    height: 1500,
                    camera: null,
                    dup_group_id: 10,
                    event_group_id: null,
                    files: [{ path: "C:\\photos\\auto1_a.jpg", size: 200000, kind: "photo" }],
                  },
                  {
                    id: 101,
                    taken_at: "2024-08-01T12:00:00",
                    date_source: "exif",
                    media_kind: "photo",
                    lat: null,
                    lon: null,
                    loc_source: null,
                    country: null,
                    region: null,
                    city: null,
                    place: null,
                    width: 2000,
                    height: 1500,
                    camera: null,
                    dup_group_id: 10,
                    event_group_id: null,
                    files: [{ path: "C:\\photos\\auto1_b.jpg", size: 200000, kind: "photo" }],
                  },
                ],
              },
              {
                id: 11,
                kind: "exact_binary",
                status: "auto",
                kept_asset_id: 102,
                kept_asset_ids: [102],
                suggested_asset_id: 102,
                rule_id: 1,
                members: [
                  {
                    id: 102,
                    taken_at: "2024-08-02T12:00:00",
                    date_source: "exif",
                    media_kind: "photo",
                    lat: null,
                    lon: null,
                    loc_source: null,
                    country: null,
                    region: null,
                    city: null,
                    place: null,
                    width: 2000,
                    height: 1500,
                    camera: null,
                    dup_group_id: 11,
                    event_group_id: null,
                    files: [{ path: "C:\\photos\\auto2_a.jpg", size: 200000, kind: "photo" }],
                  },
                  {
                    id: 103,
                    taken_at: "2024-08-02T12:00:00",
                    date_source: "exif",
                    media_kind: "photo",
                    lat: null,
                    lon: null,
                    loc_source: null,
                    country: null,
                    region: null,
                    city: null,
                    place: null,
                    width: 2000,
                    height: 1500,
                    camera: null,
                    dup_group_id: 11,
                    event_group_id: null,
                    files: [{ path: "C:\\photos\\auto2_b.jpg", size: 200000, kind: "photo" }],
                  },
                ],
              },
            ],
          });
        }
        return json({
          total: resolvedCalled ? 0 : 1,
          items: resolvedCalled
            ? []
            : [
                {
                  id: 1,
                  kind: "different_resolution",
                  status: "pending",
                  kept_asset_id: null,
                  kept_asset_ids: [],
                  suggested_asset_id: 10,
                  rule_id: null,
                  members: [
                    {
                      id: 10,
                      taken_at: "2024-07-12T10:15:00",
                      date_source: "exif",
                      media_kind: "photo",
                      lat: 50.0,
                      lon: 19.9,
                      loc_source: "gps",
                      country: null,
                      region: null,
                      city: null,
                      place: null,
                      width: 1600,
                      height: 1200,
                      camera: "PENTAX K-1",
                      dup_group_id: 1,
                      event_group_id: null,
                      files: [{ path: "C:\\photos\\orig.jpg", size: 500000, kind: "photo" }],
                    },
                    {
                      id: 11,
                      taken_at: "2024-07-12T10:15:00",
                      date_source: "exif",
                      media_kind: "photo",
                      lat: null,
                      lon: null,
                      loc_source: null,
                      country: null,
                      region: null,
                      city: null,
                      place: null,
                      width: 800,
                      height: 600,
                      camera: "PENTAX K-1",
                      dup_group_id: 1,
                      event_group_id: null,
                      files: [{ path: "C:\\photos\\small.jpg", size: 100000, kind: "photo" }],
                    },
                  ],
                },
              ],
        });
      }
      if (url.endsWith("/resolve")) {
        resolvedCalled = true;
        lastResolveBody = JSON.parse(init?.body as string);
        return json({ status: "manual", rule_id: null, auto_resolved: 0 });
      }
      if (url === "/api/rules") return json([]);
      if (url === "/api/settings") {
        return json({
          dedup: {
            enabled_criteria: ["exact_binary", "different_format", "different_resolution"],
          },
        });
      }
      return json({});
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

test("renders duplicate group and confirms suggested keeper", async () => {
  const user = userEvent.setup();
  render(
    <MantineProvider>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <DuplicatesPage />
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  );
  expect(await screen.findByText("1600×1200 · 488.3 KB")).toBeInTheDocument();
  expect(screen.getByText("Suggested")).toBeInTheDocument();
  // Toggle second copy too so both are kept
  await user.click(screen.getByText("C:\\photos\\small.jpg"));
  await user.click(screen.getByRole("button", { name: /Keep selected \(2\)/ }));
  await waitFor(() => expect(resolvedCalled).toBe(true));
  expect(lastResolveBody?.kept_asset_ids).toEqual([10, 11]);
});

test("can skip all photos in a duplicate group", async () => {
  const user = userEvent.setup();
  render(
    <MantineProvider>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <DuplicatesPage />
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  );
  expect(await screen.findByText("1600×1200 · 488.3 KB")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Skip all" }));
  await waitFor(() => expect(resolvedCalled).toBe(true));
  expect(lastResolveBody?.kept_asset_ids).toEqual([]);

  // Can go back to the previously resolved group and step forward again
  await user.click(await screen.findByRole("button", { name: /Back to previous group/ }));
  expect(await screen.findByText("History 1 / 1")).toBeInTheDocument();

  // Verify "Back to queue" is positioned to the left of Previous and Next
  const backToQueue = screen.getByRole("button", { name: "Back to queue" });
  const prevBtn = screen.getByRole("button", { name: /Previous \(P\)/ });
  const nextBtn = screen.getByRole("button", { name: /Next \(S\)/ });
  expect(backToQueue.compareDocumentPosition(prevBtn) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(prevBtn.compareDocumentPosition(nextBtn) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

  await user.click(nextBtn);
  expect(await screen.findByRole("button", { name: /Back to previous group/ })).toBeInTheDocument();
});

test("Previous/Next in Auto-resolved stays within auto-resolved list instead of jumping to manual history", async () => {
  const user = userEvent.setup();
  render(
    <MantineProvider>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <DuplicatesPage />
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  );

  // Resolve a pending group so it enters pending history (#1)
  expect(await screen.findByText("1600×1200 · 488.3 KB")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /Keep selected/ }));
  await waitFor(() => expect(resolvedCalled).toBe(true));

  // Switch to Auto-resolved tab
  await user.click(screen.getByRole("radio", { name: "Auto-resolved" }));
  expect(await screen.findByText("Group 1 of 2 (#10)")).toBeInTheDocument();

  // Move Next -> Group #11, then Previous -> Group #10 (not #1 from pending/manual history)
  await user.click(screen.getByRole("button", { name: /Next \(S\)/ }));
  expect(await screen.findByText("Group 2 of 2 (#11)")).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: /Previous \(P\)/ }));
  expect(await screen.findByText("Group 1 of 2 (#10)")).toBeInTheDocument();
});
