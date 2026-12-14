v1.1.230: Per-account machine ID isolation in Client Manager. AIR keys the
machine id Habbo generates, and the encrypted local store behind it, to the
application id in META-INF/AIR/application.xml. Every account therefore
reported one shared device. Each Classic AIR standalone launch now rewrites
that id for its own ticket (com.sulake.habboair.<avatarId>) before the
runtime starts, so an account keeps its own machine id, ELS and local store,
and several clients can run side by side.

The shipped manifest is snapshotted before the first rewrite and restored
afterwards, and every launch starts from that pristine copy, so a stale
avatar id can never leak into the next account. An opaque LIC... AIR license
is bound to one application id; when the rewritten id is refused it is parked
as license.appbound.txt so AIR can validate the bundle, and a client that
exits immediately is detected, reported and rolled back to the shared
identity. DevID or absent licenses need no parking.

Two new Client Manager preferences, both on: per-account machine ID, and the
license fallback. Turning either off restores the manifest and any parked
license, exactly as shipped. The ticket stays in RAM only; only the avatar id
is ever read, and a ticket without trailing digits falls back to a stable
hash so an account does not gain a new machine id on every login. The overlay
also follows the account that just launched and reads its own
com.sulake.habboair.<avatar> chat feed.

Existing Accounts, Clientless, Discord, room, AI and G-Earth routes are
unchanged. Accounts share one machine id again if isolation is switched off.

v1.1.229 candidate: Accounts > Client Manager opens an optional standalone
client manager. Existing account launch, Clientless, Discord, room, AI and
G-Earth controllers are unchanged. Official client builds are downloaded
only from approved HTTPS Habbo/Habbo X hosts, staged in a separate
ManagedClients directory and checked for required files before installation.
Previously installed versions are retained. AIR packages that require
runtime patches are not modified; use the official or Bobba launcher instead.
Choose and open an installed Bobba Launcher for AirPlus, Bobba Client,
custom SWFs, its updater, tray and language settings. Companion does not
transfer credentials to the third-party launcher or control those clients.
Standalone launch accepts a fresh matching ticket locally; it does not
verify login or provide Companion packet controls. Use existing Accounts
routes for controlled sessions. The existing Updates tab remains unchanged.
This candidate requires regression and live Windows testing before release.

v1.1.102: Clientless Bot can now run multiple saved accounts at once.
Use MULTI-ACCOUNT CLIENTLESS > Select all (or Ctrl/Shift highlight) >
Run highlighted (Direct TCP). Each account has an isolated game TCP
session, saved official login, room join, walk and anti-AFK state.
Disconnect highlighted stops just those accounts. Starts are staggered,
and no multi-account run starts on app launch. The current Room ID is
shared for that run. To give accounts different destinations, select
each profile and use Save positions for current account; the room-wide
saved positions remain the fallback. G-Earth supports one intercepted
profile at a time; the group-start button explicitly uses Direct TCP.
One existing G-Earth-profile may remain connected while extra Direct TCP
accounts run alongside it. See README.md for details.

v1.1.101: Stationary anti-AFK toggle in Clientless Bot. Save it
independently for each account. It is OFF by default and sends a
mapped LookTo packet to the avatar's current, verified tile about
every 4 minutes of no game actions, without walking or chatting.
Pauses during auto-walk/other actions and invalidates stale location
on room switch, disconnect or reconnect. Works with G-Earth ON/OFF.
It is a best-effort activity packet; whether Habbo resets its
server-side AFK timer is NOT verified. See README.md for details.

v1.1.100: Fix G-Earth 1.5.4-beta-29 error "The port is in use by
pythonw.exe". This beta uses 127.0.0.2:31451 for its first Flash
proxy listener; v1.1.99 mistakenly also bound Companion's relay on
127.0.0.2:31451. Now G-Earth listens on 127.0.0.2:31451 and the
Companion upstream listens on 127.0.0.3:31451. The new hostname
127.0.0.3.nip.io must resolve to 127.0.0.3; test using "Check bridge
hostname" before starting the bot. Close the failed G-Earth window,
then reconnect. Never kill pythonw.exe (this is Companion).
This corrects the observed port collision; full live compatibility
still requires checking incoming/outgoing packets in G-Earth.

v1.1.99: Clientless Bot G-Earth ON now routes post-login game packets
through the actual local G-Earth Flash proxy's block/replace pipeline
using a plaintext loopback relay (127.0.0.2/127.0.0.3:31451).
SSO login, DH negotiation and RC4 keys remain in Companion.
Close existing G-Earth windows and check bridge hostname first.
Requires 127.0.0.3.nip.io to resolve to 127.0.0.3; if blocked,
add "127.0.0.3 127.0.0.3.nip.io" to your Windows hosts file.
OFF keeps original Direct TCP. ON does not bypass a disconnected
bridge. Experimental; see README.md for setup and limitations.

v1.1.98: Clientless Bot now has an optional pre-start G-Earth
interception toggle. OFF (default) keeps the existing Direct TCP
login, chat, room entry and automatic walking unchanged.
ON is an explicit preview only: clientless start is blocked until
the G-Earth traffic interception/modify bridge has been built
and verified. It never silently falls back to Direct TCP.
A local extension-port readiness button is included, but port
reachability alone does not mean packets are intercepted.
Disconnect a running account before switching modes.
See README.md for details.

v1.1.97: Clientless Bot auto-walk after room join. Save primary X,Y and up to
three backup X,Y tiles per Room ID, turn on auto-walk, then select an account.
The bot waits for verified room entry and self-avatar identity, sends Walk
and checks incoming self-position updates for arrival. After 14 seconds
without a confirmed arrival it tries the next backup, then stops.
Does not send a blind walk if identity or room entry is unavailable.
Automatic walking starts OFF until configured. See README.md.

v1.1.96: One-click clientless profile selection. Choose a saved account from
Clientless Bot or click Run selected profile in Accounts; Companion reuses
Windows-vault login or an isolated background Habbo browser, retrieves an
official SSO ticket, authenticates Direct TCP and requests the saved room
(default Coffee House 69118545). No HabboAIR / G-Earth launch is needed for
the exact pinned November 4 WIN63 release. For newer server releases,
source-derived header IDs must be verified first; there is no packet guessing
or CAPTCHA bypass. Automatic G-Earth startup is OFF in clientless-only mode.
No account automatically joins a room on Companion startup. See README.md.

v1.1.95: Added a permanent Coffee House (room 69118545) quick-join button to Clientless Bot, with the last entered Room ID saved across restarts. Saved named AIR packet headers now persist too. No automatic join or new authentication workflow.

v1.1.94: Fixed Clientless Bot Say packet to send the third AIR chat tracking integer (-1). Shout and Whisper packets unchanged. Local send accepted still does not confirm server display.

Habbo Companion v1.1.93 — Clientless Bot controls

A new Clientless Bot sidebar page adds per-account Direct TCP room joining, walking, chatting, whispering, dancing, signs and posture control. Authenticate first in Direct TCP; capture matching named AIR headers from live G-Earth before sending. Only manual, rate-limited commands are allowed, and server acceptance is not guaranteed. Cookies and SSO tickets remain in Companion's existing account flow. See README.md for details.

HABBO COMPANION v1.1.86 — LOCAL ARCTURUS EMULATOR BOOFUZZ
============================================================

Open Protocol Lab and find LOCAL ARCTURUS EMULATOR, below the existing
synthetic mock test. This is the SAME app and existing auto-updater.

- Local-only target: 127.0.0.1:30000. No other IP/port can be entered.
- Enter the real header ID from your Arcturus emulator (decimal or 0xHEX).
- Set 1–50 cases and click Preview frame to inspect the packet WITHOUT
  connecting or sending anything. The length covers header + body.
- Click Run Arcturus local fuzz and explicitly confirm to start boofuzz.
- The sample body is a VL64 32-bit integer and signed one-digit B64 field.
  It does not infer a handler-specific message body or perform login.
- Results are saved only under Companion's local fuzz_lab folder.
- No G-Earth, live Habbo TCP account, SSO ticket or browser token is used.

Run in the Python environment running Companion:
    py -m pip install boofuzz==0.4.2

The earlier sample requested boofuzz 0.4.3; the published PyPI release
verified for this integration is 0.4.2, used in GitHub test workflows.
Multidigit B64 and handler/authentication schemas remain TODOs until
confirmed from emulator source. A rejected test frame proves nothing
about vulnerability or server-side packet validation.

HABBO COMPANION v1.1.85 — ROOM USER CHECKLIST CLEANUP
==========================================================

FIXED: People who have left the Habbo room no longer stay in AI Responder
Reply To forever just because they spoke earlier.

- Habbo UserRemove packets immediately remove players with known room
  avatar indexes from the live room list and selected reply targets.
- A later partially decoded Users packet can no longer overwrite a known
  room index with None, avoiding lost departure tracking.
- AIR-chat-only players and Users records without a known room index
  expire after 90 seconds without fresh room evidence. New chat or room
  updates refresh this expiry. A quiet member with an undecodable index
  might temporarily disappear until they speak again.
- Room changes and disconnects clear prior room targets. The bot never
  quietly changes a Selected users target list to Everyone.
- No changes to AI persona generation, G-Earth Chat packets, installer,
  local per-user public chat recording or update workflow.


HABBO COMPANION v1.1.84 — PERSONA-FIRST AI RESPONDER
=======================================================

This is the same Companion and update channel for you and your friends.

AI RESPONDER CONTROLS
- One Enable AI switch: enables both AI and actual G-Earth sending when
  the AIR session is connected. OFF by default; Stop AI stops both.
- 0–30 second reply-speed slider (one-second steps) for ALL persona modes.
  Zero = no additional cooldown, not zero API/network processing time.
  Default is 10s; older saved values are clamped to 30s.
- Search saved usernames and recreate their chat persona. Log folders
  are discovered automatically—no folder chooser required.
- Use custom personality reveals an editable multiline personality box.
  Selecting a logged persona hides and ignores that generic custom text.
