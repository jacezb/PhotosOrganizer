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
import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useEffect, useState, useSyncExternalStore } from "react";
import { useNavigate } from "react-router-dom";
import { api, type OrganizePreview, type ResetStep } from "../api/client";
import { FolderBrowserModal } from "../components/FolderBrowserModal";
import { FolderTreePreview } from "../components/FolderTreePreview";
import { ResetConfirmModal } from "../components/ResetConfirmModal";
import {
  FALLBACK_DEFAULT_FILENAME_TEMPLATE,
  FALLBACK_DEFAULT_FOLDER_TEMPLATE,
  TemplateHelp,
  toggleSourceContextInTemplate,
} from "../components/TemplateHelp";

type PreviewState = { isPending: boolean; error: string | null };
let previewState: PreviewState = { isPending: false, error: null };
const previewListeners = new Set<() => void>();

function setPreviewState(next: PreviewState) {
  previewState = next;
  previewListeners.forEach((fn) => fn());
}

function subscribePreview(fn: () => void) {
  previewListeners.add(fn);
  return () => previewListeners.delete(fn);
}

function getPreviewSnapshot() {
  return previewState;
}

async function runOrganizePreview(
  qc: QueryClient,
  params: {
    target_dir: string;
    folder_template: string;
    rename_files: boolean;
    filename_template: string;
    use_source_path_context: boolean;
  },
) {
  if (previewState.isPending) return;
  setPreviewState({ isPending: true, error: null });
  try {
    await api.updateSettings(params);
    const data = await api.previewOrganize(params);
    qc.setQueryData(["organize-preview"], data);
    setPreviewState({ isPending: false, error: null });
  } catch (err: unknown) {
    setPreviewState({
      isPending: false,
      error: err instanceof Error ? err.message : "Failed to preview folder tree",
    });
  }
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
  const [browseOpen, setBrowseOpen] = useState(false);
  const [resetStep, setResetStep] = useState<ResetStep | null>(null);

  const previewQuery = useQuery<OrganizePreview | null>({
    queryKey: ["organize-preview"],
    queryFn: () => qc.getQueryData<OrganizePreview>(["organize-preview"]) ?? null,
    enabled: false,
    staleTime: Infinity,
  });
  const previewData = previewQuery.data ?? null;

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

  const { isPending: previewPending, error: previewError } = useSyncExternalStore(
    subscribePreview,
    getPreviewSnapshot,
  );

  const handlePreview = () => {
    void runOrganizePreview(qc, {
      target_dir: targetDir,
      folder_template: template,
      rename_files: renameFiles,
      filename_template: filenameTemplate,
      use_source_path_context: useSourcePath,
    });
  };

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

  const defaultFolderTemplate =
    settings.data?.default_folder_template ?? FALLBACK_DEFAULT_FOLDER_TEMPLATE;
  const defaultFilenameTemplate =
    settings.data?.default_filename_template ?? FALLBACK_DEFAULT_FILENAME_TEMPLATE;

  const insertFolderToken = (token: string) => {
    setTemplate((cur) => (cur ? `${cur.replace(/\/+$/, "")}/${token}` : token));
  };

  const insertFilenameToken = (token: string) => {
    setFilenameTemplate((cur) => (cur ? `${cur}_${token}` : token));
  };

  return (
    <Stack>
      <Title order={2}>Organize &amp; Copy</Title>
      <Text c="dimmed">
        Copies kept photos and videos into your semantic folder structure without duplicates.
        Originals are never modified.
      </Text>

      <Group align="flex-end">
        <TextInput
          label="Target output folder"
          placeholder="D:\OrganizedPhotos"
          value={targetDir}
          onChange={(e) => setTargetDir(e.currentTarget.value)}
          style={{ flex: 1 }}
        />
        <Button variant="default" onClick={() => setBrowseOpen(true)}>
          Browse…
        </Button>
      </Group>
      <Stack gap={4}>
        <Group align="end" wrap="nowrap">
          <TextInput
            style={{ flex: 1 }}
            label="Folder template (destination path under target folder; default uses {event_name})"
            value={template}
            onChange={(e) => setTemplate(e.currentTarget.value)}
          />
          <Button
            variant="default"
            disabled={template === defaultFolderTemplate}
            onClick={() => {
              setTemplate(defaultFolderTemplate);
              setUseSourcePath(defaultFolderTemplate.includes("{source_context}"));
            }}
          >
            Reset to default
          </Button>
        </Group>
        <TemplateHelp mode="folder" onInsert={insertFolderToken} />
      </Stack>

      <Checkbox
        label="Rename copied files with chronological + place convention (originals untouched)"
        checked={renameFiles}
        onChange={(e) => setRenameFiles(e.currentTarget.checked)}
      />
      {renameFiles && (
        <Stack gap={4}>
          <Group align="end" wrap="nowrap">
            <TextInput
              style={{ flex: 1 }}
              label="Filename pattern (without extension)"
              value={filenameTemplate}
              onChange={(e) => setFilenameTemplate(e.currentTarget.value)}
            />
            <Button
              variant="default"
              disabled={filenameTemplate === defaultFilenameTemplate}
              onClick={() => setFilenameTemplate(defaultFilenameTemplate)}
            >
              Reset to default
            </Button>
          </Group>
          <TemplateHelp mode="filename" onInsert={insertFilenameToken} />
        </Stack>
      )}
      <Checkbox
        label="Use LLM to extract meaningful parts of source paths (adds/removes {source_context} in Folder template)"
        checked={useSourcePath}
        onChange={(e) => {
          const checked = e.currentTarget.checked;
          setUseSourcePath(checked);
          setTemplate((cur) => toggleSourceContextInTemplate(cur, checked));
        }}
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
          <Button variant="light" color="red" size="xs" onClick={() => setResetStep("path_labels")}>
            Reset path labels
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
        <Button onClick={handlePreview} loading={previewPending} disabled={!targetDir || previewPending}>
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
        <Button variant="light" color="red" onClick={() => setResetStep("organize")}>
          Reset organize
        </Button>
      </Group>

      {previewError && <Alert color="red">{previewError}</Alert>}

      {previewData && <FolderTreePreview preview={previewData} />}
      <ResetConfirmModal step={resetStep} onClose={() => setResetStep(null)} />
      <FolderBrowserModal
        opened={browseOpen}
        onClose={() => setBrowseOpen(false)}
        onSelect={(selected) => setTargetDir(selected)}
        initialPath={targetDir}
        title="Select target output folder"
        allowCreate
      />
    </Stack>
  );
}
