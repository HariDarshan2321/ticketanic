# Demo script

Live web: https://ticketanic-web-tjuf7he3ma-ew.a.run.app · API docs: https://ticketanic-api-955645405543.europe-west1.run.app/docs

Before recording: log in (password + SMS), open the Radar at replay time Sat 10:00, put one phone with WhatsApp next to the laptop (its number must be in `DISPATCH_PHONES`), close other tabs, turn off notifications, use a headset for the voice part.

## 2:30 video (Loom): four cases

Record in Loom with the screen and a small face bubble; share as public. Five short takes, trim the waits.
Step-by-step guide with what you will see and what happens in the backend: ask Darshan for the "Ticketanic Recording Guide" page.

**Before you record**
- Ask for a prod data reset (Sat 10:00, every case fresh). Each case works once.
- Log in with **Jury login** on the login page (no password, no SMS).
- Open 4 tabs: Radar · Anna's guest page and Henrik's guest page (case page → **Show guest link + QR**) · Assistant.
- The dispatch goes to Darshan's WhatsApp: record case 1 with him. Send "hi" to the Vonage sandbox first.

| Time | Click | Say |
|---|---|---|
| 0:00 | Radar | "The Titanic did not sink because nobody saw the iceberg. The warning never reached the bridge. At Arbio, a person reads every chat, writes the tickets and chases the teams, while the guest waits." |
| 0:12 | Radar, point at the lanes | "Ticketanic is the lookout. Incoming events from every channel, bookings, smart locks, emails, WhatsApp, guest chats, land in one place. Rules run as SQL on ClickHouse. Above water: a guest wrote. Below water: six icebergs no guest has seen yet." |
| 0:28 | Daniel's lock case (below water) | "Daniel lands at 23:30 and his lock battery is at 9 percent. The AI does not decide what to do. Playbook cards do: steps, team, escalation, and what the guest hears." |
| 0:40 | **Dispatch** → phone: reply `1`, then a **voice note** "Erledigt, Batterien gewechselt, Backup-Code getestet" → reload | "One click sends Sophie the task on WhatsApp, in German. She replies 1, and when she is done, a voice note. Gradium transcribes it, Gemini checks it really says done." |
| 1:00 | Tick **Guest informed** → **Verify fix** (about 15 s) → Prevented | "Nothing closes by itself. A person verifies. Prevented, before Daniel ever noticed." |
| 1:08 | Anna's guest page → **Write**: "The heater is still not working and the bedroom is very cold. When will someone come?" | "When a guest does write, it is on Arbio's own guest page. Anna's heating broke again. The agent knows the last repair and the plan, and never promises a time, money or a door code. That is code, not a prompt." |
| 1:25 | Anna's case, scroll the steps | "Staff get the playbook, team by team." |
| 1:30 | Henrik's guest page → **Write**: "Hi! What is the wifi name in my apartment, and where is the router?" | "Henrik asks for the wifi. Arbio's old bot sent guests to a router that no longer exists. Ticketanic answers from the newest facts. No person needed." |
| 1:45 | Assistant → "The entry door of Lindenhof front building is broken, tell all guests in that building to use the back gate." | "Now a whole building. The entry door is broken. One sentence to Tic, our ops agent. It finds every guest staying in that building, and the channel each one booked through." |
| 2:00 | Type **yes** | "I confirm, and they are all told. Tic can also tell me what is urgent, or dispatch and escalate, always after a person confirms." |
| 2:12 | Knowledge page (bot truth meter) | "And it learns: closed cases draft new playbooks, stale knowledge gets a fix, and nothing goes live without a named approver." |
| 2:22 | Radar | "Found before the guest, verified by a person, a whole building told in one click. No more icebergs. You could use it on Monday." |

What to expect, and traps:
- Case 1: a typed "Done" does not mark steps done; only a voice note does. Avoid "nicht", "noch", "not" in the note.
- Case 3: ask it as a question, once. "The internet is broken" goes to a person on purpose; the same question twice counts as a conflict. The answer is logged on the case ("Guest Told · guest_agent"); the case stays open, so do not say it closes itself.
- Case 4: say "front building"; plain "Lindenhof" matches two buildings and Tic asks which. Tic answers "Send this to 2 guests in Lindenhof front building (1 Airbnb, 1 Booking.com) … Say yes to confirm", then "Done. Sent to 2 guests …". Booking.com and Airbnb delivery is mocked and labelled as mocked; each message is stored in ClickHouse. Guests do not see past messages on their page yet, so stay on Tic.
- Do not click Approve on the Kanalblick knowledge draft: it still says "Vodafone Station".
- Over 2:30: cut the Knowledge line first, then Anna's staff steps.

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
