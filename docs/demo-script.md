# Demo script

Live web: https://ticketanic-web-tjuf7he3ma-ew.a.run.app · API docs: https://ticketanic-api-955645405543.europe-west1.run.app/docs

Before recording: log in (password + SMS), open the Radar at replay time Sat 10:00, put one phone with WhatsApp next to the laptop (its number must be in `DISPATCH_PHONES`), close other tabs, turn off notifications, use a headset for the voice part.

## 2-minute video (Loom)

Say one short sentence per beat. Show, don't explain.

| Time | Screen | Say |
|---|---|---|
| 0:00 | Radar | "Arbio's guests write when something is wrong. Today a person reads the chat, writes tickets and chases teams. Ticketanic does that grunt work." |
| 0:10 | Radar, two lanes | "Above water: a guest wrote. Below water: we found it in the data first. Each case has an owner, a priority and a deadline." |
| 0:20 | Studio 11 lock case | "Lock battery low, guest arrives at 23:30, the night has one person on call. Nobody has written yet." |
| 0:30 | Click **Dispatch** → phone buzzes → reply `1` | "The step goes to the right person on WhatsApp, the phone they already use. They accept with one key." |
| 0:40 | Voice note "Erledigt, Batterien gewechselt" → "Fix reported by Sophie — verify" → tick **Guest informed**, click **Verify fix** → closed as prevented | "The voice note reports the fix; Gradium turns it into text. A person verifies before the case closes, so nothing closes on a guess." |
| 0:50 | Replay, split screen | "Left: what happened without us. Right: what Ticketanic saw at the same minute." |
| 1:00 | Guest page `/g/…` → **Call** | "The guest calls. The agent answers from the case, in the guest's language." Ask: "Any news about the heating? What's the door code?" |
| 1:15 | Agent answers the next step, refuses the code | "Guardrails are code, not prompts: no door codes, no money promises." Ask for a hotel → "A colleague joins now." |
| 1:25 | Knowledge → **Approve** | "The bot was wrong about the router. Staff approve the fix with their name. Guests can't change knowledge." |
| 1:35 | Assistant panel: "list urgent cases" | "Staff ask the ops assistant in plain words." |
| 1:45 | Metrics | "Reported to fixed, same day. Every change is a row in ClickHouse." |
| 1:55 | Radar | "From guest problem to fixed. Often before the guest notices." |

## Partner clips (20–30 s each, for the partner channels)

Record one short screen clip per partner. Say what it does and where it is in the code.

| Partner | Show | Code |
|---|---|---|
| Gemini | Guest chat answer from the case; KB fix draft on Knowledge | `api/app/agent/guest.py`, `api/app/agent/learn.py`, `api/app/extract/gemini.py` |
| Gradium | Guest **Call**: speak, hear the answer, interrupt it (barge-in) | `api/app/routers/live.py`, `api/app/integrations/gradium.py` |
| Vonage | Login with SMS code (2FA); Dispatch → WhatsApp → reply `1` | `api/app/auth/verify.py`, `api/app/integrations/vonage.py`, `api/app/routers/webhooks.py` |
| ClickHouse | Metrics page: the live queries with rows and ms | `api/app/db/schema.sql`, `api/app/rules/*.sql`, `api/app/routers/metrics.py` |
| Tavily | Guest asks for a hotel; the staff tip lists candidate hotels with links | `api/app/integrations/tavily.py`, `api/app/agent/lookups.py` |
| Aikido | Aikido dashboard for the repo, then `docs/aikido-report.md` before/after | `.github/workflows/security.yml` |

## If something fails live
- Voice does not start: use the guest chat (same agent, same guardrails).
- WhatsApp does not arrive: click **Does not answer** to show escalation instead.
- Before recording, send any WhatsApp to the sandbox number from the phone (opens the 24 h window). A redeploy forgets which case a reply belongs to: dispatch again after any deploy.
- A voice note with "not", "nicht" or "noch" is read as not done on purpose; say it plainly.
- API slow: the Replay screen still tells the story.
