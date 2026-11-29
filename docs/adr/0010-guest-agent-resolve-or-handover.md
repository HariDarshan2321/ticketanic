# 0010 Guest agent resolves or hands over, then ends

Status: accepted

## Context
The guest voice and chat agent used to answer, then invite more questions. In a conflict (no heating, locked out, money) guests do not want to argue with an AI.

- Gartner (Sep 2026): 87% of customers say access to a human is essential when GenAI is used. A chatbot that cannot resolve with high confidence should give a visible path to a human with the collected context, not act as a containment trap. https://www.gartner.com/en/newsroom/press-releases/2026-09-02-gartner-finds-only-27-percent-of-customers-would-try-a-chatbot-again-after-a-negative-experience
- NiCE voice-agent guide: escalation is policy, not ad hoc judgment. Transfer on low confidence, strong frustration, a request for a person, and always for complaints, disputes and sensitive cases; pass the transcript, intent and steps taken so nobody repeats themselves. https://www.nice.com/ai-voice-agents/ai-voice-agent-for-customer-service
- LiveKit handoff pattern: triggers are out-of-domain request, sentiment or frustration, and low confidence; the receiver gets a context package. https://livekit.com/blog/handoff-pattern-voice-agents
- Vendor guidance (Bland, Peakflo) agrees: cap re-prompts (two in a row, three total), honour an explicit request for a person at once, and phrase the handoff as acknowledge, name what happens next, give a concrete time. Vendor blogs, practice hints only. https://www.bland.ai/blog/voice-ai-that-escalates-to-a-human-agent-when-it-fails and https://peakflo.co/blog/warm-call-transfer-ai-voice-agent-human-escalation

## Decision
Enforced in code (`api/app/agent/guest.py`), not only in the prompt:
1. Each turn ends in a resolution from case or KB data, or a handover. No open "anything else?" questions.
2. At most one clarifying question per conversation. A second question is stripped; if nothing safe is left, the agent hands over.
3. Immediate handover, no question, no arguing, on: anger or "human/manager" words, money, hotel or move, danger or health, a vulnerable guest, a repeated issue, low confidence, or an LLM failure.
4. The handover line acknowledges, names the team ("I am passing this to <team> now"), promises a callback time from the case `due_at`, and closes. If the case has no future due time it says "as soon as possible" and never invents a time.
5. The handover opens or updates a case (`open_guest_case`, `request_handover`) so staff see it on the radar.
6. Voice: after the last sentence is spoken the server sends `call_end` (with `callback_by`) and the client hangs up. A short thanks or goodbye after an answer also ends the call.
7. Existing guardrails stay: no codes, no invented money, times or promises.

## Consequences
- Fewer loops and shorter calls; every difficult call lands with a named team and a time.
- Some resolvable cases are handed over early (repeated issue, vulnerable guest). Accepted: a wrong handover costs a callback, a wrong argument costs trust.
- Word lists cover en, de, fr, es, pt, it. Other languages fall back to the low-confidence handover.
- Goldens (`api/evals/golden.yaml`) grade question count, handover correctness and invented times.
