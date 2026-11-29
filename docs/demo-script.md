# Demo script

Live web: https://ticketanic-web-tjuf7he3ma-ew.a.run.app · API docs: https://ticketanic-api-955645405543.europe-west1.run.app/docs

Before recording: log in (password + SMS), open the Radar at replay time Sat 10:00, put one phone with WhatsApp next to the laptop (its number must be in `DISPATCH_PHONES`), close other tabs, turn off notifications, use a headset for the voice part.

## 1:30 video: four cases (runbook for a person or an agent)

Goal: a 1:30 screen recording (Loom, public link) with voiceover, on the live app. Four cases: proactive fix, guest with a person needed, guest answered without a person, and one message to a whole building.

### 0. Setup (before recording)
| # | Do | Check |
|---|---|---|
| 0.1 | Ask for a prod data reset (owner runs `make demo` against prod ClickHouse and restarts the API). Each case works once per reset. | Radar shows "Sat 10:00", Above water 13, Below water 6. |
| 0.2 | Open `https://ticketanic-web-tjuf7he3ma-ew.a.run.app/login` → click **Jury login (no password, no SMS)**. | You land on `/radar`, top right says "Jury (demo)". |
| 0.3 | Radar → open "Anna Zielińska: fault is back…" → **Show guest link + QR** → open the link in a new tab. Repeat for "Henrik Lund: There is no Vodafone Station…". | Guest pages show "Your trip", Report a problem, Write. |
| 0.4 | Open `/assistant` in a fourth tab. | Tic panel with a text box. |
| 0.5 | The WhatsApp dispatch goes to the owner's phone (`DISPATCH_PHONES`). That person sends "hi" to the Vonage sandbox and stays next to you for case 1. | — |

### 1. Script (about 180 words; trim every wait in the editor)
| Time | Do (exact) | Expect on screen | Say |
|---|---|---|---|
| 0:00 | Radar tab. Point at **Below water**. | Two lanes, 13 above, 6 below. | "The Titanic did not sink because nobody saw the iceberg. The warning never reached the bridge. Ticketanic is Arbio's lookout: incoming events from every channel land in one place. Below water: six problems no guest has seen yet." |
| 0:15 | Click "23:30 today: Daniel Okafor may be locked out of Lindenhof Studio 11" → **Dispatch**. | "Sent to Sophie Wendt. Waiting for the reply…"; German task in Field conversation. | "Daniel lands at 23:30 and his lock battery is at 9 percent. Playbook cards, not the AI, decide the steps. One click sends Sophie the task on WhatsApp." |
| 0:30 | Phone: reply `1`, then a voice note "Erledigt, Batterien gewechselt, Backup-Code getestet". Reload. Tick **Guest informed** → **Verify fix**; wait ~15 s. | "Fix reported by Sophie Wendt — verify", then "Prevented — fixed before the guest noticed". | "She replies 1, then a voice note. Gradium transcribes it, Gemini checks it says done. A person verifies: prevented, before Daniel noticed." |
| 0:45 | Anna's tab → **Write** → "The heater is still not working and the bedroom is very cold. When will someone come?" → Enter. | Reply in ~5–10 s: sorry, cleaner checks with a photo, technician organised, time told when confirmed, mentions the fix on 12 November. No time promised. | "When a guest writes, the agent knows the last repair and never promises a time, money or a door code. That rule is code." |
| 0:55 | Henrik's tab → **Write** → "Hi! What is the wifi name in my apartment, and where is the router?" → Enter. | "…KB12-5G, and the router is located in the hallway cupboard on the top shelf." | "Henrik asks for the wifi: the right answer from the newest facts. No person needed." |
| 1:05 | Assistant tab → type "The entry door of Lindenhof front building is broken, tell all guests in that building to use the back gate." → Send → type `yes` → Send. | "Send this to 2 guests in Lindenhof front building (1 Airbnb, 1 Booking.com) … Say yes to confirm." then "Done. Sent to 2 guests in Lindenhof front building." | "The entry door is broken. One sentence to Tic, our ops agent: it finds every guest in that building and their channel, and sends after I confirm." |
| 1:20 | Radar tab. | — | "Found before the guest, verified by a person, a whole building told in one click. No more icebergs. Ready for Monday." |

Over 1:30: drop the Henrik row first.

### 2. If the screen does not match
- Case 1, steps stay ACCEPTED: a typed "Done" does not count; send a voice note. Do not use "nicht", "noch" or "not" in it. No WhatsApp arrives: the sandbox 24 h window is closed; send "hi" from the phone, then **Dispatch** again.
- Verify shows "Sending…": wait up to 20 s (closing drafts a playbook card with Gemini).
- Case 2 reply is "I am passing this to Guest Communication…": that is the safety handover (slow model). Keep it, or reset and retake.
- Case 3: ask once, as a question. "The internet is broken" or the same question twice goes to a person on purpose. The case stays open with "Guest Told · guest_agent"; do not say it closes itself.
- Case 4: plain "Lindenhof" matches two buildings and Tic asks which; say "front building". Booking.com and Airbnb delivery is mocked and labelled as mocked; each message is stored in ClickHouse. Guests do not see past messages on their page yet, so stay on Tic.
- Do not click Approve on the Kanalblick knowledge draft: it still says "Vodafone Station".
- Any retake of a case: ask for a prod reset first.

### 3. What happens in the backend (for questions)
- **Radar:** every booking, lock reading, email, chat and repair job is an append-only event in ClickHouse; rules R1–R5, R8, E9 are SQL that rebuild the state at time T; each hit is a case with owner, priority and deadline.
- **Case 1:** playbook card `lock_battery_before_arrival` (YAML) sets steps, owners, escalation and the guest line. Vonage Messages API sends WhatsApp; inbound webhooks are verified. Gradium speech-to-text auto-detects the language; Gemini reads the meaning. Verify writes `case_events`; nothing closes without a person.
- **Case 2:** Gemini guest agent with the stay's cases, property memory and approved knowledge; every sentence is checked in code (no codes, money, times, promises, false action claims, unsafe advice); anger, money, a move or a hotel hands over. Recorded eval 42/42, 0 code leaks.
- **Case 3:** the agent reads unit facts and repair jobs; guest words never change the knowledge base, only a named approver does.
- **Case 4:** Tic (Gemini with tools over the same engine) finds the building in the data-pack hierarchy and the guests staying today; every write needs a confirm.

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
