import { Alert, Badge, Button, Group, Paper, Progress, Stack, Text, Title } from "@mantine/core";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Job } from "../api/client";

const STATUS_COLOR: Record<string, string> = {
  done: "green",
  running: "blue",
  paused: "yellow",
  failed: "red",
  cancelled: "gray",
  interrupted: "orange",
  queued: "gray",
};

const RESTARTABLE = new Set(["failed", "interrupted", "cancelled"]);

export function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [lost, setLost] = useState(false);
  const [restartingId, setRestartingId] = useState<number | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    const es = new EventSource("/api/jobs/stream");
    es.onmessage = (e) => {
      setLost(false);
      setJobs(JSON.parse(e.data) as Job[]);
    };
    es.onerror = () => setLost(true);
    return () => es.close();
  }, []);

  const handleRestart = (jobId: number) => {
    setActionError(null);
    setRestartingId(jobId);
    void api
      .restartJob(jobId)
      .catch((err: unknown) => {
        setActionError(err instanceof Error ? err.message : "Failed to restart job");
      })
      .finally(() => {
        setRestartingId((cur) => (cur === jobId ? null : cur));
      });
  };

  return (
    <Stack>
      <Title order={2}>Jobs</Title>
      {lost && <Alert color="yellow">Connection to the server lost. Reconnecting…</Alert>}
      {actionError && (
        <Alert color="red" withCloseButton onClose={() => setActionError(null)}>
          {actionError}
        </Alert>
      )}
      {jobs.length === 0 && <Text c="dimmed">No jobs yet.</Text>}
      {jobs.map((j) => (
        <Paper key={j.id} withBorder p="sm">
          <Group justify="space-between">
            <Text fw={500}>{j.kind}</Text>
            <Badge color={STATUS_COLOR[j.status] ?? "gray"}>{j.status}</Badge>
          </Group>
          <Progress mt="xs" value={j.total ? (100 * j.done) / j.total : 0} />
          <Text size="xs" c="dimmed">
            {j.done} / {j.total} {j.current ?? ""}
          </Text>
          {j.error && <Text c="red">{j.error}</Text>}
          {(j.status === "running" || j.status === "paused") && (
            <Group mt="xs" gap="xs">
              {j.status === "running" ? (
                <Button size="xs" variant="default" onClick={() => api.jobAction(j.id, "pause")}>
                  Pause
                </Button>
              ) : (
                <Button size="xs" variant="default" onClick={() => api.jobAction(j.id, "resume")}>
                  Resume
                </Button>
              )}
              <Button size="xs" color="red" variant="light" onClick={() => api.jobAction(j.id, "cancel")}>
                Cancel
              </Button>
            </Group>
          )}
          {RESTARTABLE.has(j.status) && (
            <Group mt="xs" gap="xs">
              <Button
                size="xs"
                variant="light"
                loading={restartingId === j.id}
                onClick={() => handleRestart(j.id)}
              >
                Restart
              </Button>
            </Group>
          )}
        </Paper>
      ))}
    </Stack>
  );
}