- Reply To has an Everyone (select all) checkbox plus individual room
  user checkboxes. Search to filter names; changes save automatically.
  Current room players refresh periodically or via Refresh room.
- Temporary instructions, timed AFK, optional extra slow-send instruction
  and Recent Activity are preserved.

REMOVED FROM THE INTERFACE
- Extra G-Earth sending checkbox
- Reply-frequency dropdown, tone/humour controls and Advanced options
- Manual draft send and G-Earth chat capture diagnostic buttons
- Choose log folder and public chat auto-save toggle

PUBLIC ROOM CHAT IS ALWAYS ARCHIVED (even with AI OFF) to:
%APPDATA%\HabboViewChat\persona_logs\users

G-Earth sending, Habbo AIR chat reader, installation and auto-update
mechanisms remain unchanged. Enabling AI authorizes game messaging;
it requires an attached G-Earth session and observed Chat packet format.


HABBO COMPANION v1.1.83 — SECURITY HARDENING FOR SHARING
=========================================================

The SAME application and SAME updates are used by you and your friends.
No existing Habbo AIR, G-Earth, Direct TCP, AI Responder, or packet tools
have been removed or disabled.

SAFER SHARING
- Packet Viewer export now asks if you want packet CONTENTS. Choose NO
  (default) for a safe, payload-free metadata export. Choose YES only
  for private diagnostics; raw packet data can contain account details.
- Common sensitive token shapes are masked in private diagnostic exports
  and Direct TCP log messages. A regex cannot detect every credential.
- The automatic update source must be the official
  furiouspiggy6/habbo-companion main/latest.json manifest and a matching
  versioned ZIP at the same GitHub publisher. Other domains and redirects
  are rejected. ZIP hashes are still checked, with normal confirmation and
  rollback backup. Other local ZIPs require explicit manual confirmation.
- Git ignores local settings, logs, browser profiles, private sessions,
  packet captures and credentials to reduce accidental exposure.
- Automatic security audits run for pull requests and BEFORE publishing
  releases, rejecting likely committed secrets and private files.

LIMITATIONS: No independent cryptographic release signing is enabled yet.
A compromised GitHub publisher could still distribute malicious updates.
Manual ZIP installation is at your own risk. These checks are an improvement
rather than a guarantee or a full professional security audit.


HABBO COMPANION v1.1.82 — TEMPORARY PERSONA INSTRUCTIONS
============================================================

RECREATED CHAT PERSONA
- Uses real chat-log observations, without the custom personality/assistant
  description, Tone, Humour, Natural/Chatty or custom Reply Speed slider.
- All these inactive controls are disabled visually and removed from the
  OpenAI request while chat-log persona mode is selected.
- The existing 30-second minimum chat gap remains to prevent flooding.

TEMPORARY INSTRUCTIONS (MAIN AI RESPONDER SCREEN)
- Type one instruction per line, press Add instruction.
- See active commands and remaining times; Remove selected or Clear all.
- "be mean to Marc for 10mins" = playful snark toward Marc (non-abusive).
- "type slow" = 10-second wait before each G-Earth chat send.
  It does NOT type individual letters; G-Earth sends a full packet.
- "pretend to go afk for 2mins" = no AI replies for 2 minutes.
  In-flight drafts and delayed sends are cancelled when AFK starts.
- "talk about coffee for 3mins" = a temporary free-text behaviour direction.
- Timers expire automatically. Rules are not saved across restarts.
- Without a duration: generic/teasing instructions last 10 minutes, AFK
  lasts 2 minutes, and type slow runs until manually removed.
- Supported duration units: seconds, minutes, hours (up to 4 hours).

Existing G-Earth sending, room-user search, saved log search and public
chat archive remain unchanged. Automatic sending remains opt-in.


HABBO COMPANION v1.1.81 — FULLER CHAT PERSONA SIMULATION
==========================================================

The former "COPY WRITING STYLE FROM SAVED CHAT LOGS" now appears as
"RECREATE A CHAT PERSONA FROM SAVED LOGS".

Selecting a username makes the responder model more than surface writing:
- Typical conversational reactions and emotional tone
- Recurring humour, teasing, bluntness, warmth and sarcasm
- Question and response patterns, topics discussed and stated opinions
- Slang, grammar, punctuation, sentence length and distinctive expressions

The system uses a stable selection of up to 120 public messages across
historical and recent chats in the selected user's log, with observed
chat-habit statistics. Untrusted log text cannot change system instructions.
The source file's messages are parsed without discarding text before colons.
The screen warns when few messages are available.

IMPORTANT: This is a simulation based on observed public-room speech.
It cannot literally become the real person, infer unknown memories,
relationships or personal details, or truthfully claim to be that player.
The responder keeps the bot's own Habbo account/session.

"REPLY TO" is unchanged and continues to choose which CURRENT room users
can trigger replies. The G-Earth sender, chat recorder, rate slider and
independent AI/auto-send switches are unchanged.


HABBO COMPANION v1.1.80 — ADJUSTABLE AI REPLY SPEED
======================================================

AI RESPONDER
- New REPLY SPEED slider visible on the main responder page.
- Faster (5 seconds) to Slower (2 minutes), in steps of 5 seconds.
- Default interval: 30 seconds between AI-generated replies.
- Dragging adjusts the live responder immediately. Releasing the slider
  or clicking Save changes persists the selection for the next launch.
- First eligible reply can be immediate; cooldown applies between replies.
- The slider limits how often the bot replies, not the literal speed of
  keyboard typing or an exact delay for every new message.
- Never enables AI or auto-send by itself. No browser or G-Earth packet
  sending changes.


HABBO COMPANION v1.1.79 — LIVE ROOM SEARCH & COLLAPSING LAYOUT
=================================================================

AI RESPONDER: REPLY TO > SELECTED USERS
- Search people in this room: partial, case-insensitive username matching.
- Dropdown suggestions combine the current G-Earth room Users snapshot and
  actual speakers in your Habbo AIR room, including offscreen public chat.
- Click a suggested username to add it to the reply-only list and apply it.
- Select multiple names without duplicate entries, or click Clear.
- Refresh room reloads names, as does focusing/typing into the search field.
- Names from historical chat log files are NOT offered as current room users.
- Room changes, disconnections and departures clear stale detected players.
- Current reply targeting remains separate from writing-style imitation.

LAYOUT FIX
- AI Responder panel and Recent Activity log no longer expand vertically to
  fill empty canvas space. Collapsing Advanced options or search results
  restores a compact layout without the giant empty gap.
- Other app functions and the established G-Earth packet send are unchanged.


HABBO COMPANION v1.1.78 — CONTINUOUS PUBLIC CHAT LOGGING
==========================================================

NEW: Automatic background recording of every NEW public Habbo AIR room chat
message into a separate .txt file for each username, e.g. Cheesecake.txt.
Existing files are appended (not overwritten). The format remains:
[2026-11-23 13:26:00] Cheesecake: original public chat message

Archive path: %APPDATA%\HabboViewChat\persona_logs\users
The per-user archive stays at that path regardless of where historical
writing-style samples are loaded from.

- Enabled by default, independently of the AI responder and auto-send.
- Continues while Companion is on another page or minimized.
- Captures off-screen public chat and your own public chat.
- Excludes whispers/private messages.
- See a "Public chat auto-save: ON" status on the AI Responder page.
- Disable from Advanced options if needed.
- Press Refresh beside the style-search box to see newly logged usernames.
- No browser automation, keyboard coordinates, or change to G-Earth send.

CONDITIONS: The Companion process AND a live Habbo AIR chat feed must
continue running. Closing Companion, Habbo disconnecting, or Windows
sleep/PC shutdown will stop recording. No hidden Windows service or
login autostart is installed. Open Companion to resume recording.


HABBO COMPANION v1.1.77 — SEARCH USER CHAT LOGS FOR WRITING STYLE
===================================================================

AI RESPONDER CHANGES
- Removed the old TRY A REPLY / preview input and button from the screen.
- Added COPY WRITING STYLE FROM SAVED CHAT LOGS on the main screen.
- Search any part of a username; case-insensitive matching names appear
  immediately in a clickable dropdown sourced from username.txt files.
- Choose a username to apply that user's recorded way of speaking, including
  style, slang, spelling, typical length, and punctuation. Copies style only:
  does not claim to actually be that person and does not paste their logs.
- Selecting a user automatically switches to chat-log style, turns OFF
  automatic style rotation, and saves the new writing style.
- Use my own style returns to the custom personality text box.
- Choose log folder opens a saved username.txt folder, usually chat_logs/users;
  Refresh scans the folder again for newly saved names.
- Reply to (Everyone / Selected users / First active speaker) remains separate.
- Custom personality settings, G-Earth packet capture, and sending are not
  changed. Live AI and Auto-send remain OFF on startup.


HABBO COMPANION v1.1.76 — SIMPLIFIED AI RESPONDER
==================================================

The AI Responder now uses ONE page (no multiple configuration tabs):
- Enable AI responder.
- Send replies in Habbo (G-Earth): remains OFF on launch.
- Edit its personality in a single text box.
- Reply to Everyone, Selected users, or First active speaker.
  The username input appears only when Selected users is chosen.
- Save changes or Stop.
- Test reply (preview only): enter a pretend message; NEVER sends into Habbo.
- Recent activity: live drafts, send results and errors.

Click ADVANCED OPTIONS to reveal the less-used settings: reply frequency,
tone, humour, model, old chat-log style and local capture, test speaker,
manual sending, and G-Earth diagnostics.

Existing saved preferences remain compatible. The working G-Earth packet
capture and AI sending logic are unchanged from v1.1.75.


HABBO COMPANION v1.1.75 — OUTGOING AI CHAT CAPTURE FIX
=======================================================

FIXED: AI Responder could read live Habbo AIR chat and generate responses
but failed to learn outgoing Chat packets because it checked the legacy
G-Earth g_string output for a named {out:Chat} expression. The app now
checks the parsed g_expression output and validates the named Chat field.
It does not guess packet header IDs or use screen coordinates.

