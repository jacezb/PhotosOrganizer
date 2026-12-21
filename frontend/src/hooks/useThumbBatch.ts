import { useEffect, useMemo, useState } from "react";
import { api, type Asset } from "../api/client";

const CHUNK_SIZE = 16;
const DEBOUNCE_MS = 150;
const MAX_CACHE_ENTRIES = 1000;

const thumbCache = new Map<string, string>();

function cacheKey(a: Asset): string {
  return a.thumb_url ?? String(a.id);
}

function setCached(key: string, dataUrl: string) {
  if (thumbCache.size >= MAX_CACHE_ENTRIES) {
    const first = thumbCache.keys().next().value;
    if (first !== undefined) thumbCache.delete(first);
  }
  thumbCache.set(key, dataUrl);
}

export function clearThumbBatchCache() {
  thumbCache.clear();
}

export function useThumbBatch(members: Asset[]) {
  const [loaded, setLoaded] = useState<Record<number, string>>({});
  const [loadingIds, setLoadingIds] = useState<Set<number>>(() => new Set());

  const membersKey = useMemo(
    () => members.map((m) => `${m.id}:${cacheKey(m)}`).join(","),
    [members],
  );

  useEffect(() => {
    const initial: Record<number, string> = {};
    const missing: Asset[] = [];
    for (const m of members) {
      const cached = thumbCache.get(cacheKey(m));
      if (cached) {
        initial[m.id] = cached;
      } else {
        missing.push(m);
      }
    }
    setLoaded(initial);

    if (missing.length === 0) {
      setLoadingIds(new Set());
      return;
    }

    setLoadingIds(new Set(missing.map((m) => m.id)));

    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void (async () => {
        for (let i = 0; i < missing.length; i += CHUNK_SIZE) {
          if (controller.signal.aborted) break;
          const chunk = missing.slice(i, i + CHUNK_SIZE);
          try {
            const res = await api.fetchThumbBatch(
              chunk.map((m) => m.id),
              controller.signal,
            );
            if (controller.signal.aborted) break;
            const nextBatch: Record<number, string> = {};
            for (const m of chunk) {
              const url = res.thumbs[String(m.id)];
              if (url) {
                setCached(cacheKey(m), url);
                nextBatch[m.id] = url;
              }
            }
            setLoaded((prev) => ({ ...prev, ...nextBatch }));
          } catch {
            if (controller.signal.aborted) break;
          } finally {
            if (!controller.signal.aborted) {
              setLoadingIds((prev) => {
                const next = new Set(prev);
                for (const m of chunk) next.delete(m.id);
                return next;
              });
            }
          }
        }
      })();
    }, DEBOUNCE_MS);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [membersKey]);

  return { thumbs: loaded, loadingIds };
}
