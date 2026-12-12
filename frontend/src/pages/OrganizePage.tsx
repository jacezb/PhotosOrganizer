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
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type OrganizePreview } from "../api/client";

function formatGB(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function OrganizePage() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.getSettings });
  const [targetDir, setTargetDir] = useState("");
  const [template, setTemplate] = useState("");
  const [renameFiles, setRenameFiles] = useState(false);
  const [filenameTemplate, setFilenameTemplate] = useState(
    "{date_compact}_{time_compact}_{country}_{city|event_name|place}_{orig_stem}",
  );
  const [useSourcePath, setUseSourcePath] = useState(false);
  const [showLabels, setShowLabels] = useState(false);
  const [previewData, setPreviewData] = useState<OrganizePreview | null>(null);

  const pathLabels = useQuery({
    queryKey: ["path-labels"],
    queryFn: api.listPathLabels,
    enabled: useSourcePath && showLabels,
  });

  useEffect(() => {
    if (!settings.data) return;
    setTargetDir(settings.data.target_dir ?? "");
    setTemplate(settings.data.folder_template);
    setRenameFiles(settings.data.rename_files);
    setFilenameTemplate(settings.data.filename_template);
    setUseSourcePath(settings.data.use_source_path_context);
  }, [settings.data]);

  const preview = useMutation({
    mutationFn: async () => {
      await api.updateSettings({
        target_dir: targetDir,
        folder_template: template,
        rename_files: renameFiles,
        filename_template: filenameTemplate,
        use_source_path_context: useSourcePath,
      });
      return api.previewOrganize({
        target_dir: targetDir,
        folder_template: template,
        rename_files: renameFiles,
        filename_template: filenameTemplate,
        use_source_path_context: useSourcePath,
      });
    },
    onSuccess: (data) => setPreviewData(data),
  });

  const runPathLabels = useMutation({
    mutationFn: async () => {
      await api.updateSettings({ use_source_path_context: true });
      return api.startJob("path_labels");
    },
    onSuccess: () => nav("/jobs"),
  });

  const editLabel = useMutation({
    mutationFn: (args: { rel_dir: string; label: string | null }) =>
      api.updatePathLabel(args.rel_dir, args.label),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["path-labels"] }),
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
        label="Rename copied files with chronological + place convention (originals untouched)"
        checked={renameFiles}
        onChange={(e) => setRenameFiles(e.currentTarget.checked)}
      />
      {renameFiles && (
        <TextInput
          label="Filename pattern (without extension)"
          value={filenameTemplate}
          onChange={(e) => setFilenameTemplate(e.currentTarget.value)}
        />
      )}
      <Checkbox
        label="Use LLM to extract meaningful parts of source paths into destination folders"
        checked={useSourcePath}
        onChange={(e) => setUseSourcePath(e.currentTarget.checked)}
      />

      {useSourcePath && (
        <Group>
          <Button
            variant="light"
            onClick={() => runPathLabels.mutate()}
            loading={runPathLabels.isPending}
          >
            Extract source-path labels (AI)
          </Button>
          <Button variant="subtle" onClick={() => setShowLabels((v) => !v)}>
            {showLabels ? "Hide extracted labels" : "Review / edit extracted labels"}
          </Button>
        </Group>
      )}

      {useSourcePath && showLabels && pathLabels.data && (
        <Paper withBorder p="sm">
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Source folder</Table.Th>
                <Table.Th>Files</Table.Th>
                <Table.Th>Extracted label (empty = none)</Table.Th>
                <Table.Th>Origin</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {pathLabels.data.map((row) => (
                <Table.Tr key={row.rel_dir}>
                  <Table.Td ff="monospace">{row.rel_dir}</Table.Td>
                  <Table.Td>{row.file_count}</Table.Td>
                  <Table.Td>
                    <TextInput
                      size="xs"
                      defaultValue={row.label ?? ""}
                      placeholder="None (skipped)"
                      onBlur={(e) => {
                        const val = e.currentTarget.value.trim() || null;
                        if (val !== (row.label ?? null)) {
                          editLabel.mutate({ rel_dir: row.rel_dir, label: val });
                        }
                      }}
                    />
                  </Table.Td>
                  <Table.Td>
                    <Badge size="xs" variant="light">
                      {row.origin}
                    </Badge>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Paper>
      )}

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

          {previewData.sample_files && previewData.sample_files.length > 0 && (
            <Paper withBorder p="sm">
              <Text size="sm" fw={500} mb={4}>
                Sample output paths
              </Text>
              {previewData.sample_files.map((p) => (
                <Text key={p} size="xs" ff="monospace">
                  {p}
                </Text>
              ))}
            </Paper>
          )}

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
