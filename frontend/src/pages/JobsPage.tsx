import { Alert, Badge, Button, Group, Paper, Progress, Stack, Text, Title } from "@mantine/core";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Job } from "../api/client";

export function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [lost, setLost] = useState(false);

  useEffect(() => {
    const es = new EventSource("/api/jobs/stream");
    es.onmessage = (e) => {
      setLost(false);
      setJobs(JSON.parse(e.data) as Job[]);
    };
    es.onerror = () => setLost(true);
    return () => es.close();
  }, []);

  return (
    <Stack>
      <Title order={2}>Jobs</Title>
      {lost && <Alert color="yellow">Connection to the server lost. Reconnecting…</Alert>}
      {jobs.length === 0 && <Text c="dimmed">No jobs yet.</Text>}
      {jobs.map((j) => (
        <Paper key={j.id} withBorder p="sm">
          <Group justify="space-between">
            <Text fw={500}>{j.kind}</Text>
            <Badge>{j.status}</Badge>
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
        </Paper>
      ))}
    </Stack>
  );
}
