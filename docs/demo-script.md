# Demo script

Live web: https://ticketanic-web-tjuf7he3ma-ew.a.run.app · API docs: https://ticketanic-api-955645405543.europe-west1.run.app/docs

Before recording: log in (password + SMS), open the Radar at replay time Sat 10:00, put one phone with WhatsApp next to the laptop (its number must be in `DISPATCH_PHONES`), close other tabs, turn off notifications, use a headset for the voice part.

## 2-minute video (Loom): three cases

Record in Loom with the screen and a small face bubble. Share the video as public. Three takes, one per part; trim the waits.
Put the phone on screen with macOS iPhone Mirroring, or open WhatsApp Web in a second window next to the browser.

**Before you record**
- Ask for a prod data reset, so every case is fresh: the lock case open, the wifi fix pending, no earlier chats.
- Send "hi" to the Vonage sandbox from the phone (opens the 24 h window).
- Log in, open Radar and Knowledge in two tabs. Open Anna's and Henrik's guest links on the phone or in a narrow window.
- Do Not Disturb on, browser zoom 125 %.

### Take 1 · Case 1, proactive: fixed before the guest notices (0:00–1:00)
| Do | Say |
|---|---|
| Radar | "At Arbio, when a guest has a problem, a person reads the chat, writes tickets and chases teams. The guest just waits. Ticketanic finds the problem first, and closes it only when it's really fixed." |
| Point at **Below water** | "Every booking, lock reading, email and chat is an event in ClickHouse. Our rules are SQL over that data. These six problems: no guest has written yet." |
| Open Daniel's lock case | "Daniel lands at 23:30 and checks in by himself. His lock battery is at 9 percent. The AI doesn't decide what happens. Playbook cards do: the steps, the team, when to escalate, what the guest hears." |
| **Dispatch** → WhatsApp arrives → reply `1` | "Vonage sends Sophie the task on WhatsApp, in German. She replies 1." |
| Send voice note "Erledigt, Batterien gewechselt, Backup-Code getestet" | "When she's done she sends a voice note. Gradium transcribes it, and Gemini checks that it really says done." |
| "Fix reported — verify" → tick **Guest informed** → **Verify fix** → Prevented | "Nothing closes by itself. A person verifies. Prevented, before Daniel ever noticed." |

### Take 2 · Case 2, reactive: a person is needed (1:00–1:25)
| Do | Say |
|---|---|
| Anna's guest link → **Write**: "The heater is still not working and the bedroom is very cold. When will someone come?" | "When a guest does write, it's on Arbio's own guest page. Anna's heating broke again." |
| The answer appears | "The agent knows the last repair and the plan. It never promises a time, money or a door code. Those rules are in code, not in the prompt." |
| Staff view of Anna's case, scroll the steps | "Staff see who does what, team by team." |

### Take 3 · Case 3, reactive: solved without a person (1:25–2:00)
| Do | Say |
|---|---|
| Knowledge → Kanalblick internet fix → **Approve** | "It also learns. Arbio's bot was wrong in 3 of 14 chats. Here it told guests about a router that was replaced. Ticketanic drafted the fix, and Lena approves it." |
| Henrik's guest link → **Write**: "Hi! What is the wifi name in my apartment, and where is the router?" | "Now Henrik asks for the wifi. The right answer, right away." |
| Radar: Henrik's chat case is gone | "His case closes itself. Nobody touched it. Live on Cloud Run with Arbio's data. You could use it on Monday." |

Ask case 3 as a question, not a complaint: "the internet is broken" goes to a person on purpose. Ask it once; the same question twice counts as a conflict and also goes to a person.

## Partner clips (20–30 s each, for the partner channels)

Record one short screen clip per partner. Say what it does and where it is in the code.

| Partner | Show | Code |
|---|---|---|
| Gemini | Guest chat answer from the case; KB fix draft on Knowledge | `api/app/agent/guest.py`, `api/app/agent/learn.py`, `api/app/extract/gemini.py` |
| Gradium | Guest **Call**: speak, hear the answer, interrupt it (barge-in) | `api/app/routers/live.py`, `api/app/integrations/gradium.py`, `api/app/integrations/stt.py` |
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
