const FORMAT = "audio/webm;codecs=opus";
const RECORDING_LIMIT_MS = 12000;

export function captureMicrophone(callbacks: {
  recording(): void;
  finished(audio?: Uint8Array): void;
  failed(message: string): void;
}) {
  let recorder: MediaRecorder | undefined;
  let stream: MediaStream | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;
  let discard = false;

  const release = () => {
    clearTimeout(timer);
    stream?.getTracks().forEach(track => track.stop());
  };

  const stop = (cancel = false) => {
    if (stopped) return;
    stopped = true;
    discard = cancel;
    if (recorder?.state === "recording") {
      recorder.stop();
      release();
    } else {
      release();
      callbacks.finished();
    }
  };

  void (async () => {
    try {
      await Promise.resolve();
      if (!MediaRecorder.isTypeSupported(FORMAT)) throw new Error("Recording unavailable");
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true }, video: false,
      });
      if (stopped) {
        release();
        return;
      }
      recorder = new MediaRecorder(stream, { mimeType: FORMAT, audioBitsPerSecond: 64000 });
      const chunks: Blob[] = [];
      recorder.addEventListener("dataavailable", event => {
        if (event.data.size) chunks.push(event.data);
      });
      recorder.addEventListener("error", () => {
        stopped = true;
        discard = true;
        release();
        callbacks.failed("The microphone stopped recording unexpectedly.");
      });
      recorder.addEventListener("stop", async () => {
        release();
        if (discard || !chunks.length) {
          callbacks.finished();
          return;
        }
        const audio = await new Blob(chunks, { type: FORMAT }).arrayBuffer();
        callbacks.finished(new Uint8Array(audio));
      });
      recorder.start();
      callbacks.recording();
      timer = setTimeout(stop, RECORDING_LIMIT_MS);
    } catch {
      release();
      if (!stopped) callbacks.failed("Microphone unavailable. Check Windows microphone permissions and the input device.");
    }
  })();

  return stop;
}

