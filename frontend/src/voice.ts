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
  constructor(
    private status: (s: string) => void,
    private interrupt: () => void,
    private run: (args: any) => Promise<any>,
  ) {}
  mute(m: boolean) {
    this.stream?.getAudioTracks().forEach((t) => (t.enabled = !m));
    this.audio.muted = m;
    this.status(m ? "Muted" : "Listening");
  }
  cancel() {
    if (this.channel?.readyState === "open") {
      for (const type of ["response.cancel", "output_audio_buffer.clear"])
        this.channel.send(JSON.stringify({ type }));
    }
  }
  end() {
    this.epoch++;
    clearTimeout(this.timer);
    clearTimeout(this.retry);
    this.stream?.getTracks().forEach((t) => t.stop());
    this.channel?.close();
    this.pc?.close();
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
      this.end();
      if (attempt < 2 && (!deadline || deadline > Date.now() + 4000))
        this.retry = window.setTimeout(
          () => this.start(attempt + 1, deadline),
          1000 * 2 ** attempt,
        );
      else this.status("Error — reconnect manually");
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
      this.timer = window.setTimeout(fail, 35000);
      const pc = (this.pc = new RTCPeerConnection());
      pc.ontrack = (e) => {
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
        if (key === this.epoch) this.status("Listening");
      };
      channel.onclose = fail;
      channel.onmessage = async (e) => {
        if (key !== this.epoch) return;
        try {
          const msg = JSON.parse(e.data);
          switch (msg.type) {
            case "input_audio_buffer.speech_started":
              this.interrupt();
              this.status("Listening");
              break;
            case "input_audio_buffer.speech_stopped":
              this.status("Thinking");
              break;
            case "output_audio_buffer.started":
              this.status("Speaking");
              break;
            case "output_audio_buffer.stopped":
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
              const out = await this.run(args).catch(() => ({
                error: "Unavailable",
              }));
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
      const { value, seconds } = await api("session", {});
      if (key !== this.epoch) return;
      if (!value || !Number.isFinite(seconds)) throw Error();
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
