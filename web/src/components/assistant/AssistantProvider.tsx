"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import {
  browserApi,
  type OpsLiveServerMessage,
  type OpsPending,
  type OpsToolCall,
  type OpsTurnResponse,
  opsSocketUrl,
} from "@/lib/api";
import {
  filtersFromAction,
  filtersToQuery,
  lookLabel,
  type OpsSource,
  pointAt,
  type RadarFilters,
  TOOL_PRESENT,
  type Tone,
  type UiAction,
  userIsTyping,
} from "@/lib/assistant";

export type Line = {
  from: "you" | "assistant";
  text: string;
  calls?: OpsToolCall[];
  sources?: OpsSource[];
  fresh?: boolean;
};
export type View = { filters: RadarFilters; caseId: string | null };

type Ctx = {
  open: boolean;
  setOpen: (v: boolean) => void;
  lines: Line[];
  pending: OpsPending | null;
  busy: boolean;
  talking: boolean;
  speaking: boolean;
  partial: string;
  error: string | null;
  tone: Tone;
  step: string | null;
  look: string | null;
  follow: boolean;
  setFollow: (v: boolean) => void;
  view: View;
  pageCaseId: string | null;
  levelRef: React.RefObject<number>;
  send: (text: string, confirm?: boolean) => Promise<void>;
  startTalk: () => Promise<void>;
  stopTalk: () => void;
  openSource: (s: OpsSource) => void;
  newChat: () => void;
};

const AssistantCtx = createContext<Ctx | null>(null);

