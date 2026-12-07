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
import { api, DUP_KIND_OPTIONS, type DupKind } from "../api/client";

export function SettingsPage() {
  const qc = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.getSettings });
  const [targetDir, setTargetDir] = useState("");
  const [template, setTemplate] = useState("");
  const [useSourcePath, setUseSourcePath] = useState(false);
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

  useEffect(() => {
    if (!settings.data) return;
    setTargetDir(settings.data.target_dir ?? "");
    setTemplate(settings.data.folder_template);
    setUseSourcePath(settings.data.use_source_path_context);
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
        use_source_path_context: useSourcePath,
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
      <TextInput
        label="Target output folder"
        placeholder="D:\OrganizedPhotos"
        value={targetDir}
        onChange={(e) => setTargetDir(e.currentTarget.value)}
      />
      <TextInput
        label="Folder template (must end with {format})"
        value={template}
        onChange={(e) => setTemplate(e.currentTarget.value)}
      />
      <Checkbox
        label="Extract meaningful source-path labels via LLM and append to destination folders"
        checked={useSourcePath}
        onChange={(e) => setUseSourcePath(e.currentTarget.checked)}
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
    </Stack>
  );
}
