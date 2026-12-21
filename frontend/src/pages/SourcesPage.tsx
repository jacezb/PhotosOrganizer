import { Alert, Button, Group, Paper, Stack, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type ResetStep } from "../api/client";
import { FolderBrowserModal } from "../components/FolderBrowserModal";
import { ResetConfirmModal } from "../components/ResetConfirmModal";

export function SourcesPage() {
  const qc = useQueryClient();
  const [path, setPath] = useState("");
  const [browseOpen, setBrowseOpen] = useState(false);
  const [resetStep, setResetStep] = useState<ResetStep | null>(null);
  const sources = useQuery({ queryKey: ["sources"], queryFn: api.listSources });
  const add = useMutation({
    mutationFn: api.addSource,
    onSuccess: () => {
      setPath("");
      qc.invalidateQueries({ queryKey: ["sources"] });
    },
  });
  const remove = useMutation({
    mutationFn: api.removeSource,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sources"] }),
  });
  const scan = useMutation({ mutationFn: () => api.startJob("scan") });
  const nav = useNavigate();

  return (
    <Stack>
      <Title order={2}>Source folders</Title>
      <Text c="dimmed">
        Folders to scan. They are only read: nothing in them is ever modified, moved or deleted.
      </Text>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (path.trim()) add.mutate(path.trim());
        }}
      >
        <Group align="flex-end">
          <TextInput
            label="Folder path"
            placeholder="C:\Users\me\Pictures"
            value={path}
            onChange={(e) => setPath(e.currentTarget.value)}
            style={{ flex: 1 }}
          />
          <Button type="button" variant="default" onClick={() => setBrowseOpen(true)}>
            Browse…
          </Button>
          <Button type="submit" loading={add.isPending}>
            Add folder
          </Button>
        </Group>
      </form>
      {add.error && (
        <Alert color="red" title="Could not add folder">
          {(add.error as Error).message}
        </Alert>
      )}
      {sources.data?.length === 0 && (
        <Text c="dimmed">No folders yet. Add your first photo folder above.</Text>
      )}
      {sources.data && sources.data.length > 0 && (
        <Group>
          <Button
            loading={scan.isPending}
            onClick={() => scan.mutate(undefined, { onSuccess: () => nav("/jobs") })}
          >
            Scan all folders
          </Button>
          <Button variant="light" color="red" onClick={() => setResetStep("scan")}>
            Reset scan
          </Button>
          <Text size="sm" c="dimmed">
            Reads metadata only; safe to repeat (only new or changed files are processed).
          </Text>
        </Group>
      )}
      {scan.error && (
        <Alert color="red" title="Could not start the scan">
          {(scan.error as Error).message}
        </Alert>
      )}
      {sources.data?.map((s) => (
        <Paper key={s.id} withBorder p="sm">
          <Group justify="space-between">
            <Text ff="monospace">{s.path}</Text>
            <Button
              variant="subtle"
              color="red"
              size="xs"
              aria-label={`Remove ${s.path}`}
              onClick={() => remove.mutate(s.id)}
            >
              Remove from list
            </Button>
          </Group>
        </Paper>
      ))}
      <ResetConfirmModal step={resetStep} onClose={() => setResetStep(null)} />
      <FolderBrowserModal
        opened={browseOpen}
        onClose={() => setBrowseOpen(false)}
        onSelect={(selected) => setPath(selected)}
        initialPath={path}
        title="Select source folder"
      />
    </Stack>
  );
}
