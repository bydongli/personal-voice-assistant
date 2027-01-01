import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  Settings2,
  Moon,
  Sun,
  Play,
  Pause,
  Square,
  SkipBack,
  SkipForward,
  RotateCcw,
  Mic,
  MicOff,
  ArrowUp,
  RefreshCw,
  Globe2,
  Volume2,
  Headphones,
  X,
  Radio,
  BookOpen,
} from "lucide-react";
import { Voice, api, localCommand } from "./voice";
import "./style.css";

import { Waveform as Wave, Sources, type Source } from "./components";
type Story = {
  id: string;
  category: string;
  company: string;
  singleSource: boolean;
  lang: string;
  sources: Source[];
  locales: Record<
    string,
    {
      headline: string;
      summary: string;
      analysis: string;
      caveat: string;
      script: string[];
    }
  >;
};
type Pos = { index: number; sentence: number; state: string };
type Pref = { language: string; speed: number; volume: number; topic: string };
type Brief = {
  audio: boolean;
  day: string;
  mode: string;
  stories: Story[];
  prefs: Pref;
  position: Pos;
  generated: string;
  live: boolean;
  search: boolean;
  health: Record<string, string>;
  jobs: { status: string }[];
  usage: { model: string; usd: number; calls: number }[];
};
const langs: Record<string, string> = {
  original: "Original",
  mixed: "Mixed",
  en: "English",
  zh: "中文",
  ja: "日本語",
};
function language(s: Story, i: number, l: string) {
  return l === "original"
    ? s.lang
    : l === "mixed"
      ? ["en", "zh", "ja"][i % 3]
      : l;
}
const empty = { index: 0, sentence: 0, state: "stopped" };
function App() {
  const [b, setB] = useState<Brief>(),
    [pos, setPos] = useState(empty),
    [pref, setPref] = useState<Pref>({
      language: "original",
      speed: 1,
      volume: 1,
      topic: "",
    });
  const [dark, theme] = useState(localStorage.theme === "dark"),
    [modal, show] = useState(""),
    [message, msg] = useState(""),
    [status, statusSet] = useState("Disconnected"),
    [question, ask] = useState(""),
    [reply, answer] = useState<{ answer: string; sources?: Source[] }>(),
    [busy, wait] = useState(false);
  const [active, activate] = useState(false),
    [devices, sinks] = useState<MediaDeviceInfo[]>([]);
  const activation = useRef(0);
  const stopLocal = useRef<(() => void) | null>(null);
  const clip = useRef<HTMLAudioElement | null>(null),
    current = useRef(pos),
    data = useRef(b),
    settings = useRef(pref),
    sequence = useRef(0),
    voice = useRef<Voice | null>(null),
    queue = useRef(Promise.resolve<any>(null));
  const stories = b?.stories || [],
    s = stories[pos.index],
    playing = pos.state === "playing";
  const lang = s ? language(s, pos.index, pref.language) : "en",
    copy = s?.locales[lang];
  const savePos = (p: Pos) => {
    current.current = p;
    setPos(p);
  };
  function update(p: Pref) {
    settings.current = p;
    setPref(p);
  }
  function enqueue(args: any) {
    const edition = data.current?.day;
    const req = queue.current.then(() => api("tool", { ...args, edition }));
    queue.current = req.catch(() => {});
    return req;
  }
  function cancel() {
    sequence.current++;
    if (clip.current) {
      clip.current.pause();
      URL.revokeObjectURL(clip.current.src);
      clip.current = null;
    }
    native()?.stop();
    window.speechSynthesis?.cancel();
  }
  function pause() {
    activation.current++;
    cancel();
    if (current.current.state === "playing") {
      savePos({ ...current.current, state: "paused" });
      enqueue({ action: "pause" }).catch(() =>
        msg("Offline • progress saved on this screen only"),
      );
    }
  }
  function native() {
    return (window as any).Daywave as
      | undefined
      | {
          speak: (
            text: string,
            l: string,
            speed: number,
            volume: number,
            id: number,
          ) => void;
          stop: () => void;
        };
  }
  async function narrate(
    id: string,
    l: string,
    i: number,
    text: string,
    done: () => void,
  ) {
    const key = sequence.current;
    if (data.current?.audio) {
      try {
        const token = sessionStorage.getItem("pair");
        const response = await fetch(
          "/api/v1/audio/" + id + "/" + l + "/" + i,
          {
            headers: token ? { Authorization: "Bearer " + token } : {},
            signal: AbortSignal.timeout(3500),
          },
        );
        if (response.ok) {
          const blob = await response.blob();
          if (key !== sequence.current) return;
          const a = (clip.current = new Audio(URL.createObjectURL(blob)));
          a.volume = settings.current.volume;
          a.playbackRate = settings.current.speed;
          a.onended = () => {
            URL.revokeObjectURL(a.src);
            if (sequence.current === key) done();
          };
          await a.play();
          return;
        }
      } catch {
        /* fall back to the device */
      }
    }
    if (key === sequence.current) speak(text, l, done);
  }
  function speak(text: string, l: string, done?: () => void) {
    const bridge = native();
    if (bridge) {
      const id = ++sequence.current;
      const complete = (e: Event) => {
        if (id === sequence.current) {
          if ((e as CustomEvent).detail) done?.();
          else {
            pause();
            msg("Install an offline voice for " + langs[l]);
          }
        }
      };
      window.addEventListener("daywave-" + id, complete, { once: true });
      bridge.speak(
        text,
        l,
        settings.current.speed,
        settings.current.volume,
        id,
      );
      return;
    }
    if (!window.speechSynthesis) {
      pause();
      msg("Speech unavailable. Read the story below.");
      return;
    }
    const key = sequence.current;
    const u = new SpeechSynthesisUtterance(text);
    u.lang = (
      { ja: "ja-JP", zh: "zh-CN", en: "en-US" } as Record<string, string>
    )[l];
    const list = speechSynthesis.getVoices();
    const local = list.find((v) => v.localService && v.lang.startsWith(l));
    if (!local) {
      pause();
      msg("Install a local " + langs[l] + " voice to play this story.");
      return;
    }
    u.voice = local;
    u.rate = settings.current.speed;
    u.volume = settings.current.volume;
    u.onend = () => {
      if (key === sequence.current) done?.();
    };
    u.onerror = () => {
      if (key === sequence.current) {
        pause();
        msg("Speech unavailable. Check installed device voices.");
      }
    };
    speechSynthesis.speak(u);
  }
  function read(p: Pos) {
    const all = data.current!.stories,
      story = all[p.index];
    if (!story) return;
    const l = language(story, p.index, settings.current.language),
      script = story.locales[l].script;
    const sentence = p.sentence >= script.length ? 0 : p.sentence;
    savePos({ ...p, sentence, state: "playing" });
    void narrate(story.id, l, sentence, script[sentence], () => {
      if (sentence + 1 === script.length && p.index === all.length - 1) {
        void control({ action: "stop" });
        return;
      }
      const next =
        sentence + 1 === script.length
          ? { index: p.index + 1, sentence: 0 }
          : { index: p.index, sentence: sentence + 1 };
      enqueue({ action: "checkpoint", ...next }).catch(() =>
        msg("Offline • local playback"),
      );
      read({ ...p, ...next });
    });
  }
  async function control(args: any, remote = false) {
    activation.current++;
    const a = args.action;
    if (a === "briefing") return enqueue(args);
    if (a === "detail") {
      const item = await enqueue(args);
      answer({
        answer:
          item.locales[
            language(item, current.current.index, settings.current.language)
          ].summary,
        sources: item.sources,
      });
      return { ...item, mode: data.current?.mode };
    }
    if (!remote) voice.current?.cancel();
    stopLocal.current?.();
    if (a === "stop") voice.current?.end();
    if (a === "pause" || a === "stop")
      savePos({
        ...current.current,
        state: a === "stop" ? "stopped" : "paused",
      });
    if (["ask", "search"].includes(a)) {
      pause();
      wait(true);
      answer(undefined);
    } else cancel();
    const key = sequence.current;
    msg("");
    let result;
    try {
      result = await enqueue(args);
    } catch (e) {
      if (["ask", "search"].includes(a)) {
        msg(String(e));
        wait(false);
        return { error: "Unavailable" };
      }
      if (remote) return { error: "Command unavailable" };
      msg("Offline • local controls only");
      const p = current.current;
      const index = Math.min(
        (data.current?.stories.length || 1) - 1,
        Math.max(
          0,
          args.index ??
            p.index + (a === "next" ? 1 : a === "previous" ? -1 : 0),
        ),
      );
      result = {
        position: {
          index,
          sentence: [
            "select",
            "next",
            "previous",
            "repeat",
            "stop",
            "language",
          ].includes(a)
            ? 0
            : p.sentence,
          state:
            a === "stop"
              ? "stopped"
              : a === "pause"
                ? "paused"
                : a === "language"
                  ? p.state
                  : "playing",
        },
        prefs: {
          ...settings.current,
          language: args.language || settings.current.language,
        },
      };
    }
    wait(false);
    if (key !== sequence.current) return result;
    if (result.prefs) update(result.prefs);
    if (result.answer) {
      answer(result);
      if (!remote && result.language) speak(result.answer, result.language);
    }
    if (result.position) {
      const p = result.position;
      savePos(p);
      if (p.state === "playing") read(p);
    }
    return result;
  }
  async function load(background = false) {
    const key = sequence.current;
    try {
      const fresh: Brief = await api("briefing/latest");
      if (
        background &&
        (key !== sequence.current ||
          current.current.state === "playing" ||
          (data.current?.generated === fresh.generated &&
            data.current?.live === fresh.live))
      )
        return;
      cancel();
      answer(undefined);
      data.current = fresh;
      if (fresh.position.state === "playing")
        void enqueue({ action: "pause" }).catch(() => {});
      setB(fresh);
      update(fresh.prefs);
      savePos({
        ...fresh.position,
        state:
          fresh.position.state === "playing" ? "paused" : fresh.position.state,
      });
      msg("");
    } catch (e) {
      if (!background) msg((e as Error).message);
    }
  }
  useEffect(() => {
    void load();
    voice.current = new Voice(
      (t) => {
        statusSet(t);
        if (
          t === "Disconnected" ||
          t.includes("unavailable") ||
          t.startsWith("Error")
        )
          activate(false);
        else if (t === "Connecting" || t === "Reconnecting") activate(true);
      },
      pause,
      (args) => control(args, true),
    );
    const wake = async () => {
      if (!data.current) return;
      const key = ++activation.current;
      await load(true);
      if (key !== activation.current) return;
      if (data.current.live && sessionStorage.wakeVoice === "yes")
        void voice.current?.start();
      void control({ action: "play" });
    };
    const end = () => {
      activation.current++;
      stopLocal.current?.();
      voice.current?.end();
    };
    window.addEventListener("daywave-end", end);
    window.addEventListener("daywave-wake", wake);
    window.addEventListener("daywave-pause", pause);
    window.speechSynthesis?.getVoices();
    const pageHide = () => {
      pause();
      end();
    };
    window.addEventListener("pagehide", pageHide);
    const poll = window.setInterval(async () => {
      try {
        const state = await api("health");
        if (!state.live && data.current?.live) end();
        if (
          state.ready &&
          current.current.state !== "playing" &&
          (state.latest !== data.current?.generated ||
            state.live !== data.current?.live)
        )
          void load(true);
      } catch {
        /* the currently open briefing is still usable */
      }
    }, 30000);
    return () => {
      clearInterval(poll);
      window.removeEventListener("pagehide", pageHide);
      window.removeEventListener("daywave-end", end);
      window.removeEventListener("daywave-wake", wake);
      window.removeEventListener("daywave-pause", pause);
      voice.current?.end();
      cancel();
    };
  }, []);
  function store(p: Pref) {
    update(p);
    api("preferences", p).catch(() => msg("Could not save preferences"));
  }
  const action = (action: string) => () => void control({ action });
  const secs = stories.map((x, i) =>
    Math.ceil(
      x.locales[language(x, i, pref.language)].script.join(" ").length /
        (language(x, i, pref.language) === "en" ? 13 : 4) /
        pref.speed,
    ),
  );
  const total = secs.reduce((a, c) => a + c, 0);
  const duration = (t: number) =>
    Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0");
  return (
    <main className={dark ? "dark" : ""}>
      <div className="wrap">
        <header>
          <strong className="logo">
            <AudioLines size={28} />
            Daywave
          </strong>
          <div className="spacer" />
          {b && (
            <span className="tag">
              {b.mode === "sample"
                ? "Fictional demo"
                : b.live
                  ? "Live news"
                  : "Saved news"}
            </span>
          )}
          <button
            aria-label="Toggle theme"
            onClick={() => {
              localStorage.theme = dark ? "light" : "dark";
              theme(!dark);
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
          <button aria-label="Settings" onClick={() => show("Settings")}>
            <Settings2 />
          </button>
        </header>
        {message && (
          <div role="alert">
            {message} <button onClick={() => void load()}>Retry</button>
          </div>
        )}
        {!b ? (
          <section>
            {message === "Pair this device" ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  sessionStorage.setItem(
                    "pair",
                    String(new FormData(e.currentTarget).get("code")),
                  );
                  void load();
                }}
              >
                <input name="code" type="password" aria-label="Pairing token" />
                <button>Pair</button>
              </form>
            ) : message ? (
              <button
                onClick={async () => {
                  try {
                    await api("refresh", {});
                    await load();
                  } catch (e) {
                    msg(String(e));
                  }
                }}
              >
                Generate briefing
              </button>
            ) : (
              "Loading briefing…"
            )}
          </section>
        ) : (
          <>
            <div className="title">
              <div>
                <small>
                  {new Date(b.day + "T12:00:00+09:00").toLocaleDateString(
                    "en-US",
                    {
                      weekday: "long",
                      month: "long",
                      day: "numeric",
                      year: "numeric",
                      timeZone: "Asia/Tokyo",
                    },
                  )}
                </small>
                <h1>Daily briefing</h1>
              </div>
              <label className="language">
                <Globe2 size={19} />
                <select
                  aria-label="Language"
                  value={pref.language}
                  onChange={(e) =>
                    void control({
                      action: "language",
                      language: e.target.value,
                    })
                  }
                >
                  {Object.entries(langs).map(([v, t]) => (
                    <option key={v} value={v}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {s ? (
              <div className="grid">
                <div>
                  <article className="player">
                    <Wave />
                    <div className="row">
                      <span className="chip">
                        <Radio size={17} />
                        {playing
                          ? "Speaking"
                          : pos.state === "paused"
                            ? "Paused"
                            : "Ready"}
                      </span>
                      <span>
                        Story {pos.index + 1} of {stories.length}
                      </span>
                    </div>
                    <h2 lang={lang}>{copy.headline}</h2>
                    <div className="meter">
                      <div
                        style={{
                          width:
                            (100 * (pos.sentence + (playing ? 0.5 : 0))) /
                              copy.script.length +
                            "%",
                        }}
                      />
                    </div>
                    <div className="controls">
                      <button aria-label="Replay" onClick={action("repeat")}>
                        <RotateCcw />
                      </button>
                      <button
                        aria-label="Previous"
                        onClick={action("previous")}
                      >
                        <SkipBack fill="currentColor" />
                      </button>
                      <button
                        className="play"
                        aria-label={playing ? "Pause" : "Play"}
                        onClick={action(playing ? "pause" : "resume")}
                      >
                        {playing ? (
                          <Pause fill="currentColor" />
                        ) : (
                          <Play fill="currentColor" />
                        )}
                      </button>
                      <button aria-label="Next" onClick={action("next")}>
                        <SkipForward fill="currentColor" />
                      </button>
                      <button aria-label="Stop" onClick={action("stop")}>
                        <Square />
                      </button>
                    </div>
                  </article>
                  <section className="detail">
                    <small>
                      {s.category} · {langs[lang]}
                    </small>
                    <p>{copy.summary}</p>
                    <h3>Why it matters</h3>
                    <p>{copy.analysis}</p>
                    {copy.caveat && <p>{copy.caveat}</p>}
                    <small>
                      {b.mode === "sample"
                        ? "Sample source"
                        : s.singleSource
                          ? "Single source · unconfirmed"
                          : "Sources"}
                    </small>
                    <Sources items={s.sources} />
                  </section>
                </div>
                <aside>
                  <section className="list">
                    <div className="row">
                      <h3>Up next</h3>
                      <span>
                        <Headphones size={16} /> {stories.length} stories · ~
                        {duration(total)}
                      </span>
                    </div>
                    {stories.map((x, i) => (
                      <button
                        key={x.id}
                        aria-current={i === pos.index}
                        onClick={() => {
                          answer(undefined);
                          void control({ action: "select", index: i });
                        }}
                      >
                        <b>
                          {i === pos.index ? (
                            <AudioLines />
                          ) : (
                            String(i + 1).padStart(2, "0")
                          )}
                        </b>
                        <div>
                          <small>
                            {x.category} ·{" "}
                            {language(x, i, pref.language).toUpperCase()}
                          </small>
                          <strong>
                            {x.locales[language(x, i, pref.language)].headline}
                          </strong>
                        </div>
                        <span>{duration(secs[i])}</span>
                      </button>
                    ))}
                  </section>
                  <section className="chat">
                    <div className="row">
                      <h3>Ask Daywave</h3>
                      <span role="status">
                        {busy ? "Thinking" : active ? "● " + status : status}
                      </span>
                    </div>
                    {status === "Listening locally" ? (
                      <button
                        className="talk"
                        onClick={() => stopLocal.current?.()}
                      >
                        Stop listening
                      </button>
                    ) : active ? (
                      <div className="row">
                        <button
                          onClick={() =>
                            voice.current?.mute(status !== "Muted")
                          }
                        >
                          <MicOff />
                          {status === "Muted" ? "Unmute" : "Mute"}
                        </button>
                        <button onClick={() => voice.current?.end()}>
                          End voice
                        </button>
                      </div>
                    ) : (
                      <button
                        className="talk"
                        onClick={() => {
                          pause();
                          show("Voice");
                        }}
                      >
                        <Mic size={20} />
                        Start voice
                      </button>
                    )}
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        void control({ action: "ask", text: question });
                        ask("");
                      }}
                    >
                      <input
                        aria-label="Ask a question"
                        value={question}
                        onChange={(e) => ask(e.target.value)}
                        placeholder="Why does this matter?"
                        maxLength={1000}
                        required
                      />
                      <button aria-label="Send" disabled={busy}>
                        <ArrowUp />
                      </button>
                    </form>
                    {b.search && (
                      <button
                        disabled={!question.trim()}
                        onClick={() =>
                          void control({ action: "search", text: question })
                        }
                      >
                        Search fresh news
                      </button>
                    )}
                    {reply && (
                      <div>
                        <p>{reply.answer}</p>
                        <Sources items={reply.sources || []} />
                      </div>
                    )}
                  </section>
                </aside>
              </div>
            ) : (
              <section>No relevant stories for this date.</section>
            )}
            <footer>
              Generated {b.generated.slice(0, 16).replace("T", " ")} JST ·{" "}
              {b.jobs[0]?.status}{" "}
              <button
                disabled={busy}
                onClick={async () => {
                  pause();
                  wait(true);
                  try {
                    await api("refresh", {});
                    await load();
                  } catch (e) {
                    msg(String(e));
                  } finally {
                    wait(false);
                  }
                }}
              >
                <RefreshCw size={16} />
                {busy ? "Working…" : "Refresh"}
              </button>
            </footer>
          </>
        )}
        {modal && (
          <div className="overlay">
            <section role="dialog" aria-label={modal}>
              <div className="row">
                <h3>{modal}</h3>
                <button aria-label="Close" onClick={() => show("")}>
                  <X />
                </button>
              </div>
              {modal === "Voice" ? (
                <>
                  <p>
                    {b?.live
                      ? "Allow your microphone to stream speech to OpenAI until you end the session or the timer expires. API charges apply."
                      : "Try one spoken command with an installed offline language pack. The microphone turns off after your command or 12 seconds. Audio stays on this device."}
                  </p>
                  <button
                    className="talk"
                    onClick={async () => {
                      show("");
                      if (b?.live) {
                        void voice.current?.start();
                        return;
                      }
                      try {
                        const stream =
                          await navigator.mediaDevices.getUserMedia({
                            audio: true,
                          });
                        stream.getTracks().forEach((t) => t.stop());
                        statusSet("Mic ready · demo");
                      } catch {
                        statusSet("Microphone unavailable — use text");
                      }
                    }}
                  >
                    {b?.live ? "Allow and connect" : "Test microphone"}
                  </button>
                  {!b?.live && (
                    <button
                      className="talk"
                      onClick={() => {
                        show("");
                        try {
                          stopLocal.current = localCommand(
                            lang,
                            (text) => void control({ action: "ask", text }),
                            statusSet,
                          );
                        } catch {
                          statusSet("Local recognition unavailable — use text");
                        }
                      }}
                    >
                      Speak once · {langs[lang]}
                    </button>
                  )}
                </>
              ) : (
                <>
                  {native() && b?.live && (
                    <label>
                      Connect to paid OpenAI voice after local wake
                      <input
                        type="checkbox"
                        defaultChecked={sessionStorage.wakeVoice === "yes"}
                        onChange={(e) =>
                          (sessionStorage.wakeVoice = e.target.checked
                            ? "yes"
                            : "no")
                        }
                      />
                    </label>
                  )}
                  <label>
                    Reading speed · {pref.speed}×
                    <input
                      type="range"
                      min=".5"
                      max="2"
                      step=".1"
                      value={pref.speed}
                      onChange={(e) =>
                        store({ ...pref, speed: +e.target.value })
                      }
                    />
                  </label>
                  <label>
                    <Volume2 size={18} /> Volume
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step=".05"
                      value={pref.volume}
                      onChange={(e) =>
                        store({ ...pref, volume: +e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Prioritize topic
                    <select
                      value={pref.topic}
                      onChange={(e) =>
                        store({ ...pref, topic: e.target.value })
                      }
                    >
                      <option value="">Default</option>
                      {[
                        "AI infrastructure",
                        "Payments",
                        "Fintech",
                        "Enterprise",
                      ].map((t) => (
                        <option key={t}>{t}</option>
                      ))}
                    </select>
                  </label>
                  <button
                    onClick={async () => {
                      try {
                        sinks(
                          (
                            await navigator.mediaDevices.enumerateDevices()
                          ).filter((d) => d.kind === "audioinput"),
                        );
                      } catch {
                        msg("Use system audio settings");
                      }
                    }}
                  >
                    List microphones
                  </button>
                  {devices.map((d, i) => (
                    <button
                      key={i}
                      onClick={() => {
                        sessionStorage.mic = d.deviceId;
                        show("");
                      }}
                    >
                      {d.label || "System default"}
                    </button>
                  ))}
                  <p>Output follows system audio settings.</p>
                  <h3>
                    <BookOpen size={18} /> Source health
                  </h3>
                  {Object.entries(b?.health || {}).map(([k, v]) => (
                    <p key={k}>
                      {k} · {v}
                    </p>
                  ))}
                  <p>
                    {b?.live ? "Live providers" : "Providers off"} · Monthly
                    estimates
                  </p>
                  {b?.usage.map((u, i) => (
                    <p key={i}>
                      {u.model} · {u.calls} calls · ${u.usd.toFixed(3)}
                    </p>
                  ))}
                  <button
                    onClick={async () => {
                      cancel();
                      voice.current?.end();
                      await api("history", undefined, "DELETE");
                      sessionStorage.clear();
                      localStorage.removeItem("theme");
                      location.reload();
                    }}
                  >
                    Clear history and preferences
                  </button>
                </>
              )}
            </section>
          </div>
        )}
      </div>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
