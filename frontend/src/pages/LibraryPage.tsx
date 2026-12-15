import { Badge, Button, Group, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

const PAGE = 60;

export function LibraryPage() {
  const stats = useQuery({ queryKey: ["stats"], queryFn: api.stats });
  const assets = useInfiniteQuery({
    queryKey: ["assets"],
    queryFn: ({ pageParam }) => api.assets(pageParam, PAGE),
    initialPageParam: 0,
    getNextPageParam: (last, all) => {
      const loaded = all.length * PAGE;
      return loaded < last.total ? loaded : undefined;
    },
  });
  const items = assets.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <Stack>
      <Title order={2}>Library</Title>
      <Group>
        <Badge variant="light">{stats.data?.assets ?? 0} photos / videos</Badge>
        <Badge variant="light">{stats.data?.files ?? 0} files</Badge>
        <Badge variant="light" color="green">
          {stats.data?.with_gps ?? 0} with GPS
        </Badge>
        <Button component="a" href="/api/reports/originals.csv" size="xs" variant="default">
          Originals inventory (CSV)
        </Button>
        <Button
          component="a"
          href="/api/reports/originals-move-script.ps1"
          size="xs"
          variant="default"
        >
          Backup move script
        </Button>
      </Group>
      {items.length === 0 && !assets.isLoading && (
        <Text c="dimmed">Nothing scanned yet. Add folders on the Sources page and run a scan.</Text>
      )}
      <SimpleGrid cols={{ base: 2, sm: 4, lg: 6 }}>
        {items.map((a) => (
          <Stack key={a.id} gap={2}>
            <img
              src={a.thumb_url ?? `/api/thumbs/${a.id}`}
              alt={a.files[0]?.path ?? `asset ${a.id}`}
              loading="lazy"
              style={{ width: "100%", aspectRatio: "1", objectFit: "cover", borderRadius: 6 }}
            />
            <Text size="xs" c="dimmed">
              {a.taken_at?.slice(0, 10) ?? "no date"}
              {a.media_kind === "video" ? " · video" : ""}
            </Text>
          </Stack>
        ))}
      </SimpleGrid>
      {assets.hasNextPage && (
        <Button variant="default" onClick={() => assets.fetchNextPage()}>
          Load more
        </Button>
      )}
    </Stack>
  );
}
