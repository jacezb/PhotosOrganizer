import { Alert, Button, Checkbox, Group, Modal, Stack, Text } from "@mantine/core";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, type ResetOptions, type ResetStep } from "../api/client";
import { clearThumbBatchCache } from "../hooks/useThumbBatch";

const STEP_COPY: Record<ResetStep, { title: string; description: string; confirmLabel: string }> = {
  scan: {
    title: "Reset scan & library",
    description:
      "Clears all scanned files, assets, thumbnails, duplicate groups, events, AI results, and the search index. Configured source folders and saved duplicate rules are kept.",
    confirmLabel: "Reset scan",
  },
  dedup: {
    title: "Reset duplicate detection",
    description:
      "Clears all duplicate groups and review decisions so you can run duplicate detection again.",
    confirmLabel: "Reset duplicates",
  },
  events: {
    title: "Reset events & locations",
    description:
      "Clears all event groups and assigned place names (keeping raw EXIF GPS coordinates from scan) so you can re-group and re-geocode.",
    confirmLabel: "Reset events",
  },
  llm: {
    title: "Reset AI vision results",
    description:
      "Clears cached AI location guesses and AI-generated descriptions, returning non-GPS event groups to pending. GPS and manual locations are preserved.",
    confirmLabel: "Reset AI results",
  },
  index: {
    title: "Reset search index",
    description:
      "Clears the vector and full-text search index and regeneratable descriptions so you can rebuild the index cleanly.",
    confirmLabel: "Reset search index",
  },
  path_labels: {
    title: "Reset source-path labels",
    description:
      "Clears all extracted and edited source-path folder labels so they can be generated again.",
    confirmLabel: "Reset path labels",
  },
  organize: {
    title: "Reset organize state",
    description: "Clears the cached folder-tree preview so you can plan and run Organize again.",
    confirmLabel: "Reset organize",
  },
  all: {
    title: "Reset all progress & start from scratch",
    description:
      "Clears all scanned files, assets, duplicates, events, AI results, search index, caches, thumbnails, reports, and job history.",
    confirmLabel: "Reset everything",
  },
};

export interface ResetConfirmModalProps {
  step: ResetStep | null;
  onClose: () => void;
  onSuccess?: () => void;
}

export function ResetConfirmModal({ step, onClose, onSuccess }: ResetConfirmModalProps) {
  const qc = useQueryClient();
  const [clearHashes, setClearHashes] = useState(false);
  const [clearCache, setClearCache] = useState(false);
  const [includeRules, setIncludeRules] = useState(false);
  const [includeSources, setIncludeSources] = useState(true);
  const [resetSettings, setResetSettings] = useState(false);
  const [deleteTargetFiles, setDeleteTargetFiles] = useState(false);

  useEffect(() => {
    if (!step) return;
    setClearHashes(false);
    setClearCache(false);
    setIncludeRules(step === "all");
    setIncludeSources(true);
    setResetSettings(false);
    setDeleteTargetFiles(false);
  }, [step]);

  const mutation = useMutation({
    mutationFn: async () => {
      if (!step) return;
      const options: ResetOptions = {};
      if (step === "dedup") {
        options.clear_hashes = clearHashes;
        options.include_rules = includeRules;
      } else if (step === "events") {
        options.clear_cache = clearCache;
      } else if (step === "index") {
        options.clear_cache = clearCache;
      } else if (step === "organize") {
        options.delete_target_files = deleteTargetFiles;
      } else if (step === "all") {
        options.include_sources = includeSources;
        options.include_rules = includeRules;
        options.reset_settings = resetSettings;
        options.delete_target_files = deleteTargetFiles;
      }
      return api.resetStep(step, options);
    },
    onSuccess: () => {
      clearThumbBatchCache();
      qc.setQueryData(["organize-preview"], null);
      void qc.invalidateQueries();
      onSuccess?.();
      onClose();
    },
  });

  const copy = step ? STEP_COPY[step] : null;

  return (
    <Modal opened={step !== null} onClose={onClose} title={copy?.title ?? "Confirm reset"}>
      {step && copy && (
        <Stack>
          <Text size="sm">{copy.description}</Text>
          <Alert color="blue" variant="light">
            Original files in your source folders are never modified, moved, or deleted.
          </Alert>

          {step === "dedup" && (
            <Stack gap="xs">
              <Checkbox
                label="Also clear cached file and perceptual hashes (forces full re-hashing)"
                checked={clearHashes}
                onChange={(e) => setClearHashes(e.currentTarget.checked)}
              />
              <Checkbox
                label="Also delete saved duplicate rules"
                checked={includeRules}
                onChange={(e) => setIncludeRules(e.currentTarget.checked)}
              />
            </Stack>
          )}

          {step === "events" && (
            <Checkbox
              label="Also clear cached geocode and AI results"
              checked={clearCache}
              onChange={(e) => setClearCache(e.currentTarget.checked)}
            />
          )}

          {step === "index" && (
            <Checkbox
              label="Also clear manually edited descriptions"
              checked={clearCache}
              onChange={(e) => setClearCache(e.currentTarget.checked)}
            />
          )}

          {step === "organize" && (
            <Checkbox
              label="Also delete previously copied files listed in target folder's manifest.csv"
              checked={deleteTargetFiles}
              onChange={(e) => setDeleteTargetFiles(e.currentTarget.checked)}
            />
          )}

          {step === "all" && (
            <Stack gap="xs">
              <Checkbox
                label="Also remove configured source folders from the app list"
                checked={includeSources}
                onChange={(e) => setIncludeSources(e.currentTarget.checked)}
              />
              <Checkbox
                label="Also delete saved duplicate rules"
                checked={includeRules}
                onChange={(e) => setIncludeRules(e.currentTarget.checked)}
              />
              <Checkbox
                label="Also reset settings to defaults (API keys in Windows Credential Manager are kept)"
                checked={resetSettings}
                onChange={(e) => setResetSettings(e.currentTarget.checked)}
              />
              <Checkbox
                label="Also delete previously copied files listed in target folder's manifest.csv"
                checked={deleteTargetFiles}
                onChange={(e) => setDeleteTargetFiles(e.currentTarget.checked)}
              />
            </Stack>
          )}

          {mutation.error && (
            <Alert color="red" title="Reset failed">
              {(mutation.error as Error).message}
            </Alert>
          )}

          <Group justify="flex-end" mt="xs">
            <Button variant="default" onClick={onClose} disabled={mutation.isPending}>
              Cancel
            </Button>
            <Button color="red" loading={mutation.isPending} onClick={() => mutation.mutate()}>
              {copy.confirmLabel}
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}