export function useAssistant(): Ctx {
  const ctx = useContext(AssistantCtx);
  if (!ctx) throw new Error("useAssistant outside AssistantProvider");
  return ctx;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const PACE_MS = 600;
const caseFromPath = (p: string) => /^\/cases\/([^/]+)/.exec(p)?.[1] ?? null;

export function AssistantProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [lines, setLines] = useState<Line[]>([]);
  const [pending, setPending] = useState<OpsPending | null>(null);
  const [busy, setBusy] = useState(false);
  const [talking, setTalking] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [partial, setPartial] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [tone, setTone] = useState<Tone>("light");
  const [step, setStep] = useState<string | null>(null);
  const [look, setLook] = useState<string | null>(null);
  const [follow, setFollowState] = useState(true);
  const [view, setView] = useState<View>({ filters: {}, caseId: null });

  const convo = useRef<string | undefined>(undefined);
  const ws = useRef<WebSocket | null>(null);
  const mic = useRef<{ ctx: AudioContext; stream: MediaStream } | null>(null);
  const out = useRef<{ ctx: AudioContext; analyser: AnalyserNode } | null>(null);
  const playAt = useRef(0);
  const speakTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const levelRef = useRef(0);
  const streamed = useRef(0);
  const queue = useRef<UiAction[]>([]);
  const running = useRef(false);
  const followRef = useRef(true);
  const pathRef = useRef(pathname);
  const pageCaseId = caseFromPath(pathname);
  const pageCaseRef = useRef(pageCaseId);

  useEffect(() => {
    pathRef.current = pathname;
    pageCaseRef.current = pageCaseId;
  }, [pathname, pageCaseId]);

  const setFollow = useCallback((v: boolean) => {
    followRef.current = v;
    setFollowState(v);
    if (!v) {
      queue.current = [];
      setLook(null);
    }
  }, []);

  const run = useCallback(
    async (a: UiAction) => {
      if (!followRef.current) return;
      const here = pathRef.current;
      const onPage = here.startsWith("/assistant");
      setLook(lookLabel(a));
      if (a.type === "filter_radar") {
        const f = filtersFromAction(a);
        if (onPage) setView((v) => ({ ...v, filters: f }));
        else if (!userIsTyping()) {
          const url = `/radar${filtersToQuery(f) ? `?${filtersToQuery(f)}` : ""}`;
          if (here.startsWith("/radar")) router.replace(url);
          else router.push(url);
        }
        await sleep(PACE_MS + 200);
      } else if (a.type === "open_case" && a.case_id) {
        if (onPage) setView((v) => ({ ...v, caseId: a.case_id ?? null }));
        else if (!userIsTyping() && pageCaseRef.current !== a.case_id) router.push(`/cases/${a.case_id}`);
        await sleep(PACE_MS + 300);
      } else if (a.type === "focus_case") {
        if (onPage) setView((v) => ({ ...v, caseId: a.case_id ?? null }));
        await sleep(200);
      } else if (a.type === "highlight") {
        if (await pointAt(a)) await sleep(PACE_MS);
      }
    },
    [router],
  );

  const drain = useCallback(async () => {
    if (running.current) return;
    running.current = true;
    while (queue.current.length) {
      const next = queue.current.shift();
      if (next) await run(next);
    }
    running.current = false;
    setLook(null);
  }, [run]);

  const enqueue = useCallback(
    (actions: UiAction[]) => {
      if (!actions.length || !followRef.current) return;
      queue.current.push(...actions);
      void drain();
    },
    [drain],
  );

  const onTurn = useCallback(
    (turn: OpsTurnResponse, viaSocket: boolean) => {
      convo.current = turn.conversation_id;
      setPending(turn.pending ?? null);
      setTone(turn.tone);
      setStep(null);
      setBusy(false);
      setLines((l) => [
        ...l.map((x) => ({ ...x, fresh: false })),
        { from: "assistant", text: turn.reply, calls: turn.tool_calls, sources: turn.sources, fresh: true },
      ]);
      if (!(viaSocket && streamed.current > 0)) enqueue(turn.ui_actions ?? []);
      streamed.current = 0;
    },
    [enqueue],
  );

  const send = useCallback(
    async (text: string, confirm?: boolean) => {
      setBusy(true);
      setError(null);
      if (text) setLines((l) => [...l, { from: "you", text }]);
      const { data } = await browserApi.POST("/ops/assistant", {
        body: {
          text,
          confirm: confirm ?? null,
          conversation_id: convo.current ?? null,
          case_id: pageCaseRef.current,
        },
      });
      if (data) onTurn(data, false);
      else {
        setBusy(false);
        setError("The assistant did not answer. Try again.");
      }
    },
    [onTurn],
  );

  const play = useCallback((b64: string, rate: number) => {
    if (!out.current) {
      const ctx = new AudioContext();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      analyser.connect(ctx.destination);
      out.current = { ctx, analyser };
    }
    const { ctx, analyser } = out.current;
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const pcm = new Int16Array(bytes.buffer, 0, Math.floor(bytes.length / 2));
    const buf = ctx.createBuffer(1, pcm.length, rate);
    buf.getChannelData(0).set(Float32Array.from(pcm, (s) => s / 32768));
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(analyser);
    playAt.current = Math.max(playAt.current, ctx.currentTime);
    src.start(playAt.current);
    playAt.current += buf.duration;
    setSpeaking(true);
    if (speakTimer.current) clearTimeout(speakTimer.current);
    speakTimer.current = setTimeout(() => setSpeaking(false), (playAt.current - ctx.currentTime) * 1000 + 150);
  }, []);

  useEffect(() => {
    if (!speaking) return;
    const data = new Uint8Array(128);
    let raf = 0;
    const tick = () => {
      const analyser = out.current?.analyser;
      if (analyser) {
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (const v of data) sum += ((v - 128) / 128) ** 2;
        levelRef.current = Math.min(1, Math.sqrt(sum / data.length) * 4);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      levelRef.current = 0;
    };
  }, [speaking]);

  const onSocket = useCallback(
    (m: OpsLiveServerMessage) => {
      if (m.type === "transcript_partial") setPartial(m.text ?? "");
      if (m.type === "transcript" && m.text) {
        setPartial("");
        setBusy(true);
        setLines((l) => [...l, { from: "you", text: m.text! }]);
      }
      if (m.type === "tool" && m.tool) setStep(`${TOOL_PRESENT[m.tool.name] ?? "Working"}…`);
      if (m.type === "ui_action" && m.ui_action) {
        streamed.current += 1;
        enqueue([m.ui_action]);
      }
      if (m.type === "turn" && m.turn) onTurn(m.turn, true);
      if (m.type === "audio" && m.audio) play(m.audio, m.sample_rate ?? 24000);
      if (m.type === "error" && m.text) setError(m.text);
    },
    [enqueue, onTurn, play],
  );

  const socket = useCallback(async (): Promise<WebSocket | null> => {
    if (ws.current && ws.current.readyState === WebSocket.OPEN) return ws.current;
    const { data } = await browserApi.POST("/auth/live-ticket");
    if (!data) return null;
    const sock = new WebSocket(opsSocketUrl(data.ticket, convo.current));
    sock.binaryType = "arraybuffer";
    sock.onmessage = (e) => onSocket(JSON.parse(e.data) as OpsLiveServerMessage);
    sock.onclose = () => (ws.current = null);
    await new Promise<void>((resolve, reject) => {
      sock.onopen = () => resolve();
      sock.onerror = () => reject(new Error("socket"));
    });
    if (pageCaseRef.current) sock.send(JSON.stringify({ type: "text", text: "", case_id: pageCaseRef.current }));
    ws.current = sock;
    return sock;
  }, [onSocket]);

  const stopTalk = useCallback(() => {
    mic.current?.stream.getTracks().forEach((t) => t.stop());
    void mic.current?.ctx.close();
    mic.current = null;
    levelRef.current = 0;
    setTalking(false);
  }, []);

  const startTalk = useCallback(async () => {
    if (mic.current) return;
    setError(null);
    try {
      const sock = await socket();
      if (!sock) return setError("Login expired. Reload the page.");
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
      const ctx = new AudioContext({ sampleRate: 16000 });
      await ctx.audioWorklet.addModule("/pcm16-worklet.js");
      const node = new AudioWorkletNode(ctx, "pcm16");
      node.port.onmessage = (e) => {
        const frame = e.data as ArrayBuffer;
        if (sock.readyState === WebSocket.OPEN) sock.send(frame);
        const pcm = new Int16Array(frame);
        let sum = 0;
        for (const s of pcm) sum += (s / 32768) ** 2;
        levelRef.current = Math.min(1, Math.sqrt(sum / Math.max(1, pcm.length)) * 6);
      };
      ctx.createMediaStreamSource(stream).connect(node);
      mic.current = { ctx, stream };
      setTalking(true);
    } catch {
      setError("Microphone or voice connection is not available. Type instead.");
    }
  }, [socket]);

  const endConversation = useCallback(() => {
    const id = convo.current;
    if (id) void browserApi.POST("/ops/assistant/end", { body: { conversation_id: id }, keepalive: true });
  }, []);

  const newChat = useCallback(() => {
    endConversation();
    convo.current = undefined;
    ws.current?.close();
    setLines([]);
    setPending(null);
    setTone("light");
  }, [endConversation]);

  useEffect(() => {
    window.addEventListener("pagehide", endConversation);
    return () => {
      window.removeEventListener("pagehide", endConversation);
      ws.current?.close();
    };
  }, [endConversation]);

  const openSource = useCallback(
    (s: OpsSource) => {
      if (s.kind === "case") enqueueNow([{ type: "open_case", case_id: s.case_id ?? s.ref }]);
      else if (s.kind === "evidence" && s.case_id) {
        enqueueNow([
          { type: "open_case", case_id: s.case_id },
          { type: "highlight", case_id: s.case_id, target: "evidence", ref: s.ref },
        ]);
      } else if (s.kind === "kb") router.push("/knowledge");

      function enqueueNow(actions: UiAction[]) {
        const was = followRef.current;
        followRef.current = true;
        queue.current.push(...actions);
        void drain().then(() => (followRef.current = was));
      }
    },
    [drain, router],
  );

  const value = useMemo<Ctx>(
    () => ({
      open, setOpen, lines, pending, busy, talking, speaking, partial, error, tone, step, look,
      follow, setFollow, view, pageCaseId, levelRef, send, startTalk, stopTalk, openSource, newChat,
    }),
    [open, lines, pending, busy, talking, speaking, partial, error, tone, step, look, follow, setFollow, view, pageCaseId, send, startTalk, stopTalk, openSource, newChat],
  );

  return <AssistantCtx.Provider value={value}>{children}</AssistantCtx.Provider>;
}
