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
  await user.click(screen.getByRole("button", { name: /Next \(S\)/ }));
  expect(await screen.findByRole("button", { name: /Back to previous group/ })).toBeInTheDocument();
});
