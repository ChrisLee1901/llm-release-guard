export const MAX_BYTES = 10 * 1024 * 1024;
export const MAX_LINES = 20_000;

export type Loaded = { name: string; text: string; lines: number };
export type Refused = { problem: "big" | "lines" | "read"; name: string; lines?: number };

/** Checks the limits before anything is handed to Python. */
export async function readFile(file: File): Promise<Loaded | Refused> {
  const { name } = file;
  if (file.size > MAX_BYTES) return { problem: "big", name };
  let text: string;
  try {
    // the byte order mark stays, so that the file id is the one `lrg gate` gives
    text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
  } catch {
    return { problem: "read", name };
  }
  const lines = text.split(/[\r\n]/).filter((line) => line.trim()).length;
  return lines > MAX_LINES ? { problem: "lines", name, lines } : { name, text, lines };
}
