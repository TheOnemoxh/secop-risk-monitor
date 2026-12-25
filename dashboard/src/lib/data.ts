import { useCallback, useEffect, useState } from "react";

const BASE = `${import.meta.env.BASE_URL}data/`;
const cache = new Map<string, Promise<unknown>>();

export function dataUrl(file: string): string {
  return BASE + file;
}

export function load<T>(file: string): Promise<T> {
  let p = cache.get(file);
  if (!p) {
    p = fetch(BASE + file).then((r) => {
      if (!r.ok) throw new Error(`${file}: HTTP ${r.status}`);
      return r.json();
    });
    // A failed request must not stay cached, or "retry" would replay the error.
    p.catch(() => cache.delete(file));
    cache.set(file, p);
  }
  return p as Promise<T>;
}

export type Loaded<T> =
  | { status: "loading" }
  | { status: "error"; error: string; retry: () => void }
  | { status: "ready"; data: T };

export function useData<T>(file: string | null): Loaded<T> {
  // The state remembers which file it belongs to, so switching pages never
  // hands one page the previous page's data while the new file loads.
  const [state, setState] = useState<{ file: string | null; value: Loaded<T> }>({
    file: null,
    value: { status: "loading" },
  });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => {
    if (file) cache.delete(file);
    setState({ file: null, value: { status: "loading" } });
    setAttempt((n) => n + 1);
  }, [file]);
  useEffect(() => {
    if (!file) return;
    let alive = true;
    load<T>(file).then(
      (data) => alive && setState({ file, value: { status: "ready", data } }),
      (e: unknown) => alive && setState({ file, value: { status: "error", error: String(e), retry } }),
    );
    return () => {
      alive = false;
    };
  }, [file, attempt, retry]);
  return state.file === file ? state.value : { status: "loading" };
}

/** Hours since an ISO timestamp (Infinity when it cannot be parsed). */
export function ageHours(iso: string, now: Date = new Date()): number {
  const t = Date.parse(iso);
  return Number.isNaN(t) ? Infinity : (now.getTime() - t) / 3_600_000;
}

/** RFC 4180 CSV with a BOM so Excel opens accents correctly. */
export function toCsv(header: string[], rows: (string | number | boolean | null | undefined)[][]): string {
  const cell = (v: string | number | boolean | null | undefined) => {
    const s = v == null ? "" : String(v);
    return /[",\n\r;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return "\uFEFF" + [header, ...rows].map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n";
}

export function download(filename: string, text: string, type = "text/csv;charset=utf-8"): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