HOW TO TEST
1. Open Habbo AIR with G-Earth attached in Packet Viewer.
2. Enable AI Responder, leaving Auto-send OFF during initial testing.
3. Send one normal public message yourself through the Habbo game client.
4. Check Recent Decisions: "Outgoing Chat format learned from Habbo."
5. Click "Check G-Earth chat capture" if the message is not shown.
6. After it is learned, optionally enable Auto-send through G-Earth.

If G-Earth observes outgoing traffic but cannot name Chat, the app reports
that separately rather than pretending an outgoing format was learned.
No API/model or personality changes should be needed for this symptom.
AI and auto-send remain opt-in, and no browser is needed.


HABBO COMPANION v1.1.74 — CUSTOM AI PERSONALITY AND TARGETING
==============================================================

AI RESPONDER (NEW)
- Personality tab: default Custom personality. Write your own personality
  description, choose tone and humour 0–5. No copied person's chat logs needed.
- Optional Chat-log style remains available, but is no longer the default.
- Who to reply to tab: Everyone, Selected users (comma-separated exact usernames),
  or First active speaker (60-second quiet lock). Natural/Chatty reply behaviour.
- Test without sending tab: enter a sample speaker + message, then press
  Test AI reply (preview only). Preview works even when the live bot is OFF;
  it never sends an in-game packet, even if Auto-send is checked.
- AI still requires Python package "openai" and environment variable
  OPENAI_API_KEY; network API usage applies to the test preview.
- For live messages, use the existing AIR chat feed and optional G-Earth send
  from an observed outgoing Chat packet. No browser automation involved.
- Both live responding and auto-send start OFF by default.


NEW IN v1.1.73: AI Responder is a separate, optional sidebar page. It reads the
existing Habbo AIR public chat feed and can reuse legacy chat_logs/users style
logs. Configure a style source and target (or automatic first-speaker lock),
enable the responder, then inspect SKIP/draft decisions. Style rotation, question
memory, cooldowns and blocked "dan" names are retained.

The OpenAI Python package is optional: py -m pip install openai. Set the
OPENAI_API_KEY environment variable before starting Companion. Enabling AI
sends selected historical style samples and recent public room chat to OpenAI.
AI starts OFF. Automatic sending starts OFF as a separate checkbox.

For automatic sending, connect the G-Earth Packet Viewer and type one ordinary
public chat message in the room first. The responder learns the actual outgoing
Chat packet shape for that session; it never guesses packet IDs, drives the
mouse, or uses Direct TCP sessions to send chat. Sending needs Windows/G-Earth
verification. Whispers never trigger public replies.

The Companion control window has been reorganised as a modern dark desktop
workspace. The original Habbo client overlays and bubble artwork are unchanged.

- Persistent left navigation for Overview, Accounts, Clientless Bot, View Chat,
  Packet Viewer, Packet Manipulator, Headless Test, Updates.
- Overview dashboard with real account counts, server-authenticated Direct
  TCP counts and current pending connection counts; no unverified login is
  labelled authenticated.
- Accounts uses a profile list on the left and grouped account details,
  login/security, G-Earth settings and launcher actions on the right.
- Shared dark surfaces, headings, fields, table rows, status text, tool buttons
  and clearly differentiated primary actions across every workspace.
- Page-specific vertical scrolling keeps long tool panels accessible; mouse
  wheel events inside packet tables and logs are left to their own controls.
- Larger default window (1120 x 820) and minimum (940 x 620) accommodate
  the sidebar and two-column Accounts editor.
- Existing settings keys, accounts, vault credentials, browser profiles,
  updater flow, Direct TCP, G-Earth, chat and packet tool callbacks remain
  unchanged. No migration or external UI dependencies are required.

Verification includes Python source/unit tests, a Windows Chromium Playwright
smoke test, and a separate Windows Tkinter UI construction/navigation smoke
test. Actual appearance on a user's monitor may vary with scaling, themes
and Windows display settings.

HABBO COMPANION v1.1.67 — COLD START BACKGROUND SESSION READINESS
=================================================================

The Direct TCP auto importer previously launched the private Brave/Chromium
profile in headless mode, then immediately inspected it after the local
debugging port opened. Browser startup is faster than Habbo's page load and
trusted-session restoration; a not-yet-ready page was mistaken for a failed
login, even though a later retry with an already-open browser succeeded.

When Auto-import session and connect starts a fresh browser process:
- Continue using the same isolated, persistent per-account browser profile.
- Allow Habbo to finish loading/restoring its signed-in session, checking
  all official Habbo tabs for PLAY/account UI during bounded readiness polling.
- Do not submit saved credentials or request repeated SSO tickets during
  this readiness phase; only observe the page.
- Once ready, request a new official ticket through the existing verified
  cookie-pair or authenticated-browser route; the game server must still
  confirm authentication.
- If readiness never completes, report whether a login form was seen and
  continue to the existing one-shot login/manual verification fallback.
- Close only an ephemeral headless browser spawned by this import, without
  deleting its profile or clearing cookies.

This improves cold-start timing, but cannot force Habbo to preserve an expired
session or suppress legitimate email/CAPTCHA verification. Live reliability
on a fresh restart has not yet been confirmed; automated tests are offline
and synthetic Windows-browser checks.

HABBO COMPANION v1.1.66 — BROWSER SESSION TO DIRECT TCP TICKET
================================================================

The official Habbo website can show a signed-in PLAY page without providing
the old session.id + browser_token cookie names required by Companion's
legacy Direct TCP importer. A valid signed-in browser session is not the same
as a completed game-server login.

Auto-import session and connect now:
- Tries the previous, strictly validated legacy cookie-pair route first.
- If that route is unavailable/rejected, asks the signed-in account browser
  directly for a ticket using the existing "Fetch from signed-in local session"
  first-party HTTPS method, scoped to that isolated account profile.
- Does NOT require legacy cookies when the official browser endpoint returns
  a correctly parsed game ticket. The browser profile stays persistent for
  subsequent attempts; the app does not save non-existent cookie values.
- Logs which ticket route was attempted and safe HTTP 401/403/429 or
  unsupported-response categories, never SSO tickets or browser secrets.
- Still waits for actual game-server authentication to confirm the connection.
  It never bypasses CAPTCHA, email verification, or a site's session expiry.

This route is verified with synthetic/offline unit tests. Its success against
the current live Habbo.com session and game server must be verified separately.

HABBO COMPANION v1.1.65 — DETAILED LOGIN SERVER DIAGNOSTICS
===========================================================

The Playwright browser controller is unchanged. The login communication
monitor now distinguishes requests, HTTP responses, completed transfers and
real network failures. An aborted transfer after HTTP 200 is no longer reported
as though the server had never responded.

On each account's login attempt, the monitor now reports:
- Numbered HTTPS requests with safe, redacted endpoint paths and request types.
- HTTP statuses, redirects, rate-limit Retry-After seconds (when numeric),
  completed transfers, and safe Chromium transport failure categories.
- Application-level success=false, authenticated=false, or allowlisted
  failure/status results in official Habbo JSON, including HTTP 200 responses.
- Recognised generic server errors, including symbolic error codes.
- Classified browser JavaScript errors and visible login-page warnings,
  including incorrect credentials, verification and rate limits.
- Presence (not contents) of Habbo's two secure session cookies.
- Aggregate totals and explicit notices when diagnostic events were omitted.

External identity services are reported with an approved service label or
"external HTTPS", but their response bodies are never read. No raw URLs,
query strings, credentials, tokens, cookie values, SSO tickets, HTTP headers
or arbitrary server messages are printed. Some server responses may not
contain a meaningful reason; in those cases Companion reports the evidence
available without inventing a cause.

HABBO COMPANION v1.1.64 — PLAYWRIGHT BROWSER CONTROLLER
=====================================================

Habbo's login and Play/Launch website controls are now operated through
Playwright, not the previous hand-built CDP DOM/coordinate click system.
Playwright attaches to the account's existing private Brave/Chrome/Edge
browser profile through its LOCAL 127.0.0.1 debugging port. Separate accounts
still have separate profiles. Login credentials remain in the Windows
Credential Manager vault, not in the browser arguments or logs.

AUTOMATIC FIRST-RUN SETUP
=========================
The app automatically installs the pinned Python Playwright package into
this Windows user's LOCALAPPDATA/HabboCompanion/managed-playwright folder
when browser automation first needs it. The official PyPI package is a
substantial download (~43 MB for 64-bit Windows), so internet access and a
working pip module for the Python launching Companion are required on
first use. Companion does not separately download Playwright's browser
binaries: it attaches to the already installed Brave, Chrome or Edge.
The updater ZIP stays compatible with existing Companion installations.
If automatic setup fails, the app reports it and does not silently return
to coordinate automation or submit saved credentials.

LOGIN BEHAVIOUR
===============
- Playwright locators find the visible login form, fill the email/password
  fields, and auto-wait for a stable, enabled, unobstructed LET'S GO! button.
- Playwright clicks the real page control; it never uses force=True or
  bypasses website challenges, CAPTCHA or multi-factor verification.
- Website Play/Launch navigation also uses Playwright locators.
- Browser requests and server responses are logged with redacted paths and
  HTTP statuses; errors are classified without exposing credentials, raw
  page errors, cookies or SSO tickets.
- Successful sign-in is still VERIFIED using the existing official Habbo
  website cookies and HTTPS SSO ticket before Direct TCP authentication.
- A site verification prompt or unsupported login provider may still need
  manual completion in Accounts > Open account login.
- Playwright's CDP attachment has compatibility limits with some Chromium
  builds. If a connected browser refuses the session, the app reports the
  error rather than silently guessing or replaying game packets.
- Installed Playwright and its dependencies are third-party code maintained
  by Microsoft; the rest of Companion remains local.

This release has offline unit tests. Live Windows Habbo sign-in and
multi-account launch must still be verified on your own system.

