# Demo script

Live web: https://ticketanic-web-tjuf7he3ma-ew.a.run.app · API docs: https://ticketanic-api-955645405543.europe-west1.run.app/docs

Before recording: log in (password + SMS), open the Radar at replay time Sat 10:00, put one phone with WhatsApp next to the laptop (its number must be in `DISPATCH_PHONES`), close other tabs, turn off notifications, use a headset for the voice part.

## 2:00 video: a teammate opens, Tic tells four cases (runbook for a person or an agent)

Goal: a 2:00 screen recording (Loom, public link) on the live app: 30 s of a teammate on the problem, then 1:30 of Tic, the ops agent, telling the cases in the first person. Four cases: proactive fix, guest with a person needed, guest answered without a person, and one message to a whole building.

### 0. Setup (before recording)
| # | Do | Check |
|---|---|---|
| 0.1 | Ask for a prod data reset (owner runs `make demo` against prod ClickHouse and restarts the API). Each case works once per reset. | Radar shows "Sat 10:00", Above water 13, Below water 6. |
| 0.2 | Open `https://ticketanic-web-tjuf7he3ma-ew.a.run.app/login` → click **Jury login (no password, no SMS)**. | You land on `/radar`, top right says "Jury (demo)". |
| 0.3 | Radar → open "Anna Zielińska: fault is back…" → **Show guest link + QR** → open the link in a new tab. Repeat for "Henrik Lund: There is no Vodafone Station…". | Guest pages show "Your trip", Report a problem, Write. |
| 0.4 | Open `/assistant` in a fourth tab. | Tic panel with a text box. |
| 0.5 | The WhatsApp dispatch goes to the owner's phone (`DISPATCH_PHONES`). That person sends "hi" to the Vonage sandbox and stays next to you for case 1. | — |

### 1. Script: a teammate opens, then Tic tells the story

**0:00–0:30 · Teammate on camera, Radar on screen (about 70 words)**
> "Arbio rents hundreds of apartments across Europe. When something breaks, a person reads the whole chat, writes the tickets, chases cleaning, maintenance and the local team, and the guest waits in the flat. Worse: many problems are already visible in the data before any guest writes. A lock battery, a repeat fault, a broken door. Nobody reads those signals together. So we built a lookout. Tic, take over."

**0:30–2:00 · Tic speaks in the first person (about 210 words).** A teammate reads Tic's lines in a calm voice, or the lines are generated with Gradium text-to-speech. The screen follows the "Do" column.

| Time | Do (exact) | Expect on screen | Tic says |
|---|---|---|---|
| 0:30 | Radar tab. Point at **Below water**. | 13 above, 6 below, Sat 10:00. | "Thanks. I'm Tic, Ticketanic's ops agent. I read every incoming event as it happens: bookings, smart locks, emails, WhatsApp, guest chats. Below water are six problems no guest has seen yet." |
| 0:42 | Open "23:30 today: Daniel Okafor may be locked out of Lindenhof Studio 11" → **Dispatch**. | "Sent to Sophie Wendt…"; German task in Field conversation. | "Daniel lands at 23:30. His lock battery is at 9 percent. I don't guess what to do: a playbook card gives me the steps and the owner. I send Sophie the task on WhatsApp, in German." |
| 0:57 | Phone: reply `1`, then a voice note "Erledigt, Batterien gewechselt, Backup-Code getestet". Reload → tick **Guest informed** → **Verify fix** (~15 s). | "Fix reported by Sophie Wendt — verify", then "Prevented". | "She replies 1, then a voice note. I transcribe it and check it really says done. Then a person verifies. Prevented. Daniel never knew." |
| 1:12 | Anna's tab → **Write** → "The heater is still not working and the bedroom is very cold. When will someone come?" | Honest reply: cleaner checks, technician organised, no time promised, mentions the fix on 12 November. | "When a guest does write, my colleague the guest agent answers on Arbio's own guest page. It knows Anna's last repair and the plan, and it never promises a time, money or a door code." |
| 1:27 | Henrik's tab → **Write** → "Hi! What is the wifi name in my apartment, and where is the router?" | "…KB12-5G, … hallway cupboard on the top shelf." | "Henrik asks for the wifi. The old bot sent guests to a router that was replaced. We answer from the newest facts. No person needed." |
| 1:38 | Assistant tab → "The entry door of Lindenhof front building is broken, tell all guests in that building to use the back gate." → Send → `yes` → Send. | "Send this to 2 guests in Lindenhof front building (1 Airbnb, 1 Booking.com)… Say yes to confirm." → "Done. Sent to 2 guests…" | "Now a street door breaks. One sentence from staff, and I find every guest in that building and the channel they booked through. I send only after a person confirms." |
| 1:52 | Radar tab. | — | "Found before the guest, verified by a person, a whole building told at once. No more icebergs. I'm ready for Monday." |

Trim every wait in the editor. Over 2:00: drop the Henrik row first.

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
