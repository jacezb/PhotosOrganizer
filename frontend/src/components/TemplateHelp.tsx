import { Badge, Button, Collapse, Group, Paper, Stack, Text } from "@mantine/core";
import { useState } from "react";

export const FALLBACK_DEFAULT_FOLDER_TEMPLATE =
  '{event_name|city|region|natural_area|"Other"}';

export const FALLBACK_DEFAULT_FILENAME_TEMPLATE =
  "{date_compact}_{time_compact}_{country}_{city|event_name|place}_{orig_stem}";

interface TokenDef {
  token: string;
  desc: string;
}

const FOLDER_GROUPS: { title: string; tokens: TokenDef[] }[] = [
  {
    title: "Date",
    tokens: [
      { token: "{year}", desc: "4-digit year (or Unknown date)" },
      { token: "{month:02}", desc: "Zero-padded month (01–12)" },
      { token: "{month_name}", desc: "English month name (July)" },
      { token: "{day}", desc: "Day of month (1–31)" },
      { token: "{date}", desc: "YYYY-MM-DD" },
    ],
  },
  {
    title: "Location & Event",
    tokens: [
      { token: "{country}", desc: "Country in English" },
      { token: "{region}", desc: "Region / state / voivodeship" },
      { token: "{city}", desc: "City or town" },
      { token: "{district}", desc: "District / neighborhood" },
      { token: "{landmark}", desc: "Landmark or architecture" },
      { token: "{place}", desc: "Place / landmark name" },
      { token: "{natural_area}", desc: "Mountains, lake, park, etc." },
      { token: "{event_name}", desc: "Event / trip name (from folder or edit)" },
      { token: "{source_context}", desc: "AI-extracted source folder label" },
    ],
  },
  {
    title: "File & Camera",
    tokens: [
      { token: "{format}", desc: "Mapped format (JPG, PEF, MP4…; recommended last)" },
      { token: "{media_type}", desc: "photo or video" },
      { token: "{camera}", desc: "Camera make & model" },
    ],
  },
];

const FILENAME_TOKENS: TokenDef[] = [
  { token: "{date_compact}", desc: "YYYYMMDD (capture date)" },
  { token: "{time_compact}", desc: "HHMMSS (capture time)" },
  { token: "{country}", desc: "Country" },
  { token: "{city}", desc: "City" },
  { token: "{event_name}", desc: "Event / trip name" },
  { token: "{place}", desc: "Place / landmark" },
  { token: "{source_context}", desc: "AI source folder label" },
  { token: "{orig_stem}", desc: "Original filename without extension" },
];

export function toggleSourceContextInTemplate(template: string, enabled: boolean): string {
  const parts = template
    .replace(/\\/g, "/")
    .split("/")
    .map((p) => p.trim())
    .filter(Boolean);

  if (enabled) {
    if (template.includes("{source_context}")) return template;
    if (parts.length > 0 && parts[parts.length - 1] === "{format}") {
      return [...parts.slice(0, -1), "{source_context}", "{format}"].join("/");
    }
    return [...parts, "{source_context}"].join("/");
  }

  return parts.filter((p) => p !== "{source_context}").join("/");
}

interface TemplateHelpProps {
  mode: "folder" | "filename";
  onInsert?: (token: string) => void;
}

export function TemplateHelp({ mode, onInsert }: TemplateHelpProps) {
  const [open, setOpen] = useState(false);

  if (mode === "filename") {
    return (
      <Stack gap={4}>
        <Group gap="xs">
          <Button size="compact-xs" variant="subtle" onClick={() => setOpen((v) => !v)}>
            {open ? "Hide filename keywords" : "Show available filename keywords"}
          </Button>
          <Text size="xs" c="dimmed">
            Use <code>|</code> for fallbacks (e.g. <code>{"{city|event_name|place}"}</code>). Empty
            tokens collapse automatically.
          </Text>
        </Group>
        <Collapse in={open}>
          <Paper withBorder p="xs">
            <Group gap={6} wrap="wrap">
              {FILENAME_TOKENS.map((t) => (
                <Badge
                  key={t.token}
                  variant="light"
                  style={{ cursor: onInsert ? "pointer" : "default", textTransform: "none" }}
                  title={t.desc}
                  onClick={() => onInsert?.(t.token)}
                >
                  {t.token} — {t.desc}
                </Badge>
              ))}
            </Group>
          </Paper>
        </Collapse>
      </Stack>
    );
  }

  return (
    <Stack gap={4}>
      <Group gap="xs">
        <Button size="compact-xs" variant="subtle" onClick={() => setOpen((v) => !v)}>
          {open ? "Hide available keywords" : "Show available keywords & syntax"}
        </Button>
        <Text size="xs" c="dimmed">
          Every path level is configured directly in this template (click a keyword to insert).
        </Text>
      </Group>
      <Collapse in={open}>
        <Paper withBorder p="sm">
          <Stack gap="xs">
            {FOLDER_GROUPS.map((grp) => (
              <Stack key={grp.title} gap={4}>
                <Text size="xs" fw={600}>
                  {grp.title}
                </Text>
                <Group gap={6} wrap="wrap">
                  {grp.tokens.map((t) => (
                    <Badge
                      key={t.token}
                      variant="light"
                      style={{ cursor: onInsert ? "pointer" : "default", textTransform: "none" }}
                      title={t.desc}
                      onClick={() => onInsert?.(t.token)}
                    >
                      {t.token} — {t.desc}
                    </Badge>
                  ))}
                </Group>
              </Stack>
            ))}
            <Text size="xs" c="dimmed">
              Syntax: separate folders with <code>/</code>; use <code>|</code> for fallbacks with
              optional quoted default (<code>{'{city|region|"Other"}'}</code>); use{" "}
              <code>{'{" - " + landmark?}'}</code> for an optional suffix omitted when empty. Empty
              folder segments are skipped automatically.
            </Text>
          </Stack>
        </Paper>
      </Collapse>
    </Stack>
  );
}