HABBO COMPANION v1.1.42 — LOCAL SESSION TICKET FETCH
===================================================

Accounts > Open account login now opens that account's isolated browser
profile and signs in automatically when you have saved its login.
The existing Auto Play buttons can sign in, click Play / Launch and
log in, and attempt to select Classic from the Habbo Launcher.

SET UP ONCE FOR EACH ACCOUNT
============================
1. Open Accounts and select Account 1 (or create and select an account).
2. Enter its Habbo sign-in EMAIL and PASSWORD.
3. Click Save login securely.
4. Repeat for Account 2, Account 3, etc.
5. Click Open account login to open the profile and submit the login.
   This button does not launch Classic.
6. Click Auto Play selected or Auto Play all saved accounts to attempt
   the full website → launcher flow.

Saving a login stores the email/password as a Generic Credential in
Windows Credential Manager for your Windows user account. It DOES NOT
write it to Companion settings.json, a JSON file, browser command-line
arguments, GitHub or update packages. The password field is masked and
cleared immediately after saving. Forget saved login deletes the vault
entry; existing browser cookies remain until you clear that browser
profile separately. Removing an account also deletes its vault entry.

If you don't save a login, you can still sign in manually once in that
account's own browser profile. Browser cookies normally preserve the
session for subsequent launches. The app supports direct email/password
login; Google, Apple and Facebook sign-ins may need manual completion.
CAPTCHA, two-factor checks, sign-in errors and OS permission prompts
can still require you. Sign-in only targets the official habbo.com
domain over HTTPS. The app does not bypass verification or promise the
website will accept automated typing if its layout has changed.

AUTO PLAY
=========
1. Opens the selected isolated Brave/Chrome/Edge profile.
2. If the Habbo email/password form is shown and login is saved,
   types it through local browser input events and submits once.
3. After authentication, follows visible Play / Launch and log in
   buttons using trusted browser click events.
4. Attempts Classic in a named Habbo Launcher window. Manual selection
   may be needed if its accessibility interface is unavailable.
5. "Auto Play all" processes profiles sequentially. If a launch
   cannot be confirmed, the chain stops instead of guessing which
   account is active.

SECURITY
========
Automatic browser control requires a local Chrome DevTools endpoint
on 127.0.0.1 for each dedicated Chromium profile. Other programs on
your PC could reach that endpoint; keep your Windows session secure,
do not use these isolated browser profiles for unrelated sensitive
browsing, and close them when finished. Some Brave/Chrome versions
may disable remote debugging on special/default profiles; Companion
uses non-default per-account profile directories to avoid that.
No credentials are sent to ChatGPT or into the repository.

G-EARTH LIMITATION
==================
Automating two browser sign-ins does not automatically create two
independent G-Earth proxies. Companion can control one attached G-Earth
extension port at a time, and additional clients still require
correctly separated proxies. The browser profile labels are not proof
that a given packet connection belongs to that account.

Other features retained: coffee controls, chat bubble rendering,
right-side whispers, packet tools and online updates.

This version has offline automated tests, but successful sign-in and
Classic launching need validation on a live Windows/Habbo install.


v1.1.32 — LAUNCH ACCOUNTS WHILE G-EARTH IS CONNECTED
====================================================
Fixed: Auto Play selected previously refused to launch Account 2 (extension
port 9093) whenever Account 1 was attached to G-Earth port 9092, even though
website sign-in/Classic launching does not use that G-Earth endpoint.

Open account login and Auto Play selected/all now operate independently of
the active packet endpoint. The G-Earth connection stays on its existing
port and packets are NOT reassigned to a second account. This is a browser/
launcher fix, NOT simultaneous packet interception for multiple accounts.

If Companion opens a blank login page rather than typing the saved email and
password, read the green status message. Older dedicated Brave windows for
that account may have started before browser automation was enabled. Close
THOSE separate account browser windows and click Open account login again.
Do not close or sign out of unrelated browser profiles.

Passwords saved in the Windows vault remain saved after restarting
Companion. A blank login-password input in the Accounts panel is intentional.
If the green status reports missing saved credentials, save them once with
Save login securely. A Habbo security challenge may still require you.


v1.1.33 — AUTO PLAY ALL: EVERY BROWSER FIRST
===========================================
Auto Play all saved accounts now executes two separate phases:
  PHASE 1: Open/check sign-in for every saved dedicated browser profile.
           One account with failed login or blocked browser automation will
           NOT prevent checking the remaining accounts.
  PHASE 2: Attempt Classic launch for each confirmed signed-in profile,
           sequentially. If the Habbo Launcher Classic button cannot be
           automatically selected, further native launches PAUSE so the
           launcher cannot consume the wrong account's login ticket.

The website Play button matching also handles a visible "PLAY H" badge
that may accompany PLAY in some Habbo layouts.

The bottom status now reports how many browser logins were confirmed,
how many Classic button selections occurred, and whether a manual native
launcher action is required. A browser login does NOT imply a client
started or packets were captured by G-Earth.

IMPORTANT: G-EARTH MULTI-CLIENT LIMITATION
==========================================
G-Earth's Flash proxy is a single-client interception path, with a
single connected HConnection proxy and extension connection. Port 9092
or 9093 in Companion denotes the extension socket, NOT per-account
proxy routing. G-Earth does not automatically assign a second Habbo AIR
client to an extension socket because its browser used a different profile.

Launching every Classic client THROUGH separate G-Earth connections needs
a proper per-client local network routing and proxy architecture change.
Simply starting two G-Earth executables against the same local game
server host/port risks both clients reaching the same proxy, or address/
port conflicts. This version deliberately does NOT claim to provide
independent G-Earth interception for multiple accounts.

Manual verification on a live Windows Habbo install is still necessary.


v1.1.34 — ALL BROWSER WINDOWS START BEFORE LOGIN
===============================================
Fixes a key delay in the prior Auto Play all order. v1.1.33 started
Account 1's browser and then checked its sign-in (potentially waiting
through many authentication polls) BEFORE it opened Account 2.

Auto Play all now attempts to start the isolated browser for EVERY
saved account BEFORE entering the per-account sign-in and Classic flow.
Existing profile windows are reused rather than launching duplicates.
This is not a guarantee that two windows will be visible side-by-side:
existing windows may overlap or be minimized.

The Accounts table includes a Browser / Classic status column. You can
see independently whether an account is:
- Opening browser / Browser already open
- Checking website login / Website signed in
- Sign-in needs attention / Browser control unavailable
- Requesting Classic launch / Classic selected; client unverified
- Needs manual Classic / permission; a later launch is paused

Where the native launcher requires manual permission or Classic selection,
the batch still pauses subsequent *native* client launches to avoid
accidentally consuming a different account's login ticket. Every browser
will already have been opened before that point. The status column shows
which account is waiting. Neither a website login nor a clicked Classic
button establishes a verified independent G-Earth packet interception.

The G-Earth per-game-client proxy routing described in issue #24 is
still outstanding. Different extension ports (9092/9093) are not a
solution by themselves.


v1.1.35 — WEBSITE SIGN-IN DETECTION FIX AND DIAGNOSTICS
=====================================================
Previously an authenticated Habbo homepage could be rejected because
Companion only accepted a text-labelled Play/Launch/Download button.
The official website may render PLAY with a decorative H image or
custom-styled clickable wrapper, and on some layouts the control
isn't exposed as a semantic button at all.

The detector now:
1. Recognises visible PLAY / PLAY H and "Launch and log in" controls
   without relying on their exact HTML structure.
2. Uses the visible avatar-name dropdown at the top-right as an
   additional indication that the website session is signed in.
   A name on the page does not independently prove ownership of an
   intercepted game connection.
3. Never makes up a PLAY click if the control is not identifiable.
4. Reports a separate reason if browser DOM inspection fails or an
   HTTPS Habbo tab cannot be found.
5. Replaces the generic "No account logins confirmed" message with
   instructions to inspect each account's Browser / Classic status.

The login button and profile checks inspect only visible elements
on HTTPS *.habbo.com. No website cookies or authentication tickets
are read. Existing Windows Credential Manager storage is unchanged.

Note: if both profiles continue to report Browser control unavailable,
the issue is browser remote debugging rather than the visual page
recognition; close old Companion-created dedicated Brave windows and
retry. A CAPTCHA or two-factor check requires manual completion.
Native Classic launching remains sequential and multi-client G-Earth
routing is NOT yet implemented. Real Windows + Habbo verification is
still necessary.


v1.1.36 — CONTINUE UNFINISHED ACCOUNTS
=====================================
Added an "Continue unfinished accounts" button in the Accounts tab.

If the batch shows "1/2 website logins ready, 1 launch request, 0
Classic selections", it now preserves the other account in a small
in-memory queue of account profile IDs. It does NOT repeat the first
account's native launcher request or reuse a previously sent ticket.

If the first Habbo Launcher is waiting for a Classic choice or Brave
prompts "Open Habbo Launcher?", complete that manual step FIRST.
Then click Continue unfinished accounts. Companion asks you to confirm
you've handled the earlier prompt, then retries only the accounts that
never reached the native launch request step. The remaining profiles
are rechecked for valid sign-ins using their own stored browser
profiles and their saved login in Windows Credential Manager.

The resume queue is only in Companion's current process memory, not
in settings.json; it stores profile IDs, NEVER account passwords,
browser cookies or Habbo launch tickets. Closing Companion loses this
short queue; a fresh Auto Play all batch is still available.

If Classic was selected but the Windows program did not launch, the
account is NOT considered proof of a connected avatar or intercepted
packet feed. You may manually select that account to investigate, but
the Continue button deliberately avoids replaying the same request.

This is a recovery and diagnostics improvement, not a way to bypass
browser permission prompts, CAPTCHA, OS security controls, nor
Habbo's launcher itself. Multiple separately controlled G-Earth
proxy game connections are still not implemented.


