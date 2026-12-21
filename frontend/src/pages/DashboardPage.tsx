import {
  Badge,
  Button,
  Card,
  Group,
  SimpleGrid,
  Stack,
  Stepper,
  Text,
  Title,
} from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type ResetStep } from "../api/client";
import { ResetConfirmModal } from "../components/ResetConfirmModal";

export function DashboardPage() {
  const nav = useNavigate();
  const [resetStep, setResetStep] = useState<ResetStep | null>(null);
  const sources = useQuery({ queryKey: ["sources"], queryFn: api.listSources });
  const stats = useQuery({ queryKey: ["stats"], queryFn: api.stats });
  const estimate = useQuery({ queryKey: ["llm-estimate"], queryFn: api.llmEstimate });

  const hasSources = (sources.data?.length ?? 0) > 0;
  const hasAssets = (stats.data?.assets ?? 0) > 0;
  const hasEvents = (stats.data?.event_groups ?? 0) > 0;
  const pendingDups = stats.data?.pending_duplicate_groups ?? 0;

  let activeStep = 0;
  if (hasSources) activeStep = 1;
  if (hasAssets) activeStep = 2;
  if (hasEvents && pendingDups === 0) activeStep = 3;

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Dashboard</Title>
        <Button variant="light" color="red" onClick={() => setResetStep("all")}>
          Reset all progress
        </Button>
      </Group>
      <Text c="dimmed">
        Follow the steps below to scan, deduplicate, geolocate, and organize your photos and videos.
        Originals in source folders are never modified.
      </Text>

      <Stepper active={activeStep} allowNextStepsSelect={false}>
        <Stepper.Step label="1. Sources" description="Pick photo/video folders" />
        <Stepper.Step label="2. Scan & Dedup" description="Read metadata & find duplicates" />
        <Stepper.Step label="3. Events & AI" description="Geocode & describe GPS-less groups" />
        <Stepper.Step label="4. Organize" description="Preview & copy without duplicates" />
      </Stepper>

      <SimpleGrid cols={{ base: 2, sm: 4 }}>
        <Card withBorder>
          <Text size="xs" c="dimmed">
            Assets (photos/videos)
          </Text>
          <Title order={3}>{stats.data?.assets ?? 0}</Title>
        </Card>
        <Card withBorder>
          <Text size="xs" c="dimmed">
            Pending duplicate groups
          </Text>
          <Title order={3}>{pendingDups}</Title>
        </Card>
        <Card withBorder>
          <Text size="xs" c="dimmed">
            With GPS
          </Text>
          <Title order={3}>{stats.data?.with_gps ?? 0}</Title>
        </Card>
        <Card withBorder>
          <Text size="xs" c="dimmed">
            Groups needing AI
          </Text>
          <Title order={3}>{estimate.data?.pending_groups ?? 0}</Title>
        </Card>
      </SimpleGrid>

      <Card withBorder>
        <Group justify="space-between">
          <Stack gap={4}>
            <Badge variant="light">Next recommended step</Badge>
            {!hasSources && <Text>Add at least one source folder to begin.</Text>}
            {hasSources && !hasAssets && <Text>Run a scan to read metadata and build the library.</Text>}
            {hasAssets && pendingDups > 0 && (
              <Text>Review {pendingDups} pending duplicate group(s) or apply a rule.</Text>
            )}
            {hasAssets && pendingDups === 0 && !hasEvents && (
              <Text>Group photos into events and reverse-geocode GPS coordinates.</Text>
            )}
            {hasAssets && pendingDups === 0 && hasEvents && (
              <Text>
                {(estimate.data?.pending_groups ?? 0) > 0
                  ? "Analyze GPS-less event groups with AI, or jump straight to Organize."
                  : "Ready to preview and copy into your semantic folder structure."}
              </Text>
            )}
          </Stack>
          <Group>
            {!hasSources && <Button onClick={() => nav("/sources")}>Add folders</Button>}
            {hasSources && !hasAssets && <Button onClick={() => nav("/sources")}>Go to Scan</Button>}
            {hasAssets && pendingDups > 0 && (
              <Button onClick={() => nav("/duplicates")}>Review duplicates</Button>
            )}
            {hasAssets && pendingDups === 0 && (
              <Button onClick={() => nav(hasEvents ? "/organize" : "/events")}>
                {hasEvents ? "Organize & Copy" : "Group events"}
              </Button>
            )}
          </Group>
        </Group>
      </Card>
      <ResetConfirmModal step={resetStep} onClose={() => setResetStep(null)} />
    </Stack>
  );
}
