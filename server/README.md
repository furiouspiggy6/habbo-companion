# Habbo Companion Server (Linux / Python 3.12)

Standalone single-account clientless RoomLogger, with no Tk, Windows vault, browser or G-Earth dependency. This is an initial server edition, not a live-verified production release.

## Credential-free diagnostic
Upload the contents of this directory to a trusted Python host, set main file to main.py, and run python3 main.py --check (or just main.py with no COMPANION_RUN variable). The script exits after checking Habbo TCP, Discord HTTPS and the supported AIR release. No login occurs.

## Running on a trusted host only
Do not use any provider whose site or renewal links display fake Windows+R verification. Do not upload the desktop account store, passwords, browser data or credentials to an untrusted host. Use a provider's private environment/secret settings only if you trust its security. Never commit tokens or cookies.

Environment variables:
- COMPANION_RUN=1 enables the live service (otherwise diagnostics).
- ROOMLOGGER_NOTICE_CONFIRMED=1 confirms that you manage the room and informed participants.
- HABBO_ROOM_ID: room ID.
- HABBO_PROFILE_ID: your stable 12-character hexadecimal Companion account ID.
- HABBO_SSO_TICKET: fresh one-time official ticket, or HABBO_SESSION_ID and HABBO_BROWSER_TOKEN: existing authorized website session values. No password or browser automation. Session expiry/MFA must be handled normally. Values are not written to files.
- DISCORD_WEBHOOK_URL: private channel webhook.
- DISCORD_BOT_TOKEN: optional, for reverse replies.
- DISCORD_CHANNEL_ID and DISCORD_USER_ID: reverse bridge scope.
- DISCORD_ALL_USERS=1: explicitly enable human users in that private channel; otherwise only DISCORD_USER_ID.
- ROOMLOGGER_SHOW_FACES=1 (default): normal Discord messages with Habbo avatars.
- ROOMLOGGER_AREA: optional X1,Y1:X2,Y2 rectangle, e.g. 10,4:15,9. Unknown positions excluded.

Run python3 main.py. One game session and one room only. Normal transport keepalive is inherited. Does not automate idle-timeout evasion, retry rejected authentication, or reconnect after a server disconnect. A new authorized session is required after stopping; automatic login/reconnect and graphical map configuration are not implemented. Disable provider crash auto-restart during initial testing. Do not share console logs with credentials. No chat or position history saved by this service. Configuration persists only as host-managed environment settings.

Requires Python 3.12, standard library only for direct connections. No extra packages.