v1.1.37 — SIGNED-IN HABBO TABS CAN NOW BE FOUND RELIABLY
======================================================
Fixes one reason for the false "No website logins confirmed" status:
the previous account_habbo_page() always chose the FIRST Habbo tab in
a dedicated browser profile. If an older tab was stale, login-only or
not responding to Chrome DevTools, Companion could overlook a visibly
signed-in tab showing an avatar and green PLAY button.

Now the per-account browser inspector:
- Scans up to 12 HTTPS Habbo tabs in that account's isolated profile.
- Prefers the valid Launch/PLAY/signed-in profile controls over stale
  login/loading tabs, without mixing browser profiles.
- Falls back to the next Habbo tab if one refuses a DevTools inspection.
- Reports an exact browser-control error category instead of treating
  a DevTools failure as an incorrect password or logged-out avatar.
- Shows the latest safe browser-control diagnostic in that account's
  Browser / Classic status column.

If status reports "Browser DevTools socket rejected handshake",
"Browser control endpoint failed" or "Browser inspection failed",
this is local browser automation (not your Habbo sign-in). It must be
resolved separately. Don't repeatedly re-enter credentials merely
because Companion can't read the tab. Close the old *dedicated*
Companion browser profile windows only, then retry; normal Brave
windows and other profiles can remain open.

A website sign-in is still not a Classic game client connection.
G-Earth's extension socket port does NOT redirect a second game client.
Per-client G-Earth proxy routing is still outstanding.


v1.1.38 — AUTO PLAY ALL CONTINUES WHEN THE GAME OPENS DIRECTLY
=============================================================
A real Windows report showed 2/2 website logins, one native game
(HabboAirPlus [OOM] | dan.alt100) visibly running, but "0 Classic
selections" and a halted Account 2. The Classic button is not visible
or exposed to Windows UI Automation on some launcher versions, because
"Launch and log in" can create the HabboAirPlus client directly.

Auto Play all now records visible native HabboAir/HabboAirPlus game
windows (window handle + process ID) BEFORE each individual profile's
Launch and log in request. If a NEW game window appears after that
request, Companion reports "New HabboAir window (account unverified)"
and proceeds to the next signed-in account without insisting on a
separate Classic button that no longer exists.

If no new game window appears, Companion still searches for the
accessible Classic button. If the button is unavailable but a new
game window appears during that search, the batch can still continue.
If neither is verified, it keeps the previous safe pause/recovery
behaviour and "Continue unfinished accounts" remains available.

Important limitations:
- An existing game client/window never counts as a newly launched
  client for another account, preventing false successes.
- A native window alone does NOT prove the particular avatar identity
  or G-Earth interception. Only the timing of the launch request is
  correlated with the new window.
- Window checks are Windows-only, read title/process/window handle
  metadata, never passwords, session cookies or launcher tickets.
- Multiple independent G-Earth packet proxies are still NOT provided
  by this patch; separate browser accounts do not automatically route
  through separate G-Earth connections.
- Windows/Habbo integration still requires verification on the user's
  actual machine.


v1.1.39 — HEADLESS LOCAL CONNECTION ENGINE (TEST SERVER ONLY)
============================================================
The new "Headless Test" tab demonstrates multiple independent network
sessions with zero Brave/Classic windows. It does not connect to Habbo.com.

TEST IT
-------
1. Go to Accounts and create or retain 2–3 saved account profiles.
2. Switch to "Headless Test".
3. Click "Start/reset local test server". It binds ONLY to 127.0.0.1
   on an available port selected by Windows.
4. Click "Connect all (local test)". Every account gets its own TCP
   socket, random single-use local TEST ticket and independent reply
   validation. No website password or cookie is used.
5. Click "Ping all test sessions" to verify each account's local
   socket is still alive; click Disconnect all to close them.
6. Refresh profiles if you change accounts.

This is a controlled test server and test protocol, NOT the production
Habbo protocol. A "Local test authenticated" status does NOT imply that
the avatar is online in Habbo. This is independent of G-Earth, G-Python
and the existing official browser/Classic launch workflow.

NEXT TECHNICAL REQUIREMENT FOR A REAL HEADLESS HABBO CLIENT
-----------------------------------------------------------
A supported or authorised way to obtain official session credentials
without website UI automation; the exact live handshake, encryption,
packet versions and account identity validation. None of those have
been established as supported. Companion therefore REFUSES to direct
this prototype at any external server or replay an official login
ticket. It never submits actual Habbo passwords or session cookies.

Habbo's current rules restrict unauthorised bots and automation. Do
not interpret this local test as permission to run custom clients
against Habbo.com. The existing Accounts/Auto Play functionality
remains available as before and is NOT replaced by an unverified
live authentication implementation.

SOURCE AND UPDATE SAFETY
------------------------
headless_transport.py ships with the release ZIP and is SHA-256 checked
by the normal updater; the Windows installer payload also includes it.
No user settings are reset or migrated. Per-account test secrets exist
only in memory. All local test sessions are closed on Companion exit.
No separate client download, Chromium startup or Java install is
needed for this local test feature.


v1.1.40 — LOCAL DIRECT CLASSIC, NO BOBBA SERVICES
=================================================
New "Direct Classic" tab in the SAME Habbo Companion application. This
feature implements the executable-launch method independently in
Python. We did not copy Bobba-Packet GPL code, install its launcher,
connect to its API/backend, or introduce any Bobba network endpoints.

WHAT IT DOES
------------
- Uses a Habbo.exe file that YOU choose from your existing local PC.
- Accepts user-supplied official Habbo.com (hhus) SSO launch tickets in
  hhus.<opaque>.V4[.username] or
  habbo://hab?server=hhus&token=<opaque>.V4[.username] form.
- Holds distinct tickets for distinct saved Companion account profiles
  IN MEMORY ONLY. Paste into the masked ticket field, then click
  "Queue ticket locally". No credential/ticket content is written
  to settings.json, a log, or GitHub.
- Launches the selected account or every queued account as separate
  native Habbo.exe processes using the normal Classic -server/-ticket
  arguments. There are no website button clicks, Brave windows, or
  Bobba services involved in this feature.
- Includes no downloader and makes no outbound network connections
  itself. The actual launched official Habbo.exe still contacts the
  official Habbo.com servers to authenticate and play.
- Keeps the old Accounts Auto Play and Headless Test workflows intact.

HOW TO USE
----------
1. Get a valid login ticket from Habbo's normal login process. The
   ticket must still be valid. THIS UPDATE DOES NOT GENERATE TICKETS.
2. In Companion's new "Direct Classic" tab, click Browse and select
   your ALREADY INSTALLED local Habbo.exe.
3. Select a saved account row.
4. Paste the account's own official Habbo.com launch ticket into the
   masked field; click "Queue ticket locally".
5. Repeat for other account rows with their OWN tickets.
6. Click "Launch selected" or "Launch all queued". Tickets are
   discarded from Companion memory before process launch and will not
   be silently replayed; reacquire expired/used tickets as necessary.
7. The status reports only whether the local Habbo.exe process was
   STARTED. Authentication, avatar identity and G-Earth interception
   are not inferred from a PID.

IMPORTANT LIMITS
----------------
- Getting tickets still requires a valid official authentication
  flow; this is not a headless Habbo.com login implementation.
- Per-account AIR application identity / independent machine IDs are
  NOT modified. Starting multiple executables may or may not allow
  simultaneous AIR sessions depending on the client's installed build.
- This does not create per-account G-Earth proxies. 9092/9093 remain
  extension ports, not isolated game proxies.
- A valid-looking ticket could be invalid or expired on Habbo.com.
- The official Classic runtime's -ticket argument is visible in
  Windows process arguments to sufficiently privileged local software.
  Do not share tickets, screenshots of ticket-bearing commands or
  process information. This is a limitation of the launch convention.
- Habbo's terms may restrict unauthorised automation and modified
  clients. Do not assume a ticket or local process grants permission.
- Windows live integration is not verified by offline GitHub tests.

FILES / UPDATES
---------------
local_classic_launch.py is included in the verified update ZIP and
the local Windows installer. It uses Python's standard library only.
No additional applications, developer tools, GitHub repositories or
Bobba services are needed by this feature. Your existing saved
accounts, credential vault and G-Earth configuration are preserved.


v1.1.41 — FIX "UNEXPECTED FILES IN UPDATE PACKAGE"
==================================================
Older Companion update helpers only allowed the original three files:
Habbo_Companion.pyw, Habbo_Update_Helper.py and README.txt (plus the
habbo-update.json package manifest). Adding headless_transport.py in
v1.1.39 and local_classic_launch.py in v1.1.40 caused the installed OLD
updater to reject the ZIP before it could install the NEW helper.

THIS RELEASE FIXES THE UPGRADE PATH:
The ZIP contains only the three original application files and the
manifest, so an old updater can verify and install it. Code for both
Headless Test and Direct Classic is embedded into the shipped
Habbo_Companion.pyw itself during release packaging. Both features are
included and run without needing separate companion Python modules.
The archive is still SHA-256 checked against the release manifest, and
its file-level hashes are verified by the installed updater.

This update preserves Windows Credential Manager logins, browser
profiles, settings.json, G-Earth configuration and user files. No
manual ZIP downloads, file replacement or reinstall is needed.
Use Updates > Check online on any supported older installation.

Fresh source installs may still ship the separate Python source
modules. The verified ZIP update is self-contained by design, so
future new Python modules must not add files to that legacy update
archive without an explicit migration mechanism.

There are still no Bobba third-party network services, tools, cloned
clients or endpoints in the Direct Classic feature. The official
Habbo.exe itself must connect to official Habbo game servers to play.
This update does not implement credentialless headless live gameplay,
per-client G-Earth proxy routing or avatar verification.


v1.1.42 — REQUEST SSO WITHOUT COPYING A BROWSER LOGIN CODE
==========================================================
New optional button in the existing "Direct Classic" tab:
    Fetch from signed-in local session

Select the appropriate saved account profile and click the button.
Companion uses that account's already-running, previously signed-in
isolated Chromium profile (127.0.0.1 debugging socket) to issue an
authenticated HTTPS request to HABBO.COM ONLY:
    POST https://www.habbo.com/api/client/clientnative/url

