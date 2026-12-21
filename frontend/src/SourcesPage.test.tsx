import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { SourcesPage } from "./pages/SourcesPage";

let sources: { id: number; path: string }[] = [];

beforeEach(() => {
  sources = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const json = (body: unknown, status = 200) =>
        new Response(status === 204 ? null : JSON.stringify(body), { status });
      if (url.startsWith("/api/fs/browse")) {
        const u = new URL(url, "http://localhost");
        const p = u.searchParams.get("path");
        if (!p) {
          return json({
            current: null,
            parent: null,
            roots: [{ label: "C:", path: "C:\\" }],
            entries: [{ name: "C:", path: "C:\\" }],
          });
        }
        return json({
          current: p,
          parent: p === "C:\\" ? null : "C:\\",
          roots: [{ label: "C:", path: "C:\\" }],
          entries: p === "C:\\" ? [{ name: "Pictures", path: "C:\\Pictures" }] : [],
        });
      }
      if (init?.method === "POST") {
        const { path } = JSON.parse(init.body as string);
        if (path === "bad") return json({ detail: "Folder does not exist" }, 422);
        const s = { id: sources.length + 1, path };
        sources.push(s);
        return json(s, 201);
      }
      if (init?.method === "DELETE") {
        sources = [];
        return json(null, 204);
      }
      return json(sources);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderPage() {
  return render(
    <MantineProvider>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <SourcesPage />
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  );
}

test("shows empty state, adds and removes a source", async () => {
  const user = userEvent.setup();
  renderPage();
  expect(await screen.findByText(/No folders yet/)).toBeInTheDocument();

  await user.type(screen.getByLabelText("Folder path"), "C:\\photos");
  await user.click(screen.getByRole("button", { name: "Add folder" }));
  expect(await screen.findByText("C:\\photos")).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: /Remove/ }));
  await waitFor(() => expect(screen.queryByText("C:\\photos")).not.toBeInTheDocument());
});

test("shows the server error when the folder is rejected", async () => {
  const user = userEvent.setup();
  renderPage();
  await user.type(await screen.findByLabelText("Folder path"), "bad");
  await user.click(screen.getByRole("button", { name: "Add folder" }));
  expect(await screen.findByText("Folder does not exist")).toBeInTheDocument();
});

test("browses filesystem and selects a folder into the input", async () => {
  const user = userEvent.setup();
  renderPage();
  await user.click(await screen.findByRole("button", { name: "Browse…" }));
  await user.click(await screen.findByRole("button", { name: "C:" }));
  await user.click(await screen.findByText("Pictures"));
  await user.click(screen.getByRole("button", { name: "Select this folder" }));
  expect(screen.getByLabelText("Folder path")).toHaveValue("C:\\Pictures");
});
