import {
  Affix,
  Alert,
  Badge,
  Button,
  Card,
  Checkbox,
  Group,
  Loader,
  Modal,
  NumberInput,
  Pagination,
  Paper,
  Radio,
  SegmentedControl,
  SimpleGrid,
  Skeleton,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type EventSummary, type LocationInfo, type ResetStep } from "../api/client";
import { ResetConfirmModal } from "../components/ResetConfirmModal";
import { useThumbBatch } from "../hooks/useThumbBatch";

const STATUS_COLOR: Record<string, string> = {
  gps: "green",
  propagated: "teal",
  llm_done: "blue",
  llm_pending: "yellow",
  manual: "violet",
  review: "orange",
};

function formatPlace(loc: LocationInfo | null): string {
  if (!loc) return "No location yet";
  const parts = [loc.country, loc.region, loc.city, loc.place].filter(Boolean);
  return parts.length ? parts.join(" · ") : "No location yet";
}

export function EventsPage() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [maxGapDays, setMaxGapDays] = useState<number>(3);
  const [groupByFolder, setGroupByFolder] = useState<boolean>(true);
  const [editing, setEditing] = useState<EventSummary | null>(null);
  const [renamingId, setRenamingId] = useState<number | null>(null);
  const [renameValue, setRenameValue] = useState<string>("");
  const [reaskingIds, setReaskingIds] = useState<Set<number>>(() => new Set());
  const [regeocodingIds, setRegeocodingIds] = useState<Set<number>>(() => new Set());
  const [actionError, setActionError] = useState<string | null>(null);
  const [mergeModalOpen, setMergeModalOpen] = useState(false);
  const [mergeTargetId, setMergeTargetId] = useState<string>("");
  const [mergeName, setMergeName] = useState<string>("");
  const [resetStep, setResetStep] = useState<ResetStep | null>(null);
  const [inspectingId, setInspectingId] = useState<number | null>(null);
  const [inspectPage, setInspectPage] = useState<number>(0);
  const [selectedForSplit, setSelectedForSplit] = useState<number[]>([]);
  const INSPECT_PAGE_SIZE = 60;
  const [form, setForm] = useState<LocationInfo>({
    name: "",
    country: "",
    region: "",
    city: "",
    place: "",
  });

  const settings = useQuery({ queryKey: ["settings"], queryFn: api.getSettings });
  useEffect(() => {
    if (settings.data?.grouping) {
      setMaxGapDays(settings.data.grouping.max_gap_days);
      setGroupByFolder(settings.data.grouping.group_by_meaningful_folder);
    }
  }, [settings.data]);

  const events = useQuery({
    queryKey: ["events", statusFilter],
    queryFn: () =>
      api.listEvents({ status: statusFilter === "all" ? undefined : statusFilter, limit: 100 }),
  });

  const estimate = useQuery({ queryKey: ["llm-estimate"], queryFn: api.llmEstimate });

  const runLlm = useMutation({
    mutationFn: () => api.startJob("llm"),
    onSuccess: () => nav("/jobs"),
  });

  const handleReask = (id: number) => {
    setActionError(null);
    setReaskingIds((prev) => new Set(prev).add(id));
    void api
      .reaskEvent(id, 3)
      .then(() => {
        qc.invalidateQueries({ queryKey: ["events"] });
        qc.invalidateQueries({ queryKey: ["event-detail"] });
        qc.invalidateQueries({ queryKey: ["llm-estimate"] });
      })
      .catch((err: unknown) => {
        setActionError(err instanceof Error ? err.message : "Failed to re-ask AI");
      })
      .finally(() => {
        setReaskingIds((prev) => {
          const next = new Set(prev);
          next.delete(id);
          return next;
        });
      });
  };

  const handleRegeocode = (id: number) => {
    setActionError(null);
    setRegeocodingIds((prev) => new Set(prev).add(id));
    void api
      .regeocodeEvent(id)
      .then(() => {
        qc.invalidateQueries({ queryKey: ["events"] });
        qc.invalidateQueries({ queryKey: ["event-detail"] });
        qc.invalidateQueries({ queryKey: ["llm-estimate"] });
        qc.invalidateQueries({ queryKey: ["stats"] });
      })
      .catch((err: unknown) => {
        setActionError(err instanceof Error ? err.message : "Failed to read location from GPS");
      })
      .finally(() => {
        setRegeocodingIds((prev) => {
          const next = new Set(prev);
          next.delete(id);
          return next;
        });
      });
  };

  const rename = useMutation({
    mutationFn: (args: { id: number; name: string }) => api.renameEvent(args.id, args.name),
    onSuccess: () => {
      setRenamingId(null);
      qc.invalidateQueries({ queryKey: ["events"] });
      qc.invalidateQueries({ queryKey: ["event-detail"] });
    },
  });

  const detail = useQuery({
    queryKey: ["event-detail", inspectingId, inspectPage],
    queryFn: () => api.getEvent(inspectingId!, inspectPage * INSPECT_PAGE_SIZE, INSPECT_PAGE_SIZE),
    enabled: inspectingId !== null,
    placeholderData: keepPreviousData,
  });

  const { thumbs: inspectThumbs, loadingIds: inspectLoadingThumbs } = useThumbBatch(
    inspectingId !== null ? (detail.data?.members ?? []) : [],
  );

  useEffect(() => {
    if (inspectingId === null || !detail.data) return;
    const nextOffset = (inspectPage + 1) * INSPECT_PAGE_SIZE;
    if (nextOffset < (detail.data.total_members ?? 0)) {
      void qc.prefetchQuery({
        queryKey: ["event-detail", inspectingId, inspectPage + 1],
        queryFn: () => api.getEvent(inspectingId, nextOffset, INSPECT_PAGE_SIZE),
      });
    }
  }, [inspectingId, inspectPage, detail.data, qc]);

  const runEvents = useMutation({
    mutationFn: async () => {
      await api.updateSettings({
        grouping_max_gap_days: maxGapDays,
        grouping_by_meaningful_folder: groupByFolder,
      });
      return api.startJob("events");
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      nav("/jobs");
    },
  });

  const mergeSelected = useMutation({
    mutationFn: (opts: { target_group_id?: number; name?: string }) =>
      api.mergeManyEvents(selectedIds, opts),
    onSuccess: () => {
      setMergeModalOpen(false);
      setSelectedIds([]);
      qc.invalidateQueries({ queryKey: ["events"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });

  const selectedEvents = (events.data?.items ?? []).filter((e) => selectedIds.includes(e.id));

  const openMergeModal = () => {
    const firstNamed = selectedEvents.find((e) => e.name) ?? selectedEvents[0];
    if (firstNamed) {
      setMergeTargetId(String(firstNamed.id));
      setMergeName(firstNamed.name ?? `Event #${firstNamed.id}`);
    } else {
      setMergeTargetId(selectedIds[0] ? String(selectedIds[0]) : "");
      setMergeName("");
    }
    setMergeModalOpen(true);
  };

  const saveLocation = useMutation({
    mutationFn: () =>
      api.updateEventLocation(editing!.id, {
        name: form.name || null,
        country: form.country || null,
        region: form.region || null,
        city: form.city || null,
        place: form.place || null,
      }),
    onSuccess: () => {
      setEditing(null);
      qc.invalidateQueries({ queryKey: ["events"] });
      qc.invalidateQueries({ queryKey: ["event-detail"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });

  const split = useMutation({
    mutationFn: () => api.splitEvent(inspectingId!, selectedForSplit),
    onSuccess: () => {
      setSelectedForSplit([]);
      setInspectingId(null);
      qc.invalidateQueries({ queryKey: ["events"] });
    },
  });

  return (
    <Stack pb={selectedIds.length > 0 ? 72 : undefined}>
      <Group justify="space-between">
        <Title order={2}>Events &amp; Locations</Title>
        <Group>
          <Button onClick={() => runEvents.mutate()} loading={runEvents.isPending}>
            Group events &amp; geocode
          </Button>
          {estimate.data && estimate.data.pending_groups > 0 && (
            <Button
              color="blue"
              variant="light"
              onClick={() => runLlm.mutate()}
              loading={runLlm.isPending}
            >
              Ask AI ({estimate.data.requests_planned} / {estimate.data.pending_groups} groups ·{" "}
              {estimate.data.provider})
            </Button>
          )}
          <Button variant="light" color="red" size="xs" onClick={() => setResetStep("events")}>
            Reset events
          </Button>
          <Button variant="light" color="red" size="xs" onClick={() => setResetStep("llm")}>
            Reset AI results
          </Button>
        </Group>
      </Group>

      <Paper withBorder p="xs">
        <Group align="flex-end" justify="space-between">
          <Group align="flex-end">
            <NumberInput
              label="Max day gap"
              min={0.5}
              max={60}
              step={0.5}
              w={130}
              value={maxGapDays}
              onChange={(v) => setMaxGapDays(Number(v) || 3)}
            />
            <Checkbox
              label="Group by meaningful source folder (e.g. BergamoComo2018)"
              checked={groupByFolder}
              onChange={(e) => setGroupByFolder(e.currentTarget.checked)}
              mb={6}
            />
          </Group>
        </Group>
      </Paper>

      <SegmentedControl
        value={statusFilter}
        onChange={setStatusFilter}
        data={[
          { label: "All", value: "all" },
          { label: "GPS", value: "gps" },
          { label: "Needs AI", value: "llm_pending" },
          { label: "AI done", value: "llm_done" },
          { label: "Needs review", value: "review" },
          { label: "Manual", value: "manual" },
        ]}
      />

      {actionError && (
        <Alert color="red" withCloseButton onClose={() => setActionError(null)}>
          {actionError}
        </Alert>
      )}

      {events.data?.items.length === 0 && !events.isLoading && (
        <Text c="dimmed">
          No event groups yet. Run “Group events &amp; geocode” after scanning your folders.
        </Text>
      )}

      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
        {events.data?.items.map((ev) => {
          const isChecked = selectedIds.includes(ev.id);
          const isRenaming = renamingId === ev.id;
          const displayName = ev.name ? ev.name : `Event #${ev.id}`;
          return (
            <Card key={ev.id} withBorder padding="sm">
              <Group justify="space-between" mb="xs" wrap="nowrap">
                {isRenaming ? (
                  <Group gap={4} style={{ flex: 1 }} wrap="nowrap">
                    <TextInput
                      size="xs"
                      style={{ flex: 1 }}
                      value={renameValue}
                      autoFocus
                      onChange={(e) => setRenameValue(e.currentTarget.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && renameValue.trim()) {
                          rename.mutate({ id: ev.id, name: renameValue.trim() });
                        } else if (e.key === "Escape") {
                          setRenamingId(null);
                        }
                      }}
                    />
                    <Button
                      size="compact-xs"
                      loading={rename.isPending}
                      disabled={!renameValue.trim()}
                      onClick={() => rename.mutate({ id: ev.id, name: renameValue.trim() })}
                    >
                      Save
                    </Button>
                    <Button
                      size="compact-xs"
                      variant="subtle"
                      onClick={() => setRenamingId(null)}
                    >
                      Cancel
                    </Button>
                  </Group>
                ) : (
                  <Group gap={6} wrap="nowrap">
                    <Checkbox
                      size="xs"
                      label={displayName}
                      checked={isChecked}
                      onChange={(e) =>
                        setSelectedIds((prev) =>
                          e.currentTarget.checked
                            ? [...prev, ev.id]
                            : prev.filter((x) => x !== ev.id),
                        )
                      }
                    />
                    <Button
                      size="compact-xs"
                      variant="subtle"
                      onClick={() => {
                        setRenamingId(ev.id);
                        setRenameValue(ev.name ?? "");
                      }}
                    >
                      Rename
                    </Button>
                  </Group>
                )}
                <Badge color={STATUS_COLOR[ev.status] ?? "gray"}>{ev.status}</Badge>
              </Group>
              <Group gap={4} mb="xs">
                {ev.cover_asset_ids.map((aid) => (
                  <img
                    key={aid}
                    src={`/api/thumbs/${aid}`}
                    alt={`asset ${aid}`}
                    style={{ width: 64, height: 64, objectFit: "cover", borderRadius: 4 }}
                  />
                ))}
              </Group>
              <Text size="sm" fw={500}>
                {ev.start ? ev.start.slice(0, 10) : "Unknown date"}
                {ev.end && ev.end.slice(0, 10) !== ev.start?.slice(0, 10)
                  ? ` → ${ev.end.slice(0, 10)}`
                  : ""}{" "}
                · {ev.count} item(s)
              </Text>
              <Text size="sm" c="dimmed" mt={4}>
                {formatPlace(ev.location)}
              </Text>
              <Text size="xs" c="dimmed" ff="monospace" mt={2}>
                Folder: {displayName}
              </Text>
              {ev.source_folders && ev.source_folders.length > 0 && (
                <Group gap={4} mt={4} wrap="wrap">
                  <Text size="xs" c="dimmed">
                    From:
                  </Text>
                  {ev.source_folders.slice(0, 4).map((sf) => (
                    <Badge key={sf} size="xs" variant="light" color="gray" style={{ textTransform: "none" }}>
                      {sf === "." ? "(root)" : sf}
                    </Badge>
                  ))}
                  {ev.source_folders.length > 4 && (
                    <Badge
                      size="xs"
                      variant="outline"
                      color="gray"
                      title={ev.source_folders.join("\n")}
                    >
                      +{ev.source_folders.length - 4} more
                    </Badge>
                  )}
                </Group>
              )}
              <Group mt="xs" gap="xs">
                <Button
                  size="xs"
                  variant="default"
                  onClick={() => {
                    setEditing(ev);
                    setForm({
                      name: ev.name ?? "",
                      country: ev.location?.country ?? "",
                      region: ev.location?.region ?? "",
                      city: ev.location?.city ?? "",
                      place: ev.location?.place ?? "",
                    });
                  }}
                >
                  Edit location
                </Button>
                <Button
                  size="xs"
                  variant="subtle"
                  onClick={() => {
                    setSelectedForSplit([]);
                    setInspectPage(0);
                    setInspectingId(ev.id);
                  }}
                >
                  Inspect / Split
                </Button>
                <Button
                  size="xs"
                  variant="subtle"
                  loading={regeocodingIds.has(ev.id)}
                  disabled={ev.has_gps === false || regeocodingIds.has(ev.id)}
                  title={
                    ev.has_gps === false
                      ? "No photos in this group have GPS coordinates"
                      : "Re-read location from GPS coordinates"
                  }
                  onClick={() => handleRegeocode(ev.id)}
                >
                  Location from GPS
                </Button>
                <Button
                  size="xs"
                  variant="subtle"
                  loading={reaskingIds.has(ev.id)}
                  disabled={reaskingIds.has(ev.id)}
                  onClick={() => handleReask(ev.id)}
                >
                  Ask AI again
                </Button>
              </Group>
            </Card>
          );
        })}
      </SimpleGrid>

      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        title="Edit event location (English)"
      >
        <Stack>
          <TextInput
            label="Event / Trip name (used for {event_name})"
            placeholder="e.g. BergamoComo2018"
            value={form.name ?? ""}
            onChange={(e) => setForm({ ...form, name: e.currentTarget.value })}
          />
          <TextInput
            label="Country"
            value={form.country ?? ""}
            onChange={(e) => setForm({ ...form, country: e.currentTarget.value })}
          />
          <TextInput
            label="Region"
            value={form.region ?? ""}
            onChange={(e) => setForm({ ...form, region: e.currentTarget.value })}
          />
          <TextInput
            label="City"
            value={form.city ?? ""}
            onChange={(e) => setForm({ ...form, city: e.currentTarget.value })}
          />
          <TextInput
            label="Place / Landmark"
            value={form.place ?? ""}
            onChange={(e) => setForm({ ...form, place: e.currentTarget.value })}
          />
          <Button onClick={() => saveLocation.mutate()} loading={saveLocation.isPending}>
            Save manual location
          </Button>
        </Stack>
      </Modal>

      <Modal
        opened={inspectingId !== null}
        onClose={() => setInspectingId(null)}
        title={
          detail.data?.name
            ? `${detail.data.name} (Event #${inspectingId ?? ""})`
            : `Event #${inspectingId ?? ""}`
        }
        size="lg"
      >
        <Stack>
          <Group justify="space-between">
            <Text size="sm" c="dimmed">
              Select photos to split into a separate event group.
              {detail.data?.total_members !== undefined &&
                ` Showing ${detail.data.members.length} of ${detail.data.total_members} item(s).`}
            </Text>
            {(detail.data?.total_members ?? 0) > INSPECT_PAGE_SIZE && (
              <Pagination
                size="xs"
                total={Math.ceil((detail.data?.total_members ?? 0) / INSPECT_PAGE_SIZE)}
                value={inspectPage + 1}
                onChange={(p) => setInspectPage(p - 1)}
              />
            )}
          </Group>
          {detail.isLoading && (
            <Group justify="center" py="md">
              <Loader size="sm" />
              <Text size="sm" c="dimmed">
                Loading event items...
              </Text>
            </Group>
          )}
          {detail.isError && (
            <Text size="sm" c="red">
              Failed to load event items: {(detail.error as Error).message}
            </Text>
          )}
          <SimpleGrid cols={4}>
            {detail.data?.members.map((m) => {
              const thumbSrc = inspectThumbs[m.id];
              const isThumbLoading = inspectLoadingThumbs.has(m.id);
              return (
                <Stack key={m.id} gap={4}>
                  {thumbSrc ? (
                    <img
                      src={thumbSrc}
                      alt={`asset ${m.id}`}
                      decoding="async"
                      style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 4 }}
                    />
                  ) : isThumbLoading ? (
                    <Skeleton style={{ width: "100%", aspectRatio: "1", borderRadius: 4 }} />
                  ) : (
                    <Group
                      justify="center"
                      align="center"
                      style={{
                        width: "100%",
                        aspectRatio: "1",
                        background: "#111",
                        borderRadius: 4,
                      }}
                    >
                      <Text size="xs" c="dimmed">
                        Preview unavailable
                      </Text>
                    </Group>
                  )}
                  <Checkbox
                    size="xs"
                    label={m.taken_at?.slice(0, 19).replace("T", " ") ?? `#${m.id}`}
                    checked={selectedForSplit.includes(m.id)}
                    onChange={(e) =>
                      setSelectedForSplit((prev) =>
                        e.currentTarget.checked ? [...prev, m.id] : prev.filter((x) => x !== m.id),
                      )
                    }
                  />
                </Stack>
              );
            })}
          </SimpleGrid>
          <Button
            disabled={selectedForSplit.length === 0}
            onClick={() => split.mutate()}
            loading={split.isPending}
          >
            Split {selectedForSplit.length} selected into new group
          </Button>
        </Stack>
      </Modal>
      {selectedIds.length > 0 && (
        <Affix position={{ bottom: 24, right: 24 }} zIndex={150}>
          <Paper shadow="md" withBorder radius="md" p="sm">
            <Group gap="sm">
              <Text size="sm" fw={500}>
                {selectedIds.length} selected
              </Text>
              <Button
                size="xs"
                disabled={selectedIds.length < 2}
                loading={mergeSelected.isPending}
                onClick={openMergeModal}
              >
                Merge selected ({selectedIds.length})
              </Button>
              <Button size="xs" variant="subtle" onClick={() => setSelectedIds([])}>
                Clear
              </Button>
            </Group>
          </Paper>
        </Affix>
      )}
      <Modal
        opened={mergeModalOpen}
        onClose={() => setMergeModalOpen(false)}
        title={`Merge ${selectedIds.length} event groups`}
      >
        <Stack>
          <Text size="sm" c="dimmed">
            Choose which group&apos;s name to keep for the merged group, or edit it below.
          </Text>
          <Radio.Group
            label="Take name from group"
            value={mergeTargetId}
            onChange={(val) => {
              setMergeTargetId(val);
              const chosen = selectedEvents.find((e) => String(e.id) === val);
              if (chosen) {
                setMergeName(chosen.name ?? `Event #${chosen.id}`);
              }
            }}
          >
            <Stack gap="xs" mt="xs">
              {selectedEvents.map((ev) => (
                <Radio
                  key={ev.id}
                  value={String(ev.id)}
                  label={`${ev.name ?? `Event #${ev.id}`} (${ev.count} item(s))`}
                />
              ))}
            </Stack>
          </Radio.Group>
          <TextInput
            label="Merged group name"
            value={mergeName}
            onChange={(e) => setMergeName(e.currentTarget.value)}
          />
          <Group justify="flex-end" mt="xs">
            <Button variant="default" onClick={() => setMergeModalOpen(false)}>
              Cancel
            </Button>
            <Button
              loading={mergeSelected.isPending}
              disabled={!mergeName.trim()}
              onClick={() =>
                mergeSelected.mutate({
                  target_group_id: mergeTargetId ? Number(mergeTargetId) : undefined,
                  name: mergeName.trim(),
                })
              }
            >
              Merge {selectedIds.length} groups
            </Button>
          </Group>
        </Stack>
      </Modal>
      <ResetConfirmModal
        step={resetStep}
        onClose={() => setResetStep(null)}
        onSuccess={() => setSelectedIds([])}
      />
    </Stack>
  );
}