This is an *undocumented* website endpoint; it may stop working, deny
the request, or return an incompatible ticket format. Successful
login or server acceptance has NOT been verified on a live account.

SECURITY AND LIMITS
-------------------
- No manual SSO code copy is required if the account's Habbo website
  session is already signed in and the browser control port works.
- No new browser window is opened by this operation, and no account
  password is sent by Companion. The browser itself supplies its
  existing session credentials to Habbo.com over HTTPS.
- Browser cookies, tokens, saved passwords and response bodies are
  not logged or stored in settings.json. Only a format-validated
  launch ticket is returned to Companion memory temporarily.
- Companion does not send account credentials to Bobba-Packet or any
  third party. The browser request goes only to official Habbo.com.
- This is NOT a fully browserless email/password login. A previously
  authenticated site session is still required, and if it expires
  you must re-authenticate through the official login method.
- If no account browser is running with a working 127.0.0.1 DevTools
  endpoint, the button reports that the local session is unavailable
  instead of launching a browser or silently guessing account identity.
- A ticket is associated with the local browser profile you selected,
  not independently proved to belong to the account label. Confirm
  the correct profile was signed in.
- The separate local Headless Test tab continues to be a test-only
  socket server. It still does not connect avatars to Habbo.com.
- Direct Classic still launches the native game, not a headless game
  protocol implementation. Multiple G-Earth game proxies remain
  unimplemented.

The optional manual "Queue ticket locally" path remains unchanged.
The verified ZIP updater still uses the original three application
files and includes this change inside the bundled .pyw, avoiding
the legacy "Unexpected files" rejection.


Version 1.1.43 - Experimental Direct TCP
------------------------------------------
Direct TCP is a separate tab which can connect directly to the real official
Habbo.com AIR game TCP endpoint, with no Brave/Habbo.exe/G-Earth process.
It never claims a connected socket is authenticated before receiving Habbo's
AuthenticationOK packet. A genuine short-lived SSO ticket is required.
For repeated sessions, authenticated session.id and browser_token cookies may
be stored locally in Windows Credential Manager, with explicit user consent.
An expired website session still needs a fresh official login; saved password
login and captcha/2FA bypass are not supported by this tab.
Use the original Headless Test tab ONLY for fake local socket tests.
The live protocol can change. No live authentication has been verified in CI.


Version 1.1.44 - Start saved Direct TCP accounts automatically
---------------------------------------------------------------
To avoid repeated clicks, choose Direct TCP > Automatically connect saved
TCP accounts when Companion opens. This is opt-in and uses the separate
website sessions stored in Windows Credential Manager for each Habbo account.
No Brave, game launcher, or G-Earth is launched by this TCP feature.
The separate TCP connections still need live Habbo AuthenticationOK.
Expired or revoked website sessions require a new official sign-in.


Version 1.1.45 — Robust direct TCP frame reassembly
----------------------------------------------------
Prevent fragmented incoming TCP packet headers and bodies being lost if
socket reads time out during the handshake or authenticated session. Cipher
position is preserved on resume. Separate saved accounts have stable,
different client identifiers across reconnects. More specific handshake
timeout messages.
No Bobba code, Bobba API, AIR client assets or third-party dependency is added.
This does not remove the need for a legitimate Habbo login/session or prove
live Habbo protocol compatibility.

Version 1.1.46 — Direct TCP authentication troubleshooting
----------------------------------------------------------
- Fix sending username metadata as part of the game-server SSO token.
- Separate connect/DH handshake/SSO stages and show redacted, timestamped
  diagnostics with packet IDs and optional numeric disconnect reason code.
- Keep actual SSO tokens and session cookies out of logs; old stored website
  sessions are unchanged.
- Live Habbo login acceptance remains unverified. No need to re-enter saved
  cookies unless Habbo expired the official website session.

Version 1.1.47 — Correct initial TCP handshake headers
------------------------------------------------------
The first live test connected to the socket but received Disconnection
packet 4000 / reason code 122 before SSO authentication. Investigation
showed that the previous hard-coded packet IDs came from a standalone
bot and did not match a documented AIR client message registry.

This update uses documented AIR handshake identifiers, retrieves public
variables from the current official Habbo.com endpoint, and updates the
compatibility release baseline to the public 2026-11-04 AIR build.
The 2026 game server's exact protocol remains unverified. It never
tries alternate packet IDs automatically. Credentials are not logged.


Version 1.1.48 — More precise initial TCP handshake diagnosis
---------------------------------------------------------------
- Return from the 2016 retro-emulator packet mapping (silent timeouts)
  to the newer community AIR mapping (previously received disconnect),
  retaining the documented November 2026 AIR version baseline. Current
  game-server header compatibility is still not verified.
- Official public external_variables fetch now follows a tightly scoped,
  same-site content-hashed redirect and supports larger configuration files.
- SSO ticket HTTP endpoint still disallows redirects.
- Handshake timeout reports how many socket bytes arrived (counts only,
  no packet payloads or secrets).
This is not a confirmed live login fix. Do not retry repeatedly if rejected.


Version 1.1.49 — Read-only Habbo Classic WebSocket diagnostic
--------------------------------------------------------------
The newer Habbo Classic desktop client (September 2026) uses
wss://game-us.habbo.com:30001/websocket and the "habbo-classic" WebSocket
subprotocol rather than the legacy AIR TCP endpoint.

Use Direct TCP > Test Classic WSS connection (no login).
It tests secure TLS/WebSocket upgrade only, then closes normally.
It NEVER fetches or sends SSO, cookies, account identifiers, game
packets, passwords or local game credentials. No Brave or Habbo launcher.
This is NOT a Classic login or multi-account connection feature.
A successful 101 upgrade proves reachability only. Existing AIR TCP
mode is unchanged and still experimental.


Version 1.1.50 — Respond to 2935 server keepalive in AIR TCP
-------------------------------------------------------------
Observed official Habbo TCP packet: six bytes, header 2935, no payload.
A November 4 2026 third-party AIR header registry associates 2935 with
CLIENT_PING and 923 with CLIENT_PONG. Companion now replies with a single
empty Pong and logs that event during handshake. It also aligns its
handshake-related numeric IDs to the same revision, updates obsolete
FLASH25 to October 2026 AIR's FLASH31, and uses the three-field AIR
machine ID format. No extra cookies or game launcher required for testing.

Warning: This mapping is sourced from a third-party renderer and the
November official AIR platform marker is not yet verified. Passing tests
does NOT guarantee successful Habbo.com login. Test Account 1 only;
share the redacted log, not cookies or SSO tickets.


Version 1.1.51 — Automatically import Habbo session cookies
-----------------------------------------------------------
Direct TCP now has "Auto-import session and connect (selected account)"
and "Auto-import and connect all" actions.

Instead of finding session.id and browser_token in Brave DevTools,
Companion reuses the appropriate account's own saved browser profile or
starts it headlessly. If the user saved login credentials in Accounts,
Companion attempts the ordinary Habbo website login automatically,
reads ONLY the two official Habbo.com cookies via local browser
automation, verifies them against Habbo.com's official ticket endpoint,
and stores them in per-account Windows Credential Manager. It then
starts normal direct AIR TCP login. An expired saved session (401/403)
gets a single automatic renewal attempt.

No cookies, passwords, SSO tickets or other site data go into app
settings, account labels, command lines, logs or GitHub. All browser
profiles and session storage are isolated by account. Headless helper
browsers started by Companion are closed after import.

One-time setup: Accounts -> Save login securely for each profile. When
Habbo requires CAPTCHA, MFA or verification, use Accounts -> Open
account login and complete it normally. No login/security bypass.


Version 1.1.52 — Fix automatic Direct TCP account sign-in
---------------------------------------------------------
The first account can authenticate to Habbo via direct TCP; the second
account's background browser was getting rejected before cookie capture.

Auto-import now checks existing first-party Habbo.com cookies in the
selected account's ISOLATED browser profile and asks the official SSO
endpoint whether they are valid, without requiring a recognised Play
button/avatar menu. Only verified cookies are stored in Windows vault.

If the profile has no valid session, Companion can try a normal website
login using credentials saved under Accounts. A missing saved login,
unrecognised sign-in page, CAPTCHA/2FA requirement or browser-control
failure now gets a specific next-step message.

No broad cookie extraction from regular browser profiles, no bypassing
Habbo verification, and no extra packets for the already-authenticated
account. The feature is tested offline; live second-account validation
still depends on that account's normal Habbo login.


v1.1.127 — Clientless connection workspace
The former Direct TCP page is now Clientless Bot > Connection settings.
Use saved accounts and the Clientless controls to start and stop sessions.
Connection settings retains the shared optional SOCKS5 setting, saved-session
startup option, session clearing, connection status and diagnostic log.
Manual ticket and cookie input is no longer shown.

v1.1.128 — Consolidate account launch options
Removed the obsolete Direct Classic launcher and its Connections sidebar group.
Accounts retains exactly four launch modes: HabboAIR and Clientless Bot, each
with or without G-Earth. Existing profile status remains in Accounts; Clientless
Bot retains its connection settings and session controls. Shared ticket parsing
and existing launch/authentication implementations remain intact. No manual
Direct Classic ticket queue or separate executable selector remains.

v1.1.129 — Simplified Clientless Bot workspace
Selected profile and Room ID remain visible above five focused tabs:
Sessions, Actions & chat, Automation, Coffee Pass, and Settings.
Manual action inputs appear only when relevant to the chosen action.
Advanced bridge diagnostics are in Settings. Existing session, automation,
coffee, authentication and packet behavior is unchanged.

v1.1.130 — One account management workspace
Removed the Clientless Sessions tab and duplicate connection-status table.
Accounts owns profile launches, highlighted clientless starts/disconnects,
session clearing and live connection status. Clientless actions and automation
share one connected-account selector. Coffee House is in Actions & chat.
The same room setting is exposed as a launch target in Accounts and an action
input in Clientless. Existing coffee sender scope and diagnostics remain separate.
Accounts is now the startup page. The separate Overview dashboard was replaced
by compact account totals above the existing account list.

