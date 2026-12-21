import {
  Alert,
  Button,
  Group,
  Loader,
  Modal,
  NavLink,
  ScrollArea,
  Stack,
  Text,
  TextInput,
} from "@mantine/core";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "../api/client";

export interface FolderBrowserModalProps {
  opened: boolean;
  onClose: () => void;
  onSelect: (path: string) => void;
  initialPath?: string;
  title?: string;
  allowCreate?: boolean;
}

export function FolderBrowserModal({
  opened,
  onClose,
  onSelect,
  initialPath,
  title = "Select folder",
  allowCreate = false,
}: FolderBrowserModalProps) {
  const [browsePath, setBrowsePath] = useState<string>("");
  const [pathInput, setPathInput] = useState<string>("");
  const [newFolderName, setNewFolderName] = useState<string>("");
  const [showNewFolder, setShowNewFolder] = useState(false);

  useEffect(() => {
    if (!opened) return;
    const init = initialPath?.trim() || "";
    setBrowsePath(init);
    setPathInput(init);
    setShowNewFolder(false);
    setNewFolderName("");
  }, [opened, initialPath]);

  const query = useQuery({
    queryKey: ["fs-browse", browsePath],
    queryFn: () => api.browseFs(browsePath || undefined),
    enabled: opened,
    retry: false,
  });

  useEffect(() => {
    if (query.data) {
      setPathInput(query.data.current ?? "");
    }
  }, [query.data]);

  const mkdir = useMutation({
    mutationFn: () => api.mkdirFs(query.data!.current!, newFolderName.trim()),
    onSuccess: (res) => {
      setNewFolderName("");
      setShowNewFolder(false);
      setBrowsePath(res.path);
    },
  });

  const navigateTo = (nextPath: string) => {
    mkdir.reset();
    setBrowsePath(nextPath);
  };

  return (
    <Modal opened={opened} onClose={onClose} title={title} size="lg">
      <Stack gap="sm">
        {query.data && query.data.roots.length > 0 && (
          <Group gap="xs" wrap="wrap">
            {query.data.roots.map((r) => (
              <Button
                key={r.path}
                size="compact-xs"
                variant={query.data?.current === r.path ? "filled" : "light"}
                onClick={() => navigateTo(r.path)}
              >
                {r.label}
              </Button>
            ))}
          </Group>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            navigateTo(pathInput.trim());
          }}
        >
          <Group gap="xs" align="flex-end">
            <Button
              variant="default"
              size="sm"
              disabled={!query.data?.current}
              onClick={() => navigateTo(query.data?.parent ?? "")}
            >
              Up
            </Button>
            <TextInput
              aria-label="Current folder path"
              placeholder="Enter path or pick a drive below"
              value={pathInput}
              onChange={(e) => setPathInput(e.currentTarget.value)}
              style={{ flex: 1 }}
              ff="monospace"
            />
            <Button type="submit" variant="default" size="sm">
              Go
            </Button>
          </Group>
        </form>

        {query.error && (
          <Alert color="red" title="Cannot open folder">
            {(query.error as Error).message}
          </Alert>
        )}

        {allowCreate && query.data?.current && (
          <Group gap="xs" align="flex-end">
            {!showNewFolder ? (
              <Button size="xs" variant="subtle" onClick={() => setShowNewFolder(true)}>
                + New folder
              </Button>
            ) : (
              <>
                <TextInput
                  size="xs"
                  placeholder="New folder name"
                  value={newFolderName}
                  onChange={(e) => setNewFolderName(e.currentTarget.value)}
                  style={{ flex: 1 }}
                />
                <Button
                  size="xs"
                  loading={mkdir.isPending}
                  disabled={!newFolderName.trim()}
                  onClick={() => mkdir.mutate()}
                >
                  Create
                </Button>
                <Button
                  size="xs"
                  variant="default"
                  onClick={() => {
                    setShowNewFolder(false);
                    setNewFolderName("");
                  }}
                >
                  Cancel
                </Button>
              </>
            )}
          </Group>
        )}
        {mkdir.error && (
          <Alert color="red">{(mkdir.error as Error).message}</Alert>
        )}

        <ScrollArea h={280} type="auto" offsetScrollbars>
          {query.isLoading && (
            <Group justify="center" p="md">
              <Loader size="sm" />
            </Group>
          )}
          {!query.isLoading && query.data && query.data.entries.length === 0 && (
            <Text size="sm" c="dimmed" p="sm">
              No subfolders in this directory.
            </Text>
          )}
          {query.data?.entries.map((entry) => (
            <NavLink
              key={entry.path}
              label={entry.name}
              onClick={() => navigateTo(entry.path)}
              style={{ borderRadius: 4 }}
            />
          ))}
        </ScrollArea>

        <Group justify="space-between" mt="xs">
          <Text size="xs" c="dimmed" ff="monospace" truncate style={{ maxWidth: 360 }}>
            {query.data?.current ?? "Select a drive or shortcut"}
          </Text>
          <Group gap="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button
              disabled={!query.data?.current}
              onClick={() => {
                if (query.data?.current) {
                  onSelect(query.data.current);
                  onClose();
                }
              }}
            >
              Select this folder
            </Button>
          </Group>
        </Group>
      </Stack>
    </Modal>
  );
}
