import {
  Badge,
  Button,
  Card,
  Checkbox,
  Group,
  Modal,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type EventSummary, type LocationInfo } from "../api/client";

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
  const [editing, setEditing] = useState<EventSummary | null>(null);
  const [inspectingId, setInspectingId] = useState<number | null>(null);
  const [selectedForSplit, setSelectedForSplit] = useState<number[]>([]);
  const [form, setForm] = useState<LocationInfo>({
    country: "",
    region: "",
    city: "",
    place: "",
  });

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

  const reask = useMutation({
    mutationFn: (id: number) => api.reaskEvent(id, 3),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["events"] });
      qc.invalidateQueries({ queryKey: ["llm-estimate"] });
    },
  });

  const detail = useQuery({
    queryKey: ["event-detail", inspectingId],
    queryFn: () => api.getEvent(inspectingId!),
    enabled: inspectingId !== null,
  });

  const runEvents = useMutation({
    mutationFn: () => api.startJob("events"),
    onSuccess: () => nav("/jobs"),
  });

  const saveLocation = useMutation({
    mutationFn: () =>
      api.updateEventLocation(editing!.id, {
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
    <Stack>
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
        </Group>
      </Group>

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

      {events.data?.items.length === 0 && !events.isLoading && (
        <Text c="dimmed">
          No event groups yet. Run “Group events &amp; geocode” after scanning your folders.
        </Text>
      )}

      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
        {events.data?.items.map((ev) => (
          <Card key={ev.id} withBorder padding="sm">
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
            <Group justify="space-between">
              <Text size="sm" fw={500}>
                {ev.start ? ev.start.slice(0, 10) : "Unknown date"} · {ev.count} item(s)
              </Text>
              <Badge color={STATUS_COLOR[ev.status] ?? "gray"}>{ev.status}</Badge>
            </Group>
            <Text size="sm" c="dimmed" mt={4}>
              {formatPlace(ev.location)}
            </Text>
            <Group mt="xs" gap="xs">
              <Button
                size="xs"
                variant="default"
                onClick={() => {
                  setEditing(ev);
                  setForm({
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
                  setInspectingId(ev.id);
                }}
              >
                Inspect / Split
              </Button>
              <Button
                size="xs"
                variant="subtle"
                loading={reask.isPending}
                onClick={() => reask.mutate(ev.id)}
              >
                Ask AI again
              </Button>
            </Group>
          </Card>
        ))}
      </SimpleGrid>

      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        title="Edit event location (English)"
      >
        <Stack>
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
        title={`Event #${inspectingId ?? ""}`}
        size="lg"
      >
        <Stack>
          <Text size="sm" c="dimmed">
            Select photos to split into a separate event group.
          </Text>
          <SimpleGrid cols={4}>
            {detail.data?.members.map((m) => (
              <Stack key={m.id} gap={4}>
                <img
                  src={`/api/thumbs/${m.id}`}
                  alt={`asset ${m.id}`}
                  style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 4 }}
                />
                <Checkbox
                  size="xs"
                  label={m.taken_at?.slice(11, 19) ?? `#${m.id}`}
                  checked={selectedForSplit.includes(m.id)}
                  onChange={(e) =>
                    setSelectedForSplit((prev) =>
                      e.currentTarget.checked ? [...prev, m.id] : prev.filter((x) => x !== m.id),
                    )
                  }
                />
              </Stack>
            ))}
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
    </Stack>
  );
}