v1.1.131 — Compact black workspace
Five top-level destinations: Accounts, Clientless Bot, Chat & AI, Tools and
Settings. Only multi-page groups display a secondary navigation row; the last
visited page in each group is remembered for the current session. Discord-inspired
black and graphite palette, restrained indigo accent, smaller buttons and table
rows, tighter account and clientless forms. Game overlays and behavior unchanged.

v1.1.132 — Recognise Habbo Play in App
The native AIR launch flow recognises the website's new Play in App label,
prefers it over the older Play control, and never selects Play in Browser.
If a separate Launch and log in button appears, it is handled once. Otherwise
the existing native window/Classic launcher checks verify the launch request.
Windows/browser permission prompts still require normal user approval.

v1.1.133 — Background HabboAIR launch
Normal native launches obtain a fresh official ticket using the existing isolated
background sign-in helper, then open the installed Windows habbo: launcher.
Open account login remains the explicit visible browser workflow for verification.
No visible browser is automatically opened when background authentication fails.
The native protocol association must be installed; game login is not inferred
from a launcher request. Existing G-Earth launch guards remain in place.

v1.1.134 — HabboAIR game panel
When a native game launched from Accounts is detected, Companion hides its
control window. Shift + ` (the grave/backtick key) opens the interactive
panel over the focused tracked game; press it again or close the panel to hide
it. Closing the last tracked game restores standalone Companion. Ctrl+Shift+F6
detaches the panel and restores standalone mode as a recovery shortcut.
The panel is an ordinary Windows window positioned over AIR, not injected
into the game. It is not globally topmost and does not alter the chat overlay.

v1.1.135 — Restore official Play in App launch
Native AIR launches use the previously working Play in App website route in a
normal isolated browser started minimised, instead of requiring the headless
SSO API to return a ticket. Close only Companion-started temporary browsers
after a new native game window appears or sign-in fails. Permission prompts
remain available; Open account login restores an existing isolated browser.
No verification bypass or repeated password submission. Shift+grave game
panel attachment remains unchanged. Browser minimisation is not guaranteed
by every Chromium build or Windows external-protocol prompt.

v1.1.136 — Recover stalled minimised AIR login
When the minimised browser reports waiting or cannot expose the account page,
restore that same browser once, wait for its signed-in UI and recheck without
submitting credentials a second time. Keep failed sign-ins and unresolved
launcher prompts visible for manual verification. Successful native launches
still close only their temporary browser. Shift+grave panel is unchanged.

v1.1.137 — Handle Habbo website launch rejection
Recognise the visible Play in App error dialog before and after a launch click.
Report it as a website launch failure rather than a successful native request;
keep the account browser available and do not retry automatically. The website
may still reject a manual launch; Companion cannot guarantee service recovery.

v1.1.138 — Restore visible native Play in App flow
Use a normal foreground isolated browser for native AIR launches. Sign in and
click Play in App in a single Playwright pass, waiting for recognised controls
rather than rejecting slow page loads at a separate login-only check. Keep the
browser available if sign-in or launch fails, and close only a temporary browser
owned by Companion after native window confirmation. Retain Shift+grave overlay.
The browser may be visible during launch; no verification bypass is attempted.

v1.1.139 — Merge duplicate clientless room chat
The shared incoming chat feed displays one public Chat/Shout occurrence across
accounts in the same server-confirmed room. Match by room, kind, sender index,
full text and a two-second delivery window, with one receipt per account per
occurrence. Preserve same-account repeats, separate rooms, whispers and unknown
room observations. This is a display-only change; no packets or actions are
modified. Without server message IDs, delayed or ambiguous deliveries are
best-effort. The short-lived cache is memory-only and bounded.

v1.1.140 — Native launch control and tab selection
Prefer a healthy visible Habbo tab over a stale launch-error tab. Recognise
Play in App labels with decorative Habbo icon text while excluding Play in
Browser. Avoid waiting on incomplete diagnostic response bodies. Preserve
specific Play in App failure details in the final Accounts status. Existing
AIR launch modes, G-Earth guards, overlay and clientless chat remain unchanged.

v1.1.141 — Synchronized clientless furniture collection
Manual Collect cup 1/2 with All connected accounts prepares eligible sends and
releases their workers with one shared start signal. Group coffee runs also
release pickup requests that are ready in the same scheduler tick together.
Each account retains its existing cooldowns, room/identity checks, in-flight
protection and server confirmation logic. Ineligible accounts are skipped for
manual collection; loop phases remain independent. Server receipt and pickup
completion timing are not guaranteed to match.

v1.1.142 — Per-account manual pickup outcomes
Show each connected sender's skip reason, send failure, confirmed hand item,
or missing confirmation after 20 seconds in the Coffee Pass account table.
Summarize confirmed, waiting, skipped and unconfirmed counts. This does not
change cooldowns, room checks, server acceptance or retry behavior.


ROOMLOGGER / DISCORD (v1.1.180)
Chat & AI > RoomLogger: enter your Discord webhook and managed room ID, choose HabboAIR or Clientless Bot, confirm participants have been informed and Start relay. Public chat/shouts only, no whispers or location tracking. The webhook is not persisted. Stop relay to discard queued messages; an already in-flight request may complete. Clientless uses existing room chat duplicate filtering. Unknown sender names and AIR events with unconfirmed chat type are skipped. On delivery failure the relay stops; check the webhook before restarting.


v1.1.181: Stationary clientless anti-AFK is always enabled per connected account, subject to confirmed position, known headers and existing pacing; server idle reset is not guaranteed. RoomLogger has a live Show Habbo avatar faces checkbox (Habbo.com public headshots; Discord controls display/cache). Clientless Bot > Actions & chat > Arrow key movement: enable, select one connected account and focus the controls. Left/right change X; up/down change Y from last confirmed tile. Existing send limits apply; no movement while typing or outside the page.


v1.1.182 startup: Accounts > select one saved profile, choose Clientless Bot mode, enter Clientless start room, and click Auto-launch selected on startup. This replaces all-account TCP startup; disable from Accounts. Existing login/session flow handles expired sessions and normal verification. Chat & AI > RoomLogger > enter webhook, room, source, and confirm participants are informed; click Save & start automatically. The webhook is stored in Windows Credential Manager, with only nonsecret preferences in settings. Stop relay pauses this session, Disable auto-start & forget webhook stops and removes the saved credential. Auto-start uses exactly the saved room/source, not whatever room is currently displayed.


v1.1.183: RoomLogger face mode uses one Discord embed per public message with a sender-specific Habbo headshot beside the timestamp and name, rather than a shared webhook avatar header. Face OFF keeps compact plain text. Existing saved startup settings and webhook are unchanged. Discord client embed visibility and availability of Habbo.com avatar images apply.


v1.1.184: Chat & AI > RoomLogger > Discord to Habbo replies. Create a Discord application bot, enable Message Content Intent, invite with View Channel and Read Message History in your private relay channel. Start Clientless Bot RoomLogger, enter bot token, channel ID, your Discord user ID, and one saved clientless profile. Start Discord replies. Type !say hello or use Discord Reply on a message from the RoomLogger webhook. Only your specified user/channel and selected account in the confirmed relay room are accepted. Bot/webhook messages, old messages, attachments and game commands are ignored. Bot token and reply settings are session-only. Existing webhook auto-start remains unchanged; reverse replies are manually enabled. Existing game send timing applies; unavailable or busy accounts skip rather than replay replies.


v1.1.185: RoomLogger Discord reply settings persist locally. Start Discord replies saves bot token in Windows Credential Manager, channel/user/profile IDs in settings, and authorizes automatic reply startup only for that exact webhook and room. Save reply settings without starting is also available. Stop Discord replies disables future reply startup but retains settings. Forget bot token removes the credential. Normal messages typed by the authorized Discord user in the designated private channel are relayed; !say is optional. Other users, bots, attachments, non-chat events and command-like text are excluded. HTTP 401/403/404 diagnostics are distinct.


v1.1.186: Chat & AI > RoomLogger > Chat area filter. Select a room and Clientless Bot, enter two opposite X,Y corners (inclusive), enable Only log chat inside selected area and click Apply & save area filter. Use selected account tile can fill each corner from your selected clientless account's confirmed position in the same room. Filter persists per room. Public chat from outside or unknown tiles is excluded; movement updates and removals change eligibility, and room changes clear the ephemeral tile view. No coordinates are sent to Discord. Disable and apply to restore whole-room chat. Local Incoming chat is unchanged. HabboAIR cannot supply confirmed room tile positions for this filter.


v1.1.187: RoomLogger > Chat area filter > Open visual floor plan. On a supported Clientless Bot connection, receive the actual server floor model (pinned AIR release), display its top-down floor tile outline/heights and your account marker, zoom/scroll, drag a rectangle, then Apply & save selection. Coordinates are filled automatically. Rejoin the room if the floor model has not been received since updating. No invented layout, furniture sprites or other players' names/locations are rendered; unknown models show a waiting state. Floor plans are held in memory only and invalidated on room/session changes. Source: plus-emulator/Volt-Renderer c8f74ffdd9c3eeb27a532a705e09b665b76e67a1, ROOM_MODEL / FloorHeightMapMessageParser.


v1.1.188: RoomLogger visual floor plan includes Select chat area / Move avatar modes and a connected-account selector. In Move avatar, click a real floor tile to send a single ordinary Walk action for the displayed account. The blue marker follows confirmed server position, and the amber destination clears on arrival or after 15 seconds without confirmation. Movement never changes the saved chat filter; blocked tiles or furniture may prevent arrival. Existing manual-action timing and routing apply.


v1.1.189: RoomLogger > Discord to Habbo replies > Allow all Discord users in this channel. Enable and click Start Discord replies to save and authorize the mode for the existing room/account/channel. The user ID is optional in all-users mode. Ordinary human messages are sent via the selected account without a prefix. Bot, webhook, system messages, attachments, command-like content and messages outside the configured channel remain excluded. Existing single-user configuration is preserved until explicitly changed. Use a restricted channel and inform participants that their messages are relayed. Existing rate limits and room checks apply.


v1.1.190: Clientless anti-AFK uses a normal same-tile Walk (MoveAvatar) instead of stationary LookTo, based only on the avatar's latest confirmed position in the current authenticated session. Existing four-minute idle interval and routing, action-inflight and auto-walk guards remain. Applies automatically to clientless accounts with and without G-Earth. Native HabboAIR modes are unchanged; same-tile idle reset is not live-verified.


v1.1.191: RoomLogger sends normal Discord webhook messages rather than embeds. With Show Habbo avatar faces enabled, each message specifies its own Habbo username and avatar URL and uses plain chat content. Discord supplies the timestamp and APP badge and controls how consecutive webhook messages are grouped. With faces disabled, the existing timestamp/name text format remains. Mentions and automatic previews stay disabled.


DISCORD GATEWAY (v1.1.198)
--------------------------
Discord replies now prefer the persistent Gateway connection. If needed, install
the optional dependency in the Python interpreter used to run Companion:
    py -3 -m pip install websocket-client
In Discord Developer Portal > your application > Bot, enable Message Content
Intent and save changes. Restart Discord replies. The status shows Gateway
connected when ready; REST polling remains the fallback. Existing webhook
delivery and private whisper DM routing remain separate. The bot token is never
included in the Gateway URL or diagnostic output.


CLIENTLESS PUBLIC CHAT ARCHIVE (v1.1.199)
------------------------------------------
Live decoded Clientless Bot Chat and Shout events are appended to the same
per-user public archive as AIR, even with AI disabled or the chat panel closed.
Discord area filters and mutes affect relay delivery, not the local archive.
Unresolved senders go to persona_logs/unresolved_chat.txt (room and sender
index), not a guessed user's file. Private whispers are excluded. Public
chat duplicates from multiple clientless accounts are merged as before.
No historical backfill is performed.


DUAL PUBLIC CHAT ARCHIVE (v1.1.200)
-----------------------------------
Every newly archived public message is appended to both:
  %APPDATA%\HabboViewChat\persona_logs\whole_chat.txt
  %APPDATA%\HabboViewChat\persona_logs\users\<username>.txt
Unresolved public messages appear in the whole transcript and unresolved_chat.txt.
The two writes are attempted independently; any write failure appears in the
logging status. Existing archives are preserved; this does not backfill old
messages into whole_chat.txt. Private whispers remain excluded.


DISCORD TEXT COMMANDS (v1.1.201)
--------------------------------
Use !ping to test replies and !help for the command list. Prefer !mute Username,
!unmute Username, !mute list and !area list because Discord's slash-command
picker can intercept slash text. The old slash text aliases remain supported.
The configured Discord user ID is still required for administrative commands.
The RoomLogger reply status now explains common authorization, syntax and
message-content issues. No actual Discord application commands are registered.


MULTI-ACCOUNT AI RESPONDER (v1.1.202)
------------------------------------
In AI Responder, use MULTI-ACCOUNT AI RESPONDER (CLIENTLESS). Refresh saved
accounts after connecting and joining rooms. Tick the accounts and enter an
original custom personality for each. Save personas to retain settings.
Select Local Group AI (existing local model pipeline) or Original OpenAI
responder (existing model setting and API key). Confirm room participants
welcome disclosed AI, then Start selected accounts. Stop all stops future
automatic sends. Each account has independent context, reply timing and
personality. Replies are marked [AI]; locally controlled avatars cannot
trigger one another. Room or connection changes stop that account, and
no live mode starts automatically on app restart. The single AIR responder
and the existing Local Group live mode remain available separately.


COMPACT WORKSPACE (v1.1.203)
--------------------------
Top navigation: Accounts | Room | Discord | AI | Updates | More.
Room contains Chat & actions, Avatar tools, and Coffee Pass. Connection
settings opens only when requested. More contains legacy AIR tools, single
session Local Group AI, Safety Review, G-Earth and specialist diagnostics.
The AI page prioritizes multi-account personas and keeps single-session
AIR settings collapsed until requested. Stop all AI and Open chat logs
are directly available. Existing tools and saved settings are preserved.


ROOM AND DISCORD CLEANUP (v1.1.204)
----------------------------------
Room now has one main Avatar tools & coffee pass page, with quick room,
dance and floor-plan controls. The manual chat/actions screen is hidden;
automatic room-entry walking is disabled. Existing walk presets are retained.
Follow accepts room bots and locally connected avatars; a consenting external
player can be followed by one selected account within the same room only.
Discord credentials are collapsed behind Show Discord credentials. The long
setup explanations were removed; start/stop buttons and status remain.


ROOM PAGE CLEANUP (v1.1.205)
---------------------------
The Room page uses one individually selected connected account for avatar
tools. Room join/leave controls and the start room field are in Accounts.
Use !dance and !stopdance in Discord as the configured owner to control
the selected reply account. Face rotation uses clockwise automatically;
outfit cycling uses mixed random looks every five seconds. Stationary
anti-AFK remains active but its explanatory section is hidden. External
single-account follow asks for consent confirmation when starting rather
than displaying a permanent checkbox. Coffee Pass retains its own controls.


DISCORD WORKSPACE (v1.1.206)
----------------------------
The reply-account selector is first, the floor plan is embedded in Discord,
and webhook, room ID, bot credentials and preferences are under Show Discord
settings. Select and apply the area on the map; public relay pauses until a
valid selection exists. Accounts > Launch selected + Discord uses the chosen
Clientless or Clientless with G-Earth mode and the start room. Confirm room
management and participant notice once when connecting. An existing account
can also use Connect selected on Discord. No independent Discord auto-start
runs on application startup; credentials and saved area presets are retained.
Native AIR (with or without G-Earth) does not yet provide a verified
area-filtered reply route. The normal AIR launch remains available.


FIT-TO-WINDOW DISCORD MAP (v1.1.207)
-----------------------------------
The map fills the available Discord workspace without internal scrollbars.
Unused outer floor-model margins are cropped; world tile coordinates remain
unchanged. Blue markers represent the map account and light markers show
currently visible named room occupants with confirmed tiles. Click an occupied
tile to identify the user(s), drag to select an area, or click an empty tile
in Move avatar mode. User positions are transient, local to the current room
view and are not archived or exported by the map.


DISCORD ACCOUNT ASSIGNMENTS AND LIVE MAP (v1.1.208)
---------------------------------------------------
Enable Allow owner-assigned Discord users in the private channel in Discord
settings and reconnect. Owner uses !accounts to see connected avatar slots,
!assign DiscordUserID slot to grant a guest one non-owner avatar, and
!unassign DiscordUserID to revoke. Guests use !whoami, normal chat and
!walk X Y. Unassigned guests cannot speak or move accounts. Grants expire
on Discord reconnect or game session change. Owner uses !map to create a
live text floor plan, updated in one bot message about every five seconds
when changed; !map stop pauses. It shows only connected controlled avatars
and the selected area, not other players' positions. Movement is bounded to
confirmed room tiles and uses existing action checks. Discord bot needs
Send Messages in the configured private channel as well as read permissions.


DEDICATED DISCORD MAP CHANNEL (v1.1.209)
---------------------------------------
Copy the private map channel's ID into Discord > Show Discord settings >
Discord map channel ID. Save connection settings and reconnect. Type !map
in that channel as the configured owner to create or refresh the same live
map message; !map stop pauses updates. Ordinary messages in the map channel
never reach Habbo. Chat and movement commands stay in the original relay
channel. Gateway and REST fallback handle both channels independently.
Give the bot View Channel, Send Messages and Read Message History in the
map channel. The map channel must differ from the chat channel.


SHARED DISCORD AVATAR ASSIGNMENTS (v1.1.210)
-------------------------------------------
The owner may assign multiple Discord members to the same non-owner
connected avatar. !accounts shows the number of assigned members.
!unassign removes only the specified member. Existing session checks,
owner-only administrative commands and per-avatar action pacing remain.


DISCORD COLOUR MAP (v1.1.211)
-----------------------------
!map now shows coloured avatar markers, floor and selected-area tiles, plus
avatar names, coordinates, owner labels and assignment slots in a legend.
Overlapping avatars share a marker. Large rooms use a compact fallback to
fit Discord's message limit. Existing commands, channel routing and access
controls are unchanged.
Only locally connected controlled avatars are shown on the Discord map.


DISCORD SAVED ACCOUNT LOGIN (v1.1.212)
-------------------------------------
With Companion running and Discord connected, the configured Discord owner
can type !savedaccounts in the main chat channel to list saved clientless
slots and status. !login SLOT (or !connect SLOT) starts an offline saved
profile using its existing login and connection mode and joins the relay
room. Existing connections are not restarted. Guests and the map channel
cannot launch accounts. No credentials are entered in Discord. Native AIR
profiles are excluded. Website verification may still require local input.


DISCORD ONE-COMMAND LOGIN (v1.1.213)
-----------------------------------
!login SLOT starts the saved profile immediately, with no intermediate
request acknowledgement or manual status check. The bot reports success
only when authentication and relay-room entry are confirmed, or reports
failure / a pending connection requiring attention. Repeated requests
while a login is pending do not start a second login.


SHARED PROXY LIST (v1.1.228)
----------------------------
Accounts > a saved account > Change connection now picks a SOCKS5 proxy
from a shared list instead of typing an endpoint per account. Manage…
adds, updates and removes named proxies once; each account then selects
one from the dropdown or types a manual URL. A saved assignment stores
the proxy name, so editing that proxy's URL updates every account using
it. Removing a proxy leaves its accounts reporting an invalid game proxy
until they pick another. Each account on its own proxy gets its own game
IP, so a chat mute keyed to one IP no longer follows an account onto
another proxy. Existing direct and manual-URL accounts are unchanged.
