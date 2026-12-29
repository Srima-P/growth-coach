# Growth Coach

A personal agent that tracks daily work, verifies it, and decides when to nudge you.
Python 3.10.11 or newer.

## Setup (Windows)

1. Telegram: message @BotFather, send `/newbot`, copy the token.
2. Claude: create an API key in the Claude Console (https://platform.claude.com). API use is billed
   separately from a claude.ai subscription.
3. Gmail: turn on 2-Step Verification, then create an app password at
   https://myaccount.google.com/apppasswords
4. Open `.env` and replace the `PUT_...` values (leave the chat ID for now).
5. Send "hi" to your bot, then run `.\run.bat chatid` and put the number in `.env`.
6. `.\run.bat doctor` should print OK four times (Gmail can be skipped).
7. `.\run.bat` starts the coach. Leave the window open.

Without `run.bat` (Linux/macOS):

    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    python -m coach

## Free LLM (Gemini)

Set `GEMINI_API_KEY` in `.env` (from https://aistudio.google.com/apikey, no billing needed).
It takes priority over `ANTHROPIC_API_KEY`. Free-tier prompts may be used by Google to
improve its products, so keep private details out of task titles and messages.

## First use (in Telegram)

    /add 1 LeetCode problem | daily | 21:00 | 1 | leetcode
    /add Revise notes | weekdays | 20:00
    /goal get better at DP
    /list

`/help` lists all commands. `/log` shows why the agent did what it did.

## Dry run

`.\run.bat --dry-run` prints messages instead of sending them and works on a copy of your data.
It needs no Telegram or Gmail keys. Verification still reads LeetCode and Codeforces, and a
configured Claude key is still used (and billed). Type `tick` to run one scheduler cycle.

## Tests

    .venv\Scripts\python -m pytest

## Always-on

The coach only works while it is running. Run one copy only.

**Windows (start at login):** open Task Scheduler, Create Task. Trigger: At log on. Action: start
`run.bat` with "Start in" set to this folder. In Settings, turn off "Stop the task if it runs
longer than". In Windows power settings, stop the PC sleeping while plugged in.

**Linux server (systemd)**, `/etc/systemd/system/coach.service`:

    [Unit]
    After=network-online.target
    Wants=network-online.target
    [Service]
    User=YOUR_USER
    WorkingDirectory=/home/YOUR_USER/growth-coach
    ExecStart=/home/YOUR_USER/growth-coach/.venv/bin/python -m coach
    Restart=always
    [Install]
    WantedBy=multi-user.target

Then `sudo systemctl enable --now coach`, and `journalctl -u coach -f` for logs.

## Behaviour and limits

- At most 3 agent-started messages a day, none from 22:00 to 07:00. Replies don't count.
- One slot is held on Sunday for the report (emailed from 19:00; sent up to Tuesday if missed).
- 2 freezes per task per month, used automatically. A skip counts as a miss.
- LeetCode uses an unofficial endpoint and may break; you will then be asked to confirm.
- Tasks of the same platform share submissions: one solve can satisfy two LeetCode tasks.
- `suggest_problem` picks from Codeforces; without a handle it links a LeetCode topic page.
- A message that fails mid-send is not resent.
- Back up `coach.db`; it holds everything.
