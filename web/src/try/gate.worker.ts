// Runs the repo's own Python gate. Everything is fetched from this site before the first job; a job fetches nothing.
import { loadPyodide } from "pyodide";
import { asset } from "../useJson";
import type { Job, Message } from "./protocol";

const send = (message: Message) => self.postMessage(message);

async function load() {
  const [python, wheel] = await Promise.all([
    loadPyodide({ indexURL: new URL(asset("pyodide/"), location.origin).href }),
    fetch(asset("py/lrg.whl")).then((r) => {
      if (!r.ok) throw new Error(`lrg.whl: ${r.status}`);
      return r.arrayBuffer();
    }),
  ]);
  python.unpackArchive(wheel, "wheel");
  return python.pyimport("lrg.core.browser").run as (contract: string, stable: string, candidate: string) => string;
}

const gate = load();
gate.then(
  () => send({ type: "ready" }),
  (error: unknown) => {
    console.error(error);
    send({ type: "load-failed" });
  },
);

self.onmessage = async ({ data }: MessageEvent<Job>) => {
  try {
    const run = await gate;
    send({ type: "answer", json: run(data.contract, data.stable, data.candidate) });
  } catch (error) {
    console.error(error);
    send({ type: "crash" });
  }
};
