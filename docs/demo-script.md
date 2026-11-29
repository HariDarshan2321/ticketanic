# Demo script

Live web: https://ticketanic-web-tjuf7he3ma-ew.a.run.app · API docs: https://ticketanic-api-955645405543.europe-west1.run.app/docs

Before recording: log in (password + SMS), open the Radar at replay time Sat 10:00, put one phone with WhatsApp next to the laptop (its number must be in `DISPATCH_PHONES`), close other tabs, turn off notifications, use a headset for the voice part.

## 2:00 demo video: runbook for an agent or a person

Read this section top to bottom. It is complete: you need no other context to record the video and write its transcript.

### What you are making
- **Product:** Ticketanic, built for Arbio (a company that rents furnished apartments). It reads Arbio's data (bookings, smart-lock readings, emails, guest chats, repair jobs), finds guest problems, gives each one an owner and steps, sends work to field staff on WhatsApp, and closes a case only when a person verifies the fix. **Tic** is its ops agent: staff talk to Tic in plain words.
- **Deliverable 1:** one screen recording, **2:00 or less**, of the live app at `https://ticketanic-web-tjuf7he3ma-ew.a.run.app`, with voice.
- **Deliverable 2:** a transcript file with timestamps (format at the end of this section).
- **Shape of the video:** 0:00–0:30 a teammate explains the problem and says "Tic, take over." 0:30–2:00 Tic explains four cases in the first person while the screen shows them.

| # | Case | Type | What it proves |
|---|---|---|---|
| 1 | Daniel's smart-lock battery at 9 % before he arrives at 23:30 | Proactive: no guest has written | Found in the data first, sent to a phone on WhatsApp, fixed, verified by a person |
| 2 | Anna's heating broke again | Reactive: a person is needed | The guest agent answers honestly; staff get a playbook per team |
| 3 | Henrik asks for the wifi | Reactive: solved without a person | The agent answers from the newest facts |
| 4 | The entry door of a building is broken | Ops: one message to many guests | Tic finds every guest in the building and their channel, sends after a person confirms |

### Before recording (all must be true)
1. **Fresh data.** Ask the owner for a prod reset (they run `make demo` against prod ClickHouse and restart the API). Each case works once per reset. Check: the Radar shows "Sat 10:00", **Above water 13**, **Below water 6**.
2. **Logged in.** Open `/login` → click **Jury login (no password, no SMS)**. Check: you land on `/radar`.
3. **Four browser tabs, in this order:**
   - Tab 1: Radar (`/radar`).
   - Tab 2: Anna's guest page. Radar → open "Anna Zielińska: fault is back after No heating, gas boiler shows F.28" → **Show guest link + QR** → open that link.
   - Tab 3: Henrik's guest page. Radar → open "Henrik Lund: There is no Vodafone Station…" → **Show guest link + QR** → open that link.
   - Tab 4: Tic (`/assistant`).
4. **Phone.** Case 1 sends a real WhatsApp to the owner's phone. The owner sends "hi" to the Vonage WhatsApp sandbox before recording and stays ready to reply.
5. **Screen.** Browser at 1440 px wide, zoom 125 %, other tabs closed, notifications off.

### Recording
Record the screen in one take or in five short takes (intro + one per case). Waits are normal (WhatsApp delivery, voice note, a 15 s Verify, agent replies of 5–10 s). Cut them in the edit. Narration can be live or added afterwards: a teammate reads Tic's lines in a calm voice, or the lines are generated with Gradium text-to-speech.

### Script

**0:00–0:30 · Teammate on camera, Tab 1 (Radar) on screen**
> "Arbio rents hundreds of apartments across Europe. When something breaks, a person reads the whole chat, writes the tickets, chases cleaning, maintenance and the local team, and the guest waits in the flat. Worse: many problems are already visible in the data before any guest writes. A lock battery, a repeat fault, a broken door. Nobody reads those signals together. So we built a lookout. Tic, take over."

**0:30–2:00 · Tic speaks in the first person**

