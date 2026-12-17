const FORMAT = "audio/webm;codecs=opus";

export function listenForSpeech(callbacks: {
  ready(): void;
  paused(): boolean;
  speaking(): boolean;
  utterance(audio: Uint8Array, duringPlayback: boolean): Promise<void>;
  failed(): void;
}) {
  let context: AudioContext | undefined;
  let stream: MediaStream | undefined;
  let recorder: MediaRecorder | undefined;
  let timer: ReturnType<typeof setInterval> | undefined;
  let closed = false;
  let processing = false;
  let discard = false;
  let started = 0;
  let lastSpeech = 0;
  let duringPlayback = false;

  function close() {
    if (closed) return;
    closed = true;
    clearInterval(timer);
    stream?.getTracks().forEach(track => track.stop());
    void context?.close().catch(() => {});
  }

  function fail() {
    if (closed) return;
    close();
    callbacks.failed();
  }

  void (async () => {
    try {
      context = new AudioContext();
      await context.resume();
      if (closed) return;
      if (!MediaRecorder.isTypeSupported(FORMAT)) throw new Error("Recording unavailable");
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true }, video: false,
      });
      if (closed) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      stream.getAudioTracks().forEach(track => track.addEventListener("ended", fail));
      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      recorder = new MediaRecorder(stream, { mimeType: FORMAT, audioBitsPerSecond: 64000 });
      let data: Blob[] = [];
      recorder.addEventListener("dataavailable", event => { if (event.data.size) data.push(event.data); });
      recorder.addEventListener("error", fail);
      recorder.addEventListener("stop", async () => {
        const parts = data;
        data = [];
        try {
          if (!closed && !discard && parts.length && !callbacks.paused()) {
            const audio = new Uint8Array(await new Blob(parts, { type: FORMAT }).arrayBuffer());
            if (!closed && !callbacks.paused()) await callbacks.utterance(audio, duringPlayback);
          }
        } catch {
          fail();
        } finally {
          processing = false;
        }
      });
      const input = recorder;
      timer = setInterval(() => {
        if (processing) return;
        const now = performance.now();
        const paused = callbacks.paused();
        if (!paused) analyser.getFloatTimeDomainData(samples);
        let sum = 0;
        if (!paused) for (const sample of samples) sum += sample * sample;
        const loud = !paused && sum / samples.length >= 0.000144;
        if (input.state === "recording") {
          duringPlayback ||= callbacks.speaking();
          if (loud) lastSpeech = now;
          if (paused || now - lastSpeech >= 700 || now - started >= 10000) {
            discard = paused || lastSpeech - started < 120;
            processing = true;
            input.stop();
          }
        } else if (loud) {
          started = lastSpeech = now;
          duringPlayback = callbacks.speaking();
          input.start();
        }
      }, 25);
      callbacks.ready();
    } catch {
      await Promise.resolve();
      fail();
    }
  })();

  return close;
}
