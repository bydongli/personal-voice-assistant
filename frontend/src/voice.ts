export async function api(
  path: string,
  data?: unknown,
  method = data === undefined ? "GET" : "POST",
) {
  const token = sessionStorage.getItem("pair");
  const res = await fetch("/api/v1/" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: data === undefined ? undefined : JSON.stringify(data),
    signal: AbortSignal.timeout(path === "refresh" ? 150000 : 30000),
  });
  if (res.status === 401) throw Error("Pair this device");
  if (!res.ok)
    throw Error(
      (await res.json().catch(() => null))?.detail || "Service unavailable",
    );
  return res.json();
}
export class Voice {
  private epoch = 0;
  private pc?: RTCPeerConnection;
  private channel?: RTCDataChannel;
  private stream?: MediaStream;
  private audio = new Audio();
  private timer = 0;
  private retry = 0;
  private muted = false;
  private speaking = false;
  private responding = false;
  private turn = 0;
  constructor(
    private status: (s: string) => void,
    private interrupt: () => void,
    private run: (args: any) => Promise<any>,
  ) {}
  mute(m: boolean) {
    if (m && !this.stream) {
      this.end();
      return;
    }
    this.muted = m;
    if (m) this.cancel();
    this.stream?.getAudioTracks().forEach((t) => (t.enabled = !m));
    this.audio.muted = m;
    this.status(m ? "Muted" : "Listening");
  }
  cancel() {
    this.turn++;
    if (this.channel?.readyState === "open") {
      if (this.responding)
        this.channel.send(JSON.stringify({ type: "response.cancel" }));
      if (this.speaking)
        this.channel.send(
          JSON.stringify({ type: "output_audio_buffer.clear" }),
        );
    }
  }
  end() {
    this.epoch++;
    this.turn++;
    this.muted = false;
    this.speaking = false;
    this.responding = false;
    this.audio.muted = false;
    clearTimeout(this.timer);
    clearTimeout(this.retry);
    this.stream?.getTracks().forEach((t) => t.stop());
    this.channel?.close();
    this.pc?.close();
    this.pc = undefined;
    this.channel = undefined;
    this.stream = undefined;
    this.audio.srcObject = null;
    this.status("Disconnected");
  }
  async start(attempt = 0, deadline = 0) {
    this.end();
    const key = this.epoch;
    this.status("Connecting");
    let failed = false;
    const fail = () => {
      if (key !== this.epoch || failed) return;
      failed = true;
      const muted = this.muted;
      this.end();
      if (
        !muted &&
        attempt < 2 &&
        (!deadline || deadline > Date.now() + 4000)
      ) {
        this.status("Reconnecting");
        this.retry = window.setTimeout(
          () => this.start(attempt + 1, deadline),
          1000 * 2 ** attempt,
        );
      } else this.status("Error — reconnect manually");
    };
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          deviceId: sessionStorage.mic || undefined,
          echoCancellation: true,
          noiseSuppression: true,
        },
      });
      if (key !== this.epoch) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      this.stream = stream;
      stream.getAudioTracks().forEach((t) => {
        t.enabled = !this.muted;
        t.onended = () => {
          if (key === this.epoch) this.end();
        };
      });
      this.timer = window.setTimeout(fail, 35000);
      const pc = (this.pc = new RTCPeerConnection());
      pc.ontrack = (e) => {
        if (key !== this.epoch) return;
        this.audio.srcObject = e.streams[0];
        this.audio.play().catch(() => this.status("Audio blocked"));
      };
      pc.addTrack(stream.getAudioTracks()[0], stream);
      const channel = (this.channel = pc.createDataChannel("oai-events"));
      const send = (ev: unknown) => {
        if (channel.readyState === "open") channel.send(JSON.stringify(ev));
      };
      pc.onconnectionstatechange = () => {
        if (["disconnected", "failed"].includes(pc.connectionState)) fail();
      };
      channel.onopen = () => {
        if (key === this.epoch && !this.muted) this.status("Listening");
      };
      channel.onclose = fail;
      channel.onmessage = async (e) => {
        if (key !== this.epoch || this.muted) return;
        try {
          const msg = JSON.parse(e.data);
          switch (msg.type) {
            case "response.created":
              this.responding = true;
              break;
            case "response.done":
              this.responding = false;
              break;
            case "input_audio_buffer.speech_started":
              this.turn++;
              this.interrupt();
              this.status("Listening");
              break;
            case "input_audio_buffer.speech_stopped":
              this.status("Thinking");
              break;
            case "output_audio_buffer.started":
              this.speaking = true;
              this.status("Speaking");
              break;
            case "output_audio_buffer.stopped":
              this.speaking = false;
              this.status("Listening");
              break;
            case "error":
              if (msg.error?.code !== "response_cancel_not_active")
                this.status("Voice error");
              break;
            case "response.function_call_arguments.done": {
              if (msg.name !== "assistant") return;
              const args = JSON.parse(msg.arguments);
              if (args.action === "checkpoint") return;
              const turn = this.turn;
              const out = await this.run(args).catch(() => ({
                error: "Unavailable",
              }));
              if (key !== this.epoch || this.muted || this.turn !== turn)
                return;
              send({
                type: "conversation.item.create",
                item: {
                  type: "function_call_output",
                  call_id: msg.call_id,
                  output: JSON.stringify(out),
                },
              });
              if (!out.position) send({ type: "response.create" });
              else this.status("Listening");
              break;
            }
          }
        } catch {
          this.status("Invalid voice response");
        }
      };
      await pc.setLocalDescription(await pc.createOffer());
      if (key !== this.epoch) return;
      const { value, seconds } = await api("session", {});
      if (key !== this.epoch) return;
      if (typeof value !== "string" || !value || !Number.isFinite(seconds))
        throw Error();
      deadline = deadline || Date.now() + seconds * 1000;
      const r = await fetch("https://api.openai.com/v1/realtime/calls", {
        method: "POST",
        headers: {
          Authorization: "Bearer " + value,
          "Content-Type": "application/sdp",
        },
        body: pc.localDescription!.sdp,
        signal: AbortSignal.timeout(15000),
      });
      if (!r.ok) throw Error();
      await pc.setRemoteDescription({ type: "answer", sdp: await r.text() });
      if (key !== this.epoch) return;
      clearTimeout(this.timer);
      this.timer = window.setTimeout(
        () => this.end(),
        Math.max(0, deadline - Date.now()),
      );
    } catch (e) {
      if (key !== this.epoch) return;
      if (!this.stream) {
        this.end();
        this.status("Microphone unavailable — use text");
      } else fail();
    }
  }
}

// Never use network-backed browser recognition in demo mode.
export function localCommand(
  language: string,
  accept: (text: string) => void,
  status: (s: string) => void,
) {
  const browser = window as any;
  const Engine = browser.SpeechRecognition || browser.webkitSpeechRecognition;
  if (!Engine || !("processLocally" in Engine.prototype))
    throw Error("Local recognition unavailable — use text");
  const mic = new Engine();
  mic.processLocally = true;
  mic.lang = (
    { en: "en-US", zh: "zh-CN", ja: "ja-JP" } as Record<string, string>
  )[language];
  mic.continuous = false;
  mic.interimResults = false;
  let closed = false;
  const finish = (message: string) => {
    if (closed) return;
    closed = true;
    clearTimeout(timeout);
    mic.abort();
    status(message);
  };
  const timeout = window.setTimeout(() => finish("Listening timed out"), 12000);
  mic.onresult = (e: any) => {
    if (closed) return;
    const text = e.results?.[0]?.[0]?.transcript;
    finish("Mic off");
    if (text) accept(text);
  };
  mic.onerror = () =>
    finish("Check permissions and installed offline language packs");
  mic.onend = () => finish("Mic off");
  mic.start();
  status("Listening locally");
  return () => finish("Mic off");
}