| Time | Case | Action (exact) | Success check on screen | Tic says |
|---|---|---|---|---|
| 0:30 | Radar | Tab 1. Point at the **Below water** lane. | Two lanes: Above water 13, Below water 6. | "Thanks. I'm Tic, Ticketanic's ops agent. I read every incoming event as it happens: bookings, smart locks, emails, WhatsApp, guest chats. Below water are six problems no guest has seen yet." |
| 0:42 | 1 | Click "23:30 today: Daniel Okafor may be locked out of Lindenhof Studio 11" → click **Dispatch** → scroll to **Field conversation**. | "Sent to Sophie Wendt. Waiting for the reply…" and the German task in Field conversation. | "Daniel lands at 23:30. His lock battery is at 9 percent. I don't guess what to do: a playbook card gives me the steps and the owner. I send Sophie the task on WhatsApp, in German." |
| 0:57 | 1 | Phone: reply `1`. Then a **voice note** (hold the mic): "Erledigt, Batterien gewechselt, Backup-Code getestet." Reload the page. Tick **Guest informed** → click **Verify fix** → wait about 15 s. | Steps DONE, the transcript in Field conversation, "Fix reported by Sophie Wendt — verify", then **"Prevented — fixed before the guest noticed"**. | "She replies 1, then a voice note. I transcribe it and check it really says done. Then a person verifies. Prevented. Daniel never knew." |
| 1:12 | 2 | Tab 2 → **Write** → type "The heater is still not working and the bedroom is very cold. When will someone come?" → Enter. Then Tab 1 → open Anna's case → scroll the steps. | Reply in 5–10 s: apology, cleaner checks with a photo, technician being organised, time told when confirmed, mentions the fix on 12 November. No time promised. The case shows 8 steps with owner teams. | "When a guest does write, my colleague the guest agent answers on Arbio's own guest page. It knows Anna's last repair and the plan, and it never promises a time, money or a door code." |
| 1:27 | 3 | Tab 3 → **Write** → type "Hi! What is the wifi name in my apartment, and where is the router?" → Enter. | "…KB12-5G, and the router is located in the hallway cupboard on the top shelf." | "Henrik asks for the wifi. The old bot sent guests to a router that was replaced. We answer from the newest facts. No person needed." |
| 1:38 | 4 | Tab 4 → type "The entry door of Lindenhof front building is broken, tell all guests in that building to use the back gate." → Send. Then type `yes` → Send. | "Send this to 2 guests in Lindenhof front building (1 Airbnb, 1 Booking.com) … Say yes to confirm." then "Done. Sent to 2 guests in Lindenhof front building." | "Now a street door breaks. One sentence from staff, and I find every guest in that building and the channel they booked through. I send only after a person confirms." |
| 1:52 | Close | Tab 1 (Radar). | — | "Found before the guest, verified by a person, a whole building told at once. No more icebergs. I'm ready for Monday." |

Over 2:00 after trimming: drop the case 3 row first, then the staff-steps part of case 2. Never drop case 1.

### Transcript to hand back (deliverable 2)
Save as `demo-transcript.md`, one line per spoken sentence, with the final video's timestamps:
```
[00:00] Teammate: Arbio rents hundreds of apartments across Europe. …
[00:30] Tic: Thanks. I'm Tic, Ticketanic's ops agent. …
```
Under the lines, list what each case showed and whether its success check passed (for example "Case 1: Prevented shown at 01:09 — passed"). If a check failed, say what the screen showed instead.

### If the screen does not match
- **Case 1, steps stay ACCEPTED:** a typed "Done" does not count; send a voice note. Do not use "nicht", "noch" or "not" in it. **No WhatsApp arrives:** the sandbox 24 h window is closed; the owner sends "hi" from the phone, then click **Dispatch** again.
- **Verify shows "Sending…":** wait up to 20 s (closing drafts a playbook card with Gemini).
- **Case 2 reply is "I am passing this to Guest Communication…":** that is the safety handover (for example a slow model). Keep it, or ask for a reset and retake.
- **Case 3:** ask once, as a question. "The internet is broken", or the same question twice, goes to a person on purpose. The case stays open with "Guest Told · guest_agent"; do not say it closes itself.
- **Case 4:** plain "Lindenhof" matches two buildings and Tic asks which; say "front building". Booking.com and Airbnb delivery is mocked and labelled as mocked; each message is stored in ClickHouse. Guests do not see past messages on their page yet, so stay on Tic.
- Do not click **Approve** on the Kanalblick knowledge draft: it still says "Vodafone Station".
- **Any retake of a case:** ask for a prod reset first.

### What happens in the backend (for questions)
- **Radar:** every booking, lock reading, email, chat and repair job is an append-only event in ClickHouse. Rules R1–R5, R8 and E9 are SQL that rebuild the state at time T. Each hit becomes a case with owner, priority and deadline.
- **Case 1:** playbook card `lock_battery_before_arrival` (YAML) sets steps, owners, escalation and the guest line. The Vonage Messages API sends WhatsApp; inbound webhooks are verified. Gradium speech-to-text detects the language; Gemini reads the meaning. Verify writes `case_events`; nothing closes without a person.
- **Case 2:** the Gemini guest agent gets the stay's cases, property memory and approved knowledge. Every sentence is checked in code (no codes, money, times, promises, false action claims, unsafe advice). Anger, money, a move or a hotel hands over to a person. Recorded eval: 42/42, 0 code leaks.
- **Case 3:** the agent reads unit facts and repair jobs. Guest words never change the knowledge base; only a named approver does.
- **Case 4:** Tic (Gemini with tools over the same engine) finds the building in the data-pack hierarchy and the guests staying today. Every write needs a person's confirm.
- **Login:** staff log in with password + Vonage SMS code. For judging, the **Jury login** button on `/login` skips both while `JURY_LOGIN_OPEN=true`.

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
