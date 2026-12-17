import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { captureMicrophone } from "./microphone";
import { listenForSpeech } from "./wake";

type Outcome = { status: string; message: string; data?: unknown; duration_ms?: number;
  transcript?: string; audio?: string; audio_error?: string; stt_ms?: number; tts_ms?: number };
declare global {
  interface Window {
    nexus: { health(): Promise<unknown>; command(text: string): Promise<Outcome>; cancel(): Promise<void>;
      onTalk(listener: (pressed: boolean) => void): () => void;
      voiceStatus(): Promise<{available: boolean; message: string | null}>;
      voiceCommand(audio: Uint8Array, wake?: boolean): Promise<Outcome>;
      voiceWake(audio: Uint8Array): Promise<{ detected?: boolean; has_command?: boolean }>;
      indexDocument(name: string, content: Uint8Array): Promise<Outcome> };
  }
}

const commands = [
  "Open Chrome", "Open Notepad", "Open Calculator", "Open VS Code",
  "Take a screenshot", "List running applications", "Report available RAM", "System status",
];

type Application = { pid: number; exe: string; ram_bytes: number; cpu_seconds: number };
type Resources = {
  cpu_percent: number;
  ram: { available_bytes: number; total_bytes: number };
  disk: { free_bytes: number; total_bytes: number };
  gpus: string[];
  applications: Application[];
};

function ApplicationList({ apps }: { apps: Application[] }) {
  if (!apps.length) return null;
  return <ul className="apps">{apps.map(app => <li key={app.pid}>
    <strong>{app.exe} <small>PID {app.pid}</small></strong>
    <span>{(app.ram_bytes / 1024 ** 2).toFixed(1)} MiB · {app.cpu_seconds.toFixed(1)} CPU s</span>
  </li>)}</ul>;
}

