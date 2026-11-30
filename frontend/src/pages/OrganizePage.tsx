import {
  Alert,
  Badge,
  Button,
  Checkbox,
  Group,
  Paper,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type OrganizePreview } from "../api/client";

function formatGB(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function OrganizePage() {
  const nav = useNavigate();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.getSettings });
  const [targetDir, setTargetDir] = useState("");
  const [template, setTemplate] = useState("");
  const [excludeSimilar, setExcludeSimilar] = useState(false);
  const [previewData, setPreviewData] = useState<OrganizePreview | null>(null);

  useEffect(() => {
    if (!settings.data) return;
    setTargetDir(settings.data.target_dir ?? "");
    setTemplate(settings.data.folder_template);
  }, [settings.data]);

  const preview = useMutation({
    mutationFn: async () => {
      await api.updateSettings({ target_dir: targetDir, folder_template: template });
      return api.previewOrganize({
        target_dir: targetDir,
        folder_template: template,
        exclude_similar: excludeSimilar,
      });
    },
    onSuccess: (data) => setPreviewData(data),
  });

  const execute = useMutation({
    mutationFn: api.executeOrganize,
    onSuccess: () => nav("/jobs"),
  });

  return (
    <Stack>
      <Title order={2}>Organize &amp; Copy</Title>
      <Text c="dimmed">
        Copies kept photos and videos into your semantic folder structure without duplicates.
        Originals are never modified.
      </Text>

      <TextInput
        label="Target output folder"
        placeholder="D:\OrganizedPhotos"
        value={targetDir}
        onChange={(e) => setTargetDir(e.currentTarget.value)}
      />
      <TextInput
        label="Folder template (default ends with {format})"
        value={template}
        onChange={(e) => setTemplate(e.currentTarget.value)}
      />
      <Checkbox
        label="Exclude 'similar' photos (crops/filters) as well"
        checked={excludeSimilar}
        onChange={(e) => setExcludeSimilar(e.currentTarget.checked)}
      />

      <Group>
        <Button onClick={() => preview.mutate()} loading={preview.isPending} disabled={!targetDir}>
          Preview folder tree
        </Button>
        {previewData && (
          <Button
            color="green"
            disabled={!previewData.enough_space || previewData.file_count === 0}
            onClick={() => execute.mutate()}
            loading={execute.isPending}
          >
            Copy {previewData.file_count} files to target
          </Button>
        )}
      </Group>

      {preview.error && <Alert color="red">{(preview.error as Error).message}</Alert>}

      {previewData && (
        <Stack>
          {!previewData.format_is_last && (
            <Alert color="yellow">
              Template does not end with {"{format}"}. Keeping {"{format}"} last is recommended.
            </Alert>
          )}
          {!previewData.enough_space && (
            <Alert color="red">Not enough free disk space on target drive.</Alert>
          )}
          <Group>
            <Badge size="lg">{previewData.file_count} files to copy</Badge>
            <Badge size="lg" color="orange">
              {previewData.excluded_duplicates} duplicates excluded
            </Badge>
            <Badge size="lg" variant="light">
              Size: {formatGB(previewData.total_bytes)}
            </Badge>
            {previewData.free_bytes !== null && (
              <Badge size="lg" variant="light" color={previewData.enough_space ? "green" : "red"}>
                Free: {formatGB(previewData.free_bytes)}
              </Badge>
            )}
          </Group>

          <Paper withBorder p="sm">
            <Table striped>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Target folder</Table.Th>
                  <Table.Th>Files</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {previewData.folders.map((f) => (
                  <Table.Tr key={f.folder}>
                    <Table.Td ff="monospace">{f.folder}</Table.Td>
                    <Table.Td>{f.count}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Paper>
        </Stack>
      )}
    </Stack>
  );
}
