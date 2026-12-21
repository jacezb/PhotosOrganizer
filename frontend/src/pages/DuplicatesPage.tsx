import {
  Badge,
  Button,
  Card,
  Checkbox,
  Group,
  Modal,
  MultiSelect,
  Paper,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, DUP_KIND_OPTIONS, type DupGroup, type DupKind, type ResetStep } from "../api/client";
import { ResetConfirmModal } from "../components/ResetConfirmModal";

const KIND_LABEL: Record<string, string> = Object.fromEntries(
  DUP_KIND_OPTIONS.map((o) => [o.value, o.label]),
);

const CRITERIA_OPTIONS = [
  { value: "highest_resolution", label: "Highest resolution" },
  { value: "preferred_format", label: "Preferred format (RAW > HEIC > PNG > JPG)" },
  { value: "has_gps", label: "Has GPS coordinates" },
  { value: "richest_metadata", label: "Richest EXIF metadata" },
  { value: "largest_file", label: "Largest file size" },
  { value: "oldest_taken", label: "Oldest taken date" },
  { value: "shortest_path", label: "Shortest file path" },
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function DuplicatesPage() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [statusFilter, setStatusFilter] = useState<string>("pending");
  const [kindFilter, setKindFilter] = useState<string | null>(null);
  const [enabledCriteria, setEnabledCriteria] = useState<DupKind[]>([
    "exact_binary",
    "different_format",
    "different_resolution",
  ]);
  const PAGE_SIZE = 100;
  const [pageOffset, setPageOffset] = useState(0);
  const [index, setIndex] = useState(0);
  const [history, setHistory] = useState<number[]>([]);
  const [historyPos, setHistoryPos] = useState<number | null>(null);
  const canUseHistory = statusFilter === "pending";
  const pinnedGroupId =
    canUseHistory && historyPos !== null ? (history[historyPos] ?? null) : null;
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [ruleModalOpen, setRuleModalOpen] = useState(false);
  const [ruleName, setRuleName] = useState("Prefer best quality");
  const [ruleAppliesTo, setRuleAppliesTo] = useState<string[]>([
    "exact_binary",
    "different_format",
    "different_resolution",
  ]);
  const [ruleCriteria, setRuleCriteria] = useState<string[]>([
    "highest_resolution",
    "preferred_format",
    "has_gps",
  ]);
  const [autoApply, setAutoApply] = useState(true);
  const [resetStep, setResetStep] = useState<ResetStep | null>(null);
  const [failedThumbs, setFailedThumbs] = useState<Set<string>>(() => new Set());

  const settings = useQuery({ queryKey: ["settings"], queryFn: api.getSettings });
  useEffect(() => {
    if (settings.data?.dedup?.enabled_criteria) {
      setEnabledCriteria(settings.data.dedup.enabled_criteria);
    }
  }, [settings.data]);

  const dups = useQuery({
    queryKey: ["duplicates", statusFilter, kindFilter, pageOffset],
    queryFn: () =>
      api.listDuplicates({
        status: statusFilter === "all" ? undefined : statusFilter,
        kind: kindFilter ?? undefined,
        offset: pageOffset,
        limit: PAGE_SIZE,
      }),
  });
  const rules = useQuery({ queryKey: ["rules"], queryFn: api.listRules });
  const pinnedQuery = useQuery({
    queryKey: ["duplicate-item", pinnedGroupId],
    queryFn: () => api.getDuplicate(pinnedGroupId!),
    enabled: pinnedGroupId !== null,
  });

  const items: DupGroup[] = dups.data?.items ?? [];
  const total = dups.data?.total ?? items.length;
  const safeIndex = items.length > 0 ? Math.min(index, items.length - 1) : 0;
  const globalIndex = pageOffset + safeIndex;
  const current =
    (pinnedGroupId !== null ? pinnedQuery.data : undefined) ?? items[safeIndex];

  useEffect(() => {
    setPageOffset(0);
    setIndex(0);
    setHistoryPos(null);
  }, [statusFilter, kindFilter]);

  useEffect(() => {
    if (items.length === 0 && pageOffset > 0 && !dups.isFetching) {
      setPageOffset(Math.max(0, pageOffset - PAGE_SIZE));
      setIndex(0);
    } else if (items.length > 0 && index >= items.length) {
      setIndex(items.length - 1);
    }
  }, [items.length, index, pageOffset, dups.isFetching]);

  useEffect(() => {
    if (current) {
      if (current.status !== "pending" && current.kept_asset_ids) {
        setSelectedIds(current.kept_asset_ids);
      } else {
        const def = current.kept_asset_id ?? current.suggested_asset_id ?? current.members[0]?.id;
        setSelectedIds(def != null ? [def] : []);
      }
    } else {
      setSelectedIds([]);
    }
  }, [current?.id]);

  const toggleSelected = useCallback((id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  }, []);

  const startDedup = useMutation({
    mutationFn: async () => {
      await api.updateSettings({ dedup_enabled_criteria: enabledCriteria });
      return api.startJob("dedup");
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      nav("/jobs");
    },
  });

  const resolve = useMutation({
    mutationFn: (args: {
      groupId: number;
      keptIds: number[];
      remember?: { name: string; applies_to: string[]; criteria: string[]; auto_apply: boolean };
    }) => api.resolveDuplicate(args.groupId, args.keptIds, args.remember),
    onSuccess: (_data, vars) => {
      if (canUseHistory && historyPos !== null) {
        setHistoryPos(historyPos < history.length - 1 ? historyPos + 1 : null);
      } else if (canUseHistory) {
        setHistory((prev) => (prev.includes(vars.groupId) ? prev : [...prev, vars.groupId]));
      } else if (statusFilter !== "auto" && total > 1) {
        // In "manual" or "all" the group stays in the list, so advance to the next one.
        // In "auto" resolving moves the group to "manual", so the next item slides into safeIndex.
        if (safeIndex + 1 < items.length) {
          setIndex(safeIndex + 1);
        } else if (pageOffset + items.length < total) {
          setPageOffset(pageOffset + PAGE_SIZE);
          setIndex(0);
        } else {
          setPageOffset(0);
          setIndex(0);
        }
      }
      qc.invalidateQueries({ queryKey: ["duplicates"] });
      qc.invalidateQueries({ queryKey: ["duplicate-item", vars.groupId] });
      qc.invalidateQueries({ queryKey: ["rules"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });

  const undo = useMutation({
    mutationFn: (groupId: number) => api.undoDuplicate(groupId),
    onSuccess: (_data, groupId) => {
      qc.invalidateQueries({ queryKey: ["duplicates"] });
      qc.invalidateQueries({ queryKey: ["duplicate-item", groupId] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });

  const applyAll = useMutation({
    mutationFn: api.applyRules,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["duplicates"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });

  const goPrevious = useCallback(() => {
    if (canUseHistory && historyPos !== null) {
      if (historyPos > 0) setHistoryPos(historyPos - 1);
      return;
    }
    if (safeIndex > 0) {
      setIndex(safeIndex - 1);
      return;
    }
    if (pageOffset > 0) {
      setPageOffset(Math.max(0, pageOffset - PAGE_SIZE));
      setIndex(PAGE_SIZE - 1);
      return;
    }
    if (canUseHistory && history.length > 0) {
      setHistoryPos(history.length - 1);
      return;
    }
    if (total > 1) {
      const lastPage = Math.floor((total - 1) / PAGE_SIZE) * PAGE_SIZE;
      setPageOffset(lastPage);
      setIndex((total - 1) - lastPage);
    }
  }, [canUseHistory, historyPos, safeIndex, pageOffset, history.length, total]);

  const goNext = useCallback(() => {
    if (canUseHistory && historyPos !== null) {
      setHistoryPos(historyPos < history.length - 1 ? historyPos + 1 : null);
      return;
    }
    if (safeIndex + 1 < items.length) {
      setIndex(safeIndex + 1);
    } else if (pageOffset + items.length < total) {
      setPageOffset(pageOffset + PAGE_SIZE);
      setIndex(0);
    } else if (total > 1) {
      setPageOffset(0);
      setIndex(0);
    }
  }, [canUseHistory, historyPos, history.length, safeIndex, items.length, pageOffset, total]);

  const confirmCurrent = useCallback(() => {
    if (!current) return;
    resolve.mutate({ groupId: current.id, keptIds: selectedIds });
  }, [current, selectedIds, resolve]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (ruleModalOpen || !current) return;
      if (e.key === "ArrowRight") {
        const cur = selectedIds[0];
        const idx = current.members.findIndex((m) => m.id === cur);
        const next = current.members[(idx + 1) % current.members.length];
        if (next) setSelectedIds([next.id]);
      } else if (e.key === "ArrowLeft") {
        const cur = selectedIds[0];
        const idx = current.members.findIndex((m) => m.id === cur);
        const prev = current.members[(idx - 1 + current.members.length) % current.members.length];
        if (prev) setSelectedIds([prev.id]);
      } else if (e.key === "Enter") {
        confirmCurrent();
      } else if (e.key.toLowerCase() === "s") {
        goNext();
      } else if (e.key === "Backspace" || e.key.toLowerCase() === "p") {
        e.preventDefault();
        goPrevious();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [ruleModalOpen, current, selectedIds, confirmCurrent, goPrevious, goNext]);

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Duplicates review</Title>
        <Group>
          <Button onClick={() => startDedup.mutate()} loading={startDedup.isPending}>
            Find duplicates
          </Button>
          {rules.data && rules.data.length > 0 && (
            <Button variant="default" onClick={() => applyAll.mutate()} loading={applyAll.isPending}>
              Apply rules ({rules.data.length})
            </Button>
          )}
          <Button component="a" href="/api/reports/duplicates.csv" variant="default" size="xs">
            CSV
          </Button>
          <Button component="a" href="/api/reports/duplicates.xlsx" variant="default" size="xs">
            XLSX
          </Button>
          <Button component="a" href="/api/reports/duplicates.html" variant="default" size="xs">
            HTML
          </Button>
          <Button variant="light" color="red" size="xs" onClick={() => setResetStep("dedup")}>
            Reset duplicates
          </Button>
        </Group>
      </Group>

      <Paper withBorder p="xs">
        <Checkbox.Group
          label="Active duplication criteria (applied when clicking Find duplicates)"
          value={enabledCriteria}
          onChange={(v) => setEnabledCriteria(v as DupKind[])}
        >
          <Group mt="xs" gap="md">
            {DUP_KIND_OPTIONS.map((opt) => (
              <Checkbox key={opt.value} value={opt.value} label={opt.label} />
            ))}
          </Group>
        </Checkbox.Group>
      </Paper>

      <Group justify="space-between">
        <Group>
          <SegmentedControl
            value={statusFilter}
            onChange={setStatusFilter}
            data={[
              { label: "Pending", value: "pending" },
              { label: "Auto-resolved", value: "auto" },
              { label: "Manual", value: "manual" },
              { label: "All", value: "all" },
            ]}
          />
          <Select
            placeholder="All kinds"
            clearable
            value={kindFilter}
            onChange={setKindFilter}
            data={DUP_KIND_OPTIONS.map((o) => ({ value: o.value, label: o.label }))}
            w={220}
          />
        </Group>
        <Text size="sm" c="dimmed">
          Shortcuts: ←/→ pick, Enter confirm, P/Backspace back, S skip
        </Text>
      </Group>

      {!current && !dups.isLoading && (
        <Group>
          <Text c="dimmed">
            No duplicate groups in this view. Run “Find duplicates” after scanning your folders.
          </Text>
          {canUseHistory && history.length > 0 && (
            <Button size="xs" variant="default" onClick={goPrevious}>
              ← Back to previous group
            </Button>
          )}
        </Group>
      )}

      {current && (
        <Stack>
          <Group justify="space-between">
            <Group>
              <Badge>{KIND_LABEL[current.kind] ?? current.kind}</Badge>
              <Badge variant="outline">{current.status}</Badge>
              {pinnedGroupId !== null && historyPos !== null && (
                <Badge color="violet" variant="light">
                  History {historyPos + 1} / {history.length}
                </Badge>
              )}
              <Text size="sm" c="dimmed">
                {pinnedGroupId !== null
                  ? `Group #${current.id}`
                  : statusFilter === "pending"
                    ? `${total} pending${
                        total > 1 ? ` (${globalIndex + 1}/${total})` : ""
                      }${history.length > 0 ? ` · ${history.length} reviewed` : ""} (Group #${current.id})`
                    : `Group ${globalIndex + 1} of ${total} (#${current.id})`}
              </Text>
            </Group>
            <Group>
              {pinnedGroupId !== null && (
                <Button size="xs" variant="light" onClick={() => setHistoryPos(null)}>
                  Back to queue
                </Button>
              )}
              <Button
                size="xs"
                variant="default"
                disabled={
                  canUseHistory
                    ? historyPos !== null
                      ? historyPos <= 0
                      : history.length === 0 && total <= 1
                    : total <= 1
                }
                onClick={goPrevious}
              >
                ← Previous (P)
              </Button>
              <Button
                size="xs"
                variant="default"
                disabled={pinnedGroupId === null && total <= 1}
                onClick={goNext}
              >
                Next (S) →
              </Button>
            </Group>
          </Group>

          <SimpleGrid cols={{ base: 1, sm: 2, lg: Math.min(3, current.members.length) }}>
            {current.members.map((m) => {
              const isSelected = selectedIds.includes(m.id);
              const isSuggested = m.id === current.suggested_asset_id;
              const totalSize = m.files.reduce((acc, f) => acc + f.size, 0);
              return (
                <Card
                  key={m.id}
                  withBorder
                  padding="sm"
                  style={{
                    cursor: "pointer",
                    borderColor: isSelected ? "var(--mantine-color-blue-6)" : undefined,
                    borderWidth: isSelected ? 2 : 1,
                  }}
                  onClick={() => toggleSelected(m.id)}
                >
                  <Card.Section>
                    {failedThumbs.has(`${current.id}-${m.id}`) ? (
                      <Group
                        justify="center"
                        align="center"
                        style={{ width: "100%", height: 220, background: "#111" }}
                      >
                        <Text size="xs" c="dimmed">
                          Preview unavailable
                        </Text>
                      </Group>
                    ) : (
                      <img
                        key={`${current.id}-${m.id}`}
                        src={m.thumb_url ?? `/api/thumbs/${m.id}`}
                        alt={m.files[0]?.path ?? `asset ${m.id}`}
                        onError={() =>
                          setFailedThumbs((prev) => new Set(prev).add(`${current.id}-${m.id}`))
                        }
                        style={{
                          width: "100%",
                          height: 220,
                          objectFit: "contain",
                          background: "#111",
                        }}
                      />
                    )}
                  </Card.Section>
                  <Stack gap={4} mt="sm">
                    <Group justify="space-between">
                      <Checkbox
                        checked={isSelected}
                        onChange={() => toggleSelected(m.id)}
                        onClick={(e) => e.stopPropagation()}
                        label={
                          <Badge color={isSelected ? "blue" : "gray"}>
                            {isSelected ? "Keep this copy" : "Exclude"}
                          </Badge>
                        }
                      />
                      {isSuggested && (
                        <Badge color="green" variant="light">
                          Suggested
                        </Badge>
                      )}
                    </Group>
                    <Text size="sm" fw={500}>
                      {m.width && m.height ? `${m.width}×${m.height}` : "Unknown size"} ·{" "}
                      {formatBytes(totalSize)}
                    </Text>
                    <Text size="xs" c="dimmed">
                      {m.taken_at?.slice(0, 19).replace("T", " ") ?? "No date"}{" "}
                      {m.lat !== null ? "· GPS" : ""}
                    </Text>
                    {m.files.map((f) => (
                      <Text key={f.path} size="xs" ff="monospace" style={{ wordBreak: "break-all" }}>
                        {f.path}
                      </Text>
                    ))}
                  </Stack>
                </Card>
              );
            })}
          </SimpleGrid>

          <Group>
            <Button
              onClick={confirmCurrent}
              color={selectedIds.length === 0 ? "orange" : "blue"}
              loading={resolve.isPending}
            >
              {selectedIds.length === 0
                ? "Skip all (exclude from organized) (Enter)"
                : `Keep selected (${selectedIds.length}) (Enter)`}
            </Button>
            <Button
              variant="default"
              loading={resolve.isPending}
              onClick={() =>
                resolve.mutate({
                  groupId: current.id,
                  keptIds: current.members.map((m) => m.id),
                })
              }
            >
              Keep all ({current.members.length})
            </Button>
            <Button
              variant="outline"
              color="orange"
              loading={resolve.isPending}
              onClick={() =>
                resolve.mutate({
                  groupId: current.id,
                  keptIds: [],
                })
              }
            >
              Skip all
            </Button>
            <Button
              variant="light"
              disabled={selectedIds.length === 0}
              onClick={() => setRuleModalOpen(true)}
            >
              Keep &amp; remember as rule…
            </Button>
            {current.status !== "pending" && (
              <Button variant="subtle" color="gray" onClick={() => undo.mutate(current.id)}>
                Undo decision
              </Button>
            )}
          </Group>
        </Stack>
      )}

      <Modal
        opened={ruleModalOpen}
        onClose={() => setRuleModalOpen(false)}
        title="Remember decision as a rule"
      >
        <Stack>
          <TextInput
            label="Rule name"
            value={ruleName}
            onChange={(e) => setRuleName(e.currentTarget.value)}
          />
          <MultiSelect
            label="Applies to duplicate kinds"
            data={DUP_KIND_OPTIONS.map((o) => ({ value: o.value, label: o.label }))}
            value={ruleAppliesTo}
            onChange={setRuleAppliesTo}
          />
          <MultiSelect
            label="Criteria (in priority order)"
            data={CRITERIA_OPTIONS}
            value={ruleCriteria}
            onChange={setRuleCriteria}
          />
          <Checkbox
            label="Automatically apply to all pending groups"
            checked={autoApply}
            onChange={(e) => setAutoApply(e.currentTarget.checked)}
          />
          <Button
            onClick={() => {
              if (!current || selectedIds.length === 0) return;
              resolve.mutate(
                {
                  groupId: current.id,
                  keptIds: selectedIds,
                  remember: {
                    name: ruleName || "Custom rule",
                    applies_to: ruleAppliesTo.length ? ruleAppliesTo : [current.kind],
                    criteria: ruleCriteria,
                    auto_apply: autoApply,
                  },
                },
                { onSuccess: () => setRuleModalOpen(false) },
              );
            }}
          >
            Save rule &amp; confirm
          </Button>
        </Stack>
      </Modal>
      <ResetConfirmModal
        step={resetStep}
        onClose={() => setResetStep(null)}
        onSuccess={() => {
          setPageOffset(0);
          setIndex(0);
          setHistory([]);
          setHistoryPos(null);
        }}
      />
    </Stack>
  );
}
