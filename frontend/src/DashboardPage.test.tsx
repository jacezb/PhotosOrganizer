import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { DashboardPage } from "./pages/DashboardPage";

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url === "/api/sources") return new Response(JSON.stringify([{ id: 1, path: "C:\\p" }]));
      if (url === "/api/stats") {
        return new Response(
          JSON.stringify({ assets: 12, pending_duplicate_groups: 2, with_gps: 8, event_groups: 0 }),
        );
      }
      if (url === "/api/llm/estimate") {
        return new Response(JSON.stringify({ pending_groups: 1 }));
      }
      return new Response(JSON.stringify({}));
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

test("dashboard shows counts and next recommended action", async () => {
  render(
    <MantineProvider>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  );
  expect(await screen.findByText("12")).toBeInTheDocument();
  expect(screen.getByText(/Review 2 pending duplicate group/)).toBeInTheDocument();
});

test("dashboard reset all progress opens modal and calls reset API", async () => {
  const fetchMock = vi.fn(async (url: string) => {
    if (url === "/api/sources") return new Response(JSON.stringify([{ id: 1, path: "C:\\p" }]));
    if (url === "/api/stats") {
      return new Response(
        JSON.stringify({ assets: 12, pending_duplicate_groups: 0, with_gps: 8, event_groups: 1 }),
      );
    }
    if (url === "/api/llm/estimate") return new Response(JSON.stringify({ pending_groups: 0 }));
    if (url === "/api/reset/all") return new Response(JSON.stringify({ step: "all" }));
    return new Response(JSON.stringify({}));
  });
  vi.stubGlobal("fetch", fetchMock);

  render(
    <MantineProvider>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  );

  fireEvent.click(await screen.findByRole("button", { name: "Reset all progress" }));
  const confirmBtn = await screen.findByRole("button", { name: "Reset everything" });
  fireEvent.click(confirmBtn);

  await waitFor(() =>
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/reset/all",
      expect.objectContaining({ method: "POST" }),
    ),
  );
});
