import { Alert, Badge, Group, Paper, Stack, Table, Text } from "@mantine/core";
import type { OrganizePreview } from "../api/client";

function formatGB(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

interface FolderTreePreviewProps {
  preview: OrganizePreview;
}

export function FolderTreePreview({ preview }: FolderTreePreviewProps) {
  return (
    <Stack>
      {!preview.enough_space && (
        <Alert color="red">Not enough free disk space on target drive.</Alert>
      )}
      <Group>
        <Badge size="lg">{preview.file_count} files to copy</Badge>
        <Badge size="lg" color="orange">
          {preview.excluded_duplicates} duplicates excluded
        </Badge>
        <Badge size="lg" variant="light">
          Size: {formatGB(preview.total_bytes)}
        </Badge>
        {preview.free_bytes !== null && (
          <Badge size="lg" variant="light" color={preview.enough_space ? "green" : "red"}>
            Free: {formatGB(preview.free_bytes)}
          </Badge>
        )}
      </Group>

      {preview.sample_files && preview.sample_files.length > 0 && (
        <Paper withBorder p="sm">
          <Text size="sm" fw={500} mb={4}>
            Sample output paths
          </Text>
          {preview.sample_files.map((p) => (
            <Text key={p} size="xs" ff="monospace">
              {p}
            </Text>
          ))}
        </Paper>
      )}

      <Paper withBorder p="sm">
        <Table striped>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Target folder</Table.Th>
              <Table.Th>Files</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {preview.folders.map((f) => (
              <Table.Tr key={f.folder}>
                <Table.Td ff="monospace">{f.folder}</Table.Td>
                <Table.Td>{f.count}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Paper>
    </Stack>
  );
}
