import {
  Badge,
  Button,
  Card,
  Checkbox,
  Group,
  Modal,
  MultiSelect,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type DupGroup } from "../api/client";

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
  const [index, setIndex] = useState(0);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [ruleModalOpen, setRuleModalOpen] = useState(false);
  const [ruleName, setRuleName] = useState("Prefer best quality");
  const [ruleCriteria, setRuleCriteria] = useState<string[]>([
    "highest_resolution",
    "preferred_format",
    "has_gps",
  ]);
  const [autoApply, setAutoApply] = useState(true);

  const dups = useQuery({
    queryKey: ["duplicates", statusFilter],
    queryFn: () =>
      api.listDuplicates({
        status: statusFilter === "all" ? undefined : statusFilter,
        limit: 100,
      }),
  });
  const rules = useQuery({ queryKey: ["rules"], queryFn: api.listRules });

  const items: DupGroup[] = dups.data?.items ?? [];
  const current = items[index] ?? items[0];

  useEffect(() => {
    setIndex(0);
  }, [statusFilter]);

  useEffect(() => {
    if (current) {
      setSelectedId(
        current.kept_asset_id ?? current.suggested_asset_id ?? current.members[0]?.id ?? null,
      );
    } else {
      setSelectedId(null);
    }
  }, [current?.id]);

  const startDedup = useMutation({
    mutationFn: () => api.startJob("dedup"),
    onSuccess: () => nav("/jobs"),
  });

  const resolve = useMutation({
    mutationFn: (args: {
      groupId: number;
      keptId: number;
      remember?: { name: string; applies_to: string[]; criteria: string[]; auto_apply: boolean };
    }) => api.resolveDuplicate(args.groupId, args.keptId, args.remember),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["duplicates"] });
      qc.invalidateQueries({ queryKey: ["rules"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });

  const undo = useMutation({
    mutationFn: (groupId: number) => api.undoDuplicate(groupId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["duplicates"] });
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

  const confirmCurrent = useCallback(() => {
    if (!current || selectedId == null) return;
    resolve.mutate({ groupId: current.id, keptId: selectedId });
  }, [current, selectedId, resolve]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (ruleModalOpen || !current) return;
      if (e.key === "ArrowRight") {
        const idx = current.members.findIndex((m) => m.id === selectedId);
        const next = current.members[(idx + 1) % current.members.length];
        if (next) setSelectedId(next.id);
      } else if (e.key === "ArrowLeft") {
        const idx = current.members.findIndex((m) => m.id === selectedId);
        const prev = current.members[(idx - 1 + current.members.length) % current.members.length];
        if (prev) setSelectedId(prev.id);
      } else if (e.key === "Enter") {
        confirmCurrent();
      } else if (e.key.toLowerCase() === "s") {
        setIndex((i) => (items.length ? (i + 1) % items.length : 0));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [ruleModalOpen, current, selectedId, confirmCurrent, items.length]);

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
        </Group>
      </Group>

      <Group justify="space-between">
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
        <Text size="sm" c="dimmed">
          {dups.data?.total ?? 0} group(s) · Shortcuts: ←/→ pick, Enter confirm, S skip
        </Text>
      </Group>

      {!current && !dups.isLoading && (
        <Text c="dimmed">
          No duplicate groups in this view. Run “Find duplicates” after scanning your folders.
        </Text>
      )}

      {current && (
        <Stack>
          <Group justify="space-between">
            <Group>
              <Badge>{current.kind}</Badge>
              <Badge variant="outline">{current.status}</Badge>
              <Text size="sm" c="dimmed">
                Group {index + 1} of {items.length}
              </Text>
            </Group>
            <Group>
              <Button
                size="xs"
                variant="default"
                disabled={items.length <= 1}
                onClick={() => setIndex((i) => (i - 1 + items.length) % items.length)}
              >
                Previous
              </Button>
              <Button
                size="xs"
                variant="default"
                disabled={items.length <= 1}
                onClick={() => setIndex((i) => (i + 1) % items.length)}
              >
                Next (S)
              </Button>
            </Group>
          </Group>

          <SimpleGrid cols={{ base: 1, sm: 2, lg: Math.min(3, current.members.length) }}>
            {current.members.map((m) => {
              const isSelected = m.id === selectedId;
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
                  onClick={() => setSelectedId(m.id)}
                >
                  <Card.Section>
                    <img
                      src={`/api/thumbs/${m.id}`}
                      alt={m.files[0]?.path ?? `asset ${m.id}`}
                      style={{ width: "100%", height: 220, objectFit: "contain", background: "#111" }}
                    />
                  </Card.Section>
                  <Stack gap={4} mt="sm">
                    <Group justify="space-between">
                      <Badge color={isSelected ? "blue" : "gray"}>
                        {isSelected ? "Keep this copy" : "Duplicate"}
                      </Badge>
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
            <Button onClick={confirmCurrent} disabled={selectedId == null} loading={resolve.isPending}>
              Keep selected (Enter)
            </Button>
            <Button
              variant="light"
              disabled={selectedId == null}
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
              if (!current || selectedId == null) return;
              resolve.mutate(
                {
                  groupId: current.id,
                  keptId: selectedId,
                  remember: {
                    name: ruleName || "Custom rule",
                    applies_to: ["exact", "resized"],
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
    </Stack>
  );
}
