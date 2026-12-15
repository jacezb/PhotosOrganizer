import {
  Alert,
  Badge,
  Button,
  Checkbox,
  Divider,
  Group,
  NumberInput,
  PasswordInput,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, DUP_KIND_OPTIONS, type DupKind, type ResetStep } from "../api/client";
import { FolderBrowserModal } from "../components/FolderBrowserModal";
import { ResetConfirmModal } from "../components/ResetConfirmModal";
import {
  FALLBACK_DEFAULT_FILENAME_TEMPLATE,
  FALLBACK_DEFAULT_FOLDER_TEMPLATE,
  TemplateHelp,
  toggleSourceContextInTemplate,
} from "../components/TemplateHelp";

export function SettingsPage() {
  const qc = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.getSettings });
  const [targetDir, setTargetDir] = useState("");
  const [template, setTemplate] = useState("");
  const [renameFiles, setRenameFiles] = useState(false);
  const [filenameTemplate, setFilenameTemplate] = useState("");
  const [useSourcePath, setUseSourcePath] = useState(false);
  const [maxGapDays, setMaxGapDays] = useState<number>(3);
  const [groupByFolder, setGroupByFolder] = useState(true);
  const [useEventStartDate, setUseEventStartDate] = useState(true);
  const [provider, setProvider] = useState("gemini");
  const [model, setModel] = useState("gemini-2.5-flash");
  const [maxRequests, setMaxRequests] = useState<number>(500);
  const [nominatim, setNominatim] = useState(false);
  const [dupCriteria, setDupCriteria] = useState<DupKind[]>([
    "exact_binary",
    "different_format",
    "different_resolution",
  ]);
  const [geminiKey, setGeminiKey] = useState("");
  const [openaiKey, setOpenaiKey] = useState("");
  const [savedMsg, setSavedMsg] = useState("");
  const [browseOpen, setBrowseOpen] = useState(false);
  const [resetStep, setResetStep] = useState<ResetStep | null>(null);

  useEffect(() => {
    if (!settings.data) return;
    setTargetDir(settings.data.target_dir ?? "");
    setTemplate(settings.data.folder_template);
    setRenameFiles(settings.data.rename_files);
    setFilenameTemplate(settings.data.filename_template);
    setUseSourcePath(settings.data.use_source_path_context);
    if (settings.data.grouping) {
      setMaxGapDays(settings.data.grouping.max_gap_days);
      setGroupByFolder(settings.data.grouping.group_by_meaningful_folder);
      setUseEventStartDate(settings.data.grouping.use_event_start_date);
    }
    setProvider(settings.data.llm.provider);
    setModel(settings.data.llm.model);
    setMaxRequests(settings.data.llm.max_requests_per_run);
    setNominatim(settings.data.nominatim_enabled);
    if (settings.data.dedup?.enabled_criteria) {
      setDupCriteria(settings.data.dedup.enabled_criteria);
    }
  }, [settings.data]);

  const save = useMutation({
    mutationFn: async () => {
      await api.updateSettings({
        target_dir: targetDir,
        folder_template: template,
        rename_files: renameFiles,
        filename_template: filenameTemplate,
        use_source_path_context: useSourcePath,
        grouping_max_gap_days: maxGapDays,
        grouping_by_meaningful_folder: groupByFolder,
        grouping_use_event_start_date: useEventStartDate,
        llm_provider: provider,
        llm_model: model,
        max_requests_per_run: maxRequests,
        nominatim_enabled: nominatim,
        dedup_enabled_criteria: dupCriteria,
      });
      if (geminiKey.trim()) {
        await api.saveApiKey("gemini", geminiKey.trim());
        setGeminiKey("");
      }
      if (openaiKey.trim()) {
        await api.saveApiKey("openai", openaiKey.trim());
        setOpenaiKey("");
      }
    },
    onSuccess: () => {
      setSavedMsg("Settings saved. API keys stored in the OS keyring.");
      qc.invalidateQueries({ queryKey: ["settings"] });
    },
  });

  return (
    <Stack maw={640}>
      <Title order={2}>Settings</Title>
      {savedMsg && (
        <Alert color="green" onClose={() => setSavedMsg("")} withCloseButton>
          {savedMsg}
        </Alert>
      )}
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
            label="Folder template (every destination path level; default ends with {format})"
            value={template}
            onChange={(e) => setTemplate(e.currentTarget.value)}
          />
          <Button
            variant="default"
            disabled={
              template ===
              (settings.data?.default_folder_template ?? FALLBACK_DEFAULT_FOLDER_TEMPLATE)
            }
            onClick={() => {
              const def =
                settings.data?.default_folder_template ?? FALLBACK_DEFAULT_FOLDER_TEMPLATE;
              setTemplate(def);
              setUseSourcePath(def.includes("{source_context}"));
            }}
          >
            Reset to default
          </Button>
        </Group>
        <TemplateHelp
          mode="folder"
          onInsert={(tok) =>
            setTemplate((cur) => (cur ? `${cur.replace(/\/+$/, "")}/${tok}` : tok))
          }
        />
      </Stack>
      <Checkbox
        label="Extract meaningful source-path labels via LLM (adds/removes {source_context} in Folder template)"
        checked={useSourcePath}
        onChange={(e) => {
          const checked = e.currentTarget.checked;
          setUseSourcePath(checked);
          setTemplate((cur) => toggleSourceContextInTemplate(cur, checked));
        }}
      />
      <Checkbox
        label="Rename copied files with chronological + place convention"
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
              disabled={
                filenameTemplate ===
                (settings.data?.default_filename_template ?? FALLBACK_DEFAULT_FILENAME_TEMPLATE)
              }
              onClick={() =>
                setFilenameTemplate(
                  settings.data?.default_filename_template ?? FALLBACK_DEFAULT_FILENAME_TEMPLATE,
                )
              }
            >
              Reset to default
            </Button>
          </Group>
          <TemplateHelp
            mode="filename"
            onInsert={(tok) => setFilenameTemplate((cur) => (cur ? `${cur}_${tok}` : tok))}
          />
        </Stack>
      )}
      <Divider label="Event grouping" labelPosition="left" />
      <NumberInput
        label="Max day gap between consecutive photos in the same event"
        min={0.5}
        max={60}
        step={0.5}
        value={maxGapDays}
        onChange={(v) => setMaxGapDays(Number(v) || 3)}
      />
      <Checkbox
        label="Group photos sharing a meaningful ancestor source folder (e.g. BergamoComo2018)"
        checked={groupByFolder}
        onChange={(e) => setGroupByFolder(e.currentTarget.checked)}
      />
      <Checkbox
        label="Use event start date for {year}/{month} so multi-month trips stay in one folder"
        checked={useEventStartDate}
        onChange={(e) => setUseEventStartDate(e.currentTarget.checked)}
      />
      <Checkbox
        label="Enable online Nominatim reverse geocoding (1 req/s, cached) for landmarks/districts"
        checked={nominatim}
        onChange={(e) => setNominatim(e.currentTarget.checked)}
      />
      <Divider label="Duplicate detection criteria" labelPosition="left" />
      <Checkbox.Group
        label="Consider photos/videos duplicates when they match:"
        value={dupCriteria}
        onChange={(v) => setDupCriteria(v as DupKind[])}
      >
        <Stack gap="xs" mt="xs">
          {DUP_KIND_OPTIONS.map((opt) => (
            <Checkbox
              key={opt.value}
              value={opt.value}
              label={opt.label}
              description={opt.description}
            />
          ))}
        </Stack>
      </Checkbox.Group>
      <Divider label="Vision LLM" labelPosition="left" />
      <Select
        label="Vision LLM provider"
        data={[
          { value: "gemini", label: "Gemini (cloud)" },
          { value: "openai", label: "OpenAI (cloud)" },
          { value: "ollama", label: "Ollama (local)" },
          { value: "mock", label: "Mock (offline testing)" },
        ]}
        value={provider}
        onChange={(v) => v && setProvider(v)}
      />
      <TextInput label="LLM model" value={model} onChange={(e) => setModel(e.currentTarget.value)} />
      <NumberInput
        label="Max LLM requests per run"
        min={1}
        max={10000}
        value={maxRequests}
        onChange={(v) => setMaxRequests(Number(v) || 500)}
      />
      <Group align="flex-end">
        <PasswordInput
          label="Gemini API key (stored in Windows Credential Manager)"
          placeholder="Paste to update"
          value={geminiKey}
          onChange={(e) => setGeminiKey(e.currentTarget.value)}
          style={{ flex: 1 }}
        />
        <Badge color={settings.data?.keys_configured.gemini ? "green" : "gray"}>
          {settings.data?.keys_configured.gemini ? "Configured" : "Not set"}
        </Badge>
      </Group>
      <Group align="flex-end">
        <PasswordInput
          label="OpenAI API key (stored in Windows Credential Manager)"
          placeholder="Paste to update"
          value={openaiKey}
          onChange={(e) => setOpenaiKey(e.currentTarget.value)}
          style={{ flex: 1 }}
        />
        <Badge color={settings.data?.keys_configured.openai ? "green" : "gray"}>
          {settings.data?.keys_configured.openai ? "Configured" : "Not set"}
        </Badge>
      </Group>
      <Text size="xs" c="dimmed">
        Embedding model: {settings.data?.embedding_model ?? "BAAI/bge-m3"}
      </Text>
      <Button onClick={() => save.mutate()} loading={save.isPending}>
        Save settings
      </Button>
      <Divider label="Danger zone" labelPosition="left" color="red" />
      <Group justify="space-between" align="center">
        <Text size="sm" c="dimmed">
          Clear all scanned data, duplicates, events, AI results, search index, and job history to
          start from scratch. Originals are never modified.
        </Text>
        <Button variant="light" color="red" onClick={() => setResetStep("all")}>
          Reset all progress
        </Button>
      </Group>
      <ResetConfirmModal
        step={resetStep}
        onClose={() => setResetStep(null)}
        onSuccess={() => setSavedMsg("All progress has been reset.")}
      />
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
