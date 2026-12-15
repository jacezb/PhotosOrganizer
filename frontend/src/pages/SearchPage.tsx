import {
  Badge,
  Button,
  Card,
  Group,
  Modal,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type ResetStep, type SearchHit } from "../api/client";
import { ResetConfirmModal } from "../components/ResetConfirmModal";

export function SearchPage() {
  const nav = useNavigate();
  const [queryText, setQueryText] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [country, setCountry] = useState("");
  const [mediaKind, setMediaKind] = useState<string | null>(null);
  const [active, setActive] = useState<SearchHit | null>(null);
  const [resetStep, setResetStep] = useState<ResetStep | null>(null);

  const results = useQuery({
    queryKey: ["search", submitted, country, mediaKind],
    queryFn: () =>
      api.search({
        q: submitted,
        country: country.trim() || undefined,
        media_kind: mediaKind || undefined,
      }),
    enabled: submitted.trim().length > 0,
  });

  const indexJob = useMutation({
    mutationFn: () => api.startJob("index"),
    onSuccess: () => nav("/jobs"),
  });

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Search</Title>
        <Group>
          <Button variant="default" onClick={() => indexJob.mutate()} loading={indexJob.isPending}>
            Build / refresh search index
          </Button>
          <Button variant="light" color="red" onClick={() => setResetStep("index")}>
            Reset search index
          </Button>
        </Group>
      </Group>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          setSubmitted(queryText);
        }}
      >
        <Group align="flex-end">
          <TextInput
            label="Describe what you are looking for"
            placeholder="e.g. castle in Krakow, snowy mountains, Eiffel tower..."
            value={queryText}
            onChange={(e) => setQueryText(e.currentTarget.value)}
            style={{ flex: 2 }}
          />
          <TextInput
            label="Country (optional)"
            placeholder="Poland"
            value={country}
            onChange={(e) => setCountry(e.currentTarget.value)}
            style={{ flex: 1 }}
          />
          <Select
            label="Media"
            clearable
            placeholder="All"
            data={[
              { value: "photo", label: "Photos" },
              { value: "video", label: "Videos" },
            ]}
            value={mediaKind}
            onChange={setMediaKind}
          />
          <Button type="submit">Search</Button>
        </Group>
      </form>

      {submitted && !results.isLoading && results.data?.items.length === 0 && (
        <Text c="dimmed">
          No matches found. Make sure you ran “Build / refresh search index” after scanning/AI.
        </Text>
      )}

      <SimpleGrid cols={{ base: 2, sm: 3, lg: 5 }}>
        {results.data?.items.map((h) => (
          <Card
            key={h.asset_id}
            withBorder
            padding="xs"
            style={{ cursor: "pointer" }}
            onClick={() => setActive(h)}
          >
            <Card.Section>
              <img
                src={`/api/thumbs/${h.asset_id}`}
                alt={h.description || `asset ${h.asset_id}`}
                style={{ width: "100%", aspectRatio: "1", objectFit: "cover" }}
              />
            </Card.Section>
            <Stack gap={2} mt="xs">
              <Group justify="space-between">
                <Text size="xs" fw={500}>
                  {[h.city, h.country].filter(Boolean).join(", ") || "Unknown location"}
                </Text>
                <Badge size="xs" variant="light">
                  {h.taken_at?.slice(0, 10) ?? ""}
                </Badge>
              </Group>
              <Text size="xs" c="dimmed" lineClamp={2}>
                {h.description}
              </Text>
            </Stack>
          </Card>
        ))}
      </SimpleGrid>

      <Modal
        opened={active !== null}
        onClose={() => setActive(null)}
        title={[active?.place, active?.city, active?.country].filter(Boolean).join(" · ") || "Photo"}
        size="lg"
      >
        {active && (
          <Stack>
            <img
              src={`/api/thumbs/${active.asset_id}`}
              alt={active.description}
              style={{ width: "100%", maxHeight: 420, objectFit: "contain" }}
            />
            <Text size="sm">{active.description}</Text>
            <Text size="xs" c="dimmed">
              Date: {active.taken_at ?? "Unknown"} · Type: {active.media_kind} · Score:{" "}
              {active.score}
            </Text>
          </Stack>
        )}
      </Modal>
      <ResetConfirmModal
        step={resetStep}
        onClose={() => setResetStep(null)}
        onSuccess={() => setSubmitted("")}
      />
    </Stack>
  );
}