function ResultData({ value }: { value: unknown }) {
  if (value && typeof value === "object") {
    if ("notes" in value && Array.isArray(value.notes))
      return <ul>{value.notes.map(note => <li key={note.id}>#{note.id} {note.text}</li>)}</ul>;
    if ("documents" in value && Array.isArray(value.documents))
      return <ul>{value.documents.map(doc => <li key={doc.id}>#{doc.id} {doc.name} · {doc.chunks} passages</li>)}</ul>;
    if ("sources" in value && Array.isArray(value.sources))
      return <ul>{value.sources.map(source => <li key={source.reference}>
        <strong>[{source.reference}] {source.name} · {source.location}</strong>
        <p>{source.excerpt}</p>
      </li>)}</ul>;
    if ("semantic" in value && "id" in value && "name" in value)
      return <p>Document #{String(value.id)} · {value.semantic ? "Keyword and semantic search" : "Keyword search"}</p>;
  }
  if (Array.isArray(value)) return <ApplicationList apps={value} />;
  if (value && typeof value === "object" && "browser_tabs" in value && Array.isArray(value.browser_tabs)) {
    return <ul>{value.browser_tabs.map(tab => <li key={tab.number}>
      {tab.number}. {tab.browser_title || tab.browser_url}{tab.active ? " (active)" : ""}
    </li>)}</ul>;
  }
  if (value && typeof value === "object" && "browser_title" in value) {
    return <>
      <p className="path">{String(value.browser_title || "")}</p>
      {"browser_url" in value && <p className="path voice-note">{String(value.browser_url || "")}</p>}
      {"browser_text" in value && <p className="path">{String(value.browser_text)}</p>}
      {"browser_truncated" in value && value.browser_truncated === true && <p className="voice-note">Limited to a page excerpt.</p>}
      {"browser_links" in value && Array.isArray(value.browser_links) &&
        <ul>{value.browser_links.map((label, index) => <li key={index}>{label}</li>)}</ul>}
    </>;
  }
  if (value && typeof value === "object" && "path" in value) {
    return <p className="path">{String(value.path)}</p>;
  }
  if (value && typeof value === "object" && "cpu_percent" in value) {
    const sample = value as Resources;
    const gib = (bytes: number) => `${(bytes / 1024 ** 3).toFixed(1)} GiB`;
    return <>
      <dl className="resources">
        <dt>CPU</dt><dd>{sample.cpu_percent}%</dd>
        <dt>RAM available</dt><dd>{gib(sample.ram.available_bytes)} of {gib(sample.ram.total_bytes)}</dd>
        <dt>Disk free</dt><dd>{gib(sample.disk.free_bytes)} of {gib(sample.disk.total_bytes)}</dd>
        <dt>Graphics</dt><dd>{sample.gpus.join(", ") || "Unavailable"}</dd>
      </dl>
      <details><summary>Application usage</summary><ApplicationList apps={sample.applications} /></details>
    </>;
  }
  return null;
}

function App() {
  const [connection, setConnection] = useState("Connecting");
  const [command, setCommand] = useState("");
  const [active, setActive] = useState("");
  const [history, setHistory] = useState<{ command: string; outcome: Outcome }[]>([]);
  const [voiceReady, setVoiceReady] = useState(false);
  const [screenContext, setScreenContext] = useState(true);
  const shortcut = useRef(false);
  const record = useRef(startRecording);
  record.current = startRecording;
  useEffect(() => window.nexus.onTalk(pressed => {
    if (pressed && !capture.current) {
      record.current();
      shortcut.current = !!capture.current;
    } else if (!pressed && shortcut.current) {
      shortcut.current = false;
      capture.current?.();
    }
  }), []);
  const [voiceNotice, setVoiceNotice] = useState("");
  const [voicePhase, setVoicePhase] = useState<"idle" | "opening" | "recording" | "speaking">("idle");
  const capture = useRef<ReturnType<typeof captureMicrophone> | null>(null);
  const playback = useRef<HTMLAudioElement | null>(null);
  const cancelling = useRef(false);
  const busy = useRef(false);
  const wake = useRef<ReturnType<typeof listenForSpeech> | null>(null);
  const wakeRevision = useRef(0);
  const followup = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const [wakePhase, setWakePhase] = useState<"off" | "opening" | "listening" | "armed" | "checking">("off");
  useEffect(() => {
    window.nexus.health().then(() => setConnection("Connected"), () => setConnection("Backend unavailable"));
    window.nexus.voiceStatus().then(({ available, message }) => {
      setVoiceReady(available);
      setVoiceNotice(message || "");
    }, () => setVoiceNotice("Voice setup is unavailable."));
    const blur = () => { if (!shortcut.current) capture.current?.(true); };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      capture.current?.(true);
      wakeRevision.current++;
      if (playback.current) stopPlayback();
      clearFollowup();
    };
    window.addEventListener("blur", blur);
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("blur", blur);
      window.removeEventListener("keydown", escape);
      blur();
      wake.current?.();
      wake.current = null;
      clearTimeout(followup.current);
      playback.current?.pause();
    };
  }, []);

  function stopPlayback() {
    playback.current?.pause();
    playback.current = null;
    setVoicePhase("idle");
  }

  async function play(audio: string) {
    const media = new Audio(`data:audio/wav;base64,${audio}`);
    playback.current = media;
    media.addEventListener("playing", () => {
      if (playback.current === media) setVoicePhase("speaking");
    });
    media.addEventListener("ended", () => {
      if (playback.current === media) stopPlayback();
    });
    try {
      await media.play();
    } catch {
      if (playback.current === media) {
        stopPlayback();
        setVoiceNotice("Could not play the spoken response. Check the Windows output device.");
      }
    }
  }

  async function execute(label: string, request: () => Promise<Outcome>) {
    if (busy.current) return;
    busy.current = true;
    wakeRevision.current++;
    clearFollowup();
    setActive(label);
    cancelling.current = false;
    let outcome: Outcome;
    try {
      outcome = await request();
    } catch {
      outcome = cancelling.current ?
        { status: "cancelled", message: "Command cancelled. An application that already opened may remain open." } :
        { status: "failed", message: "Could not get a response from the backend." };
    }
    const { audio, ...result } = outcome;
    if (result.data && typeof result.data === "object" && "context" in result.data &&
        typeof result.data.context === "boolean") setScreenContext(result.data.context);
    setHistory(items => [{ command: result.transcript || label, outcome: result }, ...items].slice(0, 30));
    setActive("");
    busy.current = false;
    if (audio) void play(audio);
  }

  function clearFollowup() {
    if (followup.current === undefined) return;
    clearTimeout(followup.current);
    followup.current = undefined;
    setWakePhase("listening");
  }

  function toggleWake() {
    if (wake.current) {
      wake.current();
      wake.current = null;
      clearFollowup();
      setWakePhase("off");
      return;
    }
    setWakePhase("opening");
    const close = listenForSpeech({
      ready: () => setWakePhase("listening"),
      paused: () => busy.current || !!capture.current,
      speaking: () => !!playback.current,
      failed: () => {
        wake.current = null;
        clearFollowup();
        setWakePhase("off");
        setVoiceNotice("Wake listening stopped. Check Windows microphone permissions and try again.");
      },
      utterance: async (audio, duringPlayback) => {
        if (followup.current !== undefined) {
          clearFollowup();
          await execute("Wake voice command", () => window.nexus.voiceCommand(audio));
          return;
        }
        setWakePhase("checking");
        const revision = wakeRevision.current;
        const result = await window.nexus.voiceWake(audio);
        if (wake.current !== close) return;
        setWakePhase("listening");
        if (!result.detected || busy.current || capture.current || wakeRevision.current !== revision) return;
        const interrupting = duringPlayback || !!playback.current;
        stopPlayback();
        if (result.has_command && !interrupting) {
          await execute("Wake voice command", () => window.nexus.voiceCommand(audio, true));
        } else {
          setWakePhase("armed");
          followup.current = setTimeout(clearFollowup, 7000);
        }
      },
    });
    wake.current = close;
  }

  function submit(text: string) {
    if (active || capture.current || !text.trim() || connection !== "Connected") return;
    stopPlayback();
    setCommand("");
    void execute(text, () => window.nexus.command(text));
  }

  function startRecording() {
    if (busy.current || capture.current || wakePhase === "checking" || !voiceReady || connection !== "Connected") return;
    clearFollowup();
    stopPlayback();
    setVoiceNotice("");
    setVoicePhase("opening");
    const finish = () => {
      if (capture.current !== stop) return false;
      capture.current = null;
      shortcut.current = false;
      setVoicePhase("idle");
      return true;
    };
    const stop = captureMicrophone({
      recording: () => setVoicePhase("recording"),
      finished: audio => {
        if (finish() && audio) void execute("Voice command", () => window.nexus.voiceCommand(audio));
      },
      failed: message => {
        if (finish()) setVoiceNotice(message);
      },
    });
    capture.current = stop;
  }

  const capturing = voicePhase === "opening" || voicePhase === "recording";
  return <>
    <header><span className="brand"><i /> Nexus AI</span>
      <span className="connection" role="status" data-ready={connection === "Connected"}>{connection}</span>
    </header>
    <main>
      <section className="intro"><h1>Windows assistant</h1><p>Try “Open github.com”, “Play Imagine by John Lennon on YouTube”, or “Ask” for a local answer.</p></section>
      <form onSubmit={event => { event.preventDefault(); void submit(command); }}>
        <input aria-label="Windows command" placeholder="Type a command" maxLength={256}
          value={command} onChange={event => setCommand(event.target.value)} />
        {active ? <button className="primary" type="button" onClick={() => {
          cancelling.current = true; void window.nexus.cancel();
        }}>Cancel</button> :
          <button className="primary" disabled={capturing || !command.trim() || connection !== "Connected"}>Run command</button>}
      </form>
      <div className="voice">
        <button type="button" aria-pressed={screenContext} disabled={!!active || capturing || connection !== "Connected"}
          onClick={() => submit(screenContext ? "Disable screen context" : "Enable screen context")}>
          Screen context {screenContext ? "on" : "off"}
        </button>
        <button type="button" className="mic" data-microphone data-phase={voicePhase}
          aria-pressed={capturing} disabled={!voiceReady || !!active || wakePhase === "checking" || connection !== "Connected"}
          onPointerDown={event => {
            if (event.button !== 0) return;
            event.currentTarget.setPointerCapture(event.pointerId);
            startRecording();
          }}
          onPointerUp={() => capture.current?.()}
          onPointerCancel={() => capture.current?.(true)}
          onLostPointerCapture={() => capture.current?.(true)}
          onBlur={() => capture.current?.(true)}
          onKeyDown={event => {
            if (event.key === "Escape") capture.current?.(true);
            if (event.key !== " ") return;
            event.preventDefault();
            if (!event.repeat) startRecording();
          }}
          onKeyUp={event => {
            if (event.key !== " ") return;
            event.preventDefault();
            capture.current?.();
          }}
          onClick={event => {
            if (event.detail !== 0) return;
            if (capture.current) capture.current();
            else startRecording();
          }}>
          {voicePhase === "recording" ? "Listening…" : voicePhase === "opening" ? "Opening microphone…" : "Hold to talk · Space + V"}
        </button>
        {voicePhase === "speaking" && <button type="button" onClick={stopPlayback}>Stop speech</button>}
        <button type="button" data-wake={wakePhase} aria-pressed={wakePhase !== "off"}
          disabled={wakePhase === "off" && (!voiceReady || connection !== "Connected")}
          onClick={toggleWake}>{wakePhase === "off" ? "Enable wake word" : "Disable wake word"}</button>
        {wakePhase !== "off" && <span role="status">
          {wakePhase === "opening" ? "Opening wake microphone…" : wakePhase === "armed" ? "Say your command now" :
            wakePhase === "checking" ? "Checking wake phrase…" : "Listening for “Hey Nexus”"}
        </span>}
        <span role="status">{voiceNotice || (voicePhase === "speaking" ? "Speaking…" : capturing ? "Release to send" : "")}</span>
      </div>
      <div className="workspace">
        <section className="panel"><h2>Shortcuts</h2><div className="shortcuts">
          {commands.map(text => <button key={text} data-command={text} type="button"
            disabled={capturing || !!active || connection !== "Connected"} onClick={() => submit(text)}>{text}<span aria-hidden="true">↗</span></button>)}
          <button type="button" disabled={capturing || !!active || connection !== "Connected"} onClick={() => submit("Show notes")}>Saved notes</button>
          <button type="button" disabled={capturing || !!active || connection !== "Connected"} onClick={() => submit("List documents")}>Indexed documents</button>
          <label>Index a document
            <input type="file" accept=".txt,.md,.csv,.json,.py,.js,.ts,.cs,.pdf,.docx"
              disabled={capturing || !!active || connection !== "Connected"} onChange={event => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (!file) return;
                stopPlayback();
                void execute(`Index ${file.name}`, async () => {
                  if (!file.size || file.size > 8 * 1024 * 1024)
                    return { status: "failed", message: "Choose a nonempty file no larger than 8 MiB." };
                  return window.nexus.indexDocument(file.name, new Uint8Array(await file.arrayBuffer()));
                });
              }} />
          </label>
        </div></section>
        <section className="panel activity"><h2>Activity</h2>
          <div aria-live="polite">{active && <p className="running">Running {active}…</p>}
            {!active && !history.length && <p className="empty">Command results will appear here.</p>}
            {history.map(({ command: text, outcome }, index) => <article key={history.length - index}>
              <div className="entry"><strong>{text}</strong><span data-status={outcome.status}>{outcome.status}</span></div>
              <p data-response>{outcome.message}</p><ResultData value={outcome.data} />
              {!!outcome.data && typeof outcome.data === "object" && "truncated" in outcome.data &&
                outcome.data.truncated === true && <p className="voice-note">Local answer reached its length limit.</p>}
              {outcome.audio_error && <p className="voice-note">{outcome.audio_error}</p>}
              {outcome.stt_ms !== undefined && <p className="voice-note">Transcription {outcome.stt_ms} ms
                {outcome.tts_ms !== undefined && ` · Speech synthesis ${outcome.tts_ms} ms`}</p>}
            </article>)}
          </div>
        </section>
      </div>
    </main>
  </>;
}

createRoot(document.getElementById("root")!).render(<App />);

