"""davar ai - asks an AI program installed on this computer instead of a chat in the browser.

Content Analysis and Visual Assets write a prompt for an AI. It can be pasted into any AI chat;
with Claude Code (Anthropic's command-line program) or Codex (OpenAI's) installed and signed
in, Davar hands it the prompt itself and reads back the answer, with the user's own Claude or
ChatGPT subscription and no key.

Either program is run in an empty folder of its own, unable to change anything (Claude Code
with none of its tools, Codex in its read-only sandbox) and without saving the conversation: it
reads the prompt and writes an answer, nothing else. What it is sent is what would be pasted
into the chat: the transcript and the notes.
"""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from common import NO_WINDOW, DavarError
from i18n import _

WAIT = 15 * 60  # seconds; the answer for a long programme takes a few minutes
PROGRAMS = {"claude": "Claude Code", "codex": "Codex"}  # in the order they are preferred


def claude_path():
    """Where Claude Code is installed, or None: on the PATH, or where its installer puts it."""
    found = shutil.which("claude")
    if found:
        return Path(found)
    home = Path.home()
    for place in (home / ".local" / "bin" / "claude.exe", home / ".local" / "bin" / "claude",
                  Path(os.environ.get("APPDATA", home)) / "npm" / "claude.cmd"):
        if place.is_file():
            return place
    return None


def codex_path():
    """Where Codex is installed, or None: on the PATH, or where npm or its installer puts it."""
    found = shutil.which("codex")
    if found:
        return Path(found)
    home = Path.home()
    for place in (Path(os.environ.get("APPDATA", home)) / "npm" / "codex.cmd", home / ".local" / "bin" / "codex.exe",
                  home / ".local" / "bin" / "codex", home / ".codex" / "bin" / "codex.exe"):
        if place.is_file():
            return place
    return None


def installed():
    """The AI programs installed on this computer, the preferred first: keys of PROGRAMS."""
    paths = {"claude": claude_path, "codex": codex_path}
    return [key for key in PROGRAMS if paths[key]() is not None]


def name(program):
    return PROGRAMS.get(program, program)


def chosen(program=None):
    """The program to ask: `program` when it is installed, else the first one installed, else None."""
    found = installed()
    return program if program in found else (found[0] if found else None)


def ask(prompt, program=None, wait=WAIT):
    """The answer of the chosen AI program (see chosen) to `prompt`, as text."""
    program = chosen(program)
    if program is None:
        raise DavarError(_("No AI program is installed on this computer; copy the prompt into an AI chat instead."))
    return ask_codex(prompt, wait) if program == "codex" else ask_claude(prompt, wait)


def _run(command, prompt, folder, wait, program):
    try:
        return subprocess.run(command, input=prompt.encode("utf-8"), capture_output=True, cwd=folder, timeout=wait,
                              creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise DavarError(_("{program} gave no answer in {minutes} minutes.").format(program=program,
                                                                                  minutes=wait // 60))
    except OSError as e:
        raise DavarError(_("{program} could not be started: {message}").format(program=program, message=e))


def ask_claude(prompt, wait=WAIT):
    """Claude Code's answer to `prompt` (text)."""
    program = claude_path()
    if program is None:
        raise DavarError(_("Claude Code is not installed on this computer; copy the prompt into an AI chat instead."))
    with tempfile.TemporaryDirectory(prefix="davar_ai_") as folder:
        done = _run([str(program), "-p", "--output-format", "json", "--no-session-persistence", "--tools", ""],
                    prompt, folder, wait, "Claude Code")
    # read and written as bytes: in text mode Windows would turn every line end into two characters
    output, errors = (done.stdout or b"").decode("utf-8", "replace"), (done.stderr or b"").decode("utf-8", "replace")
    try:
        reply = json.loads(output)
    except ValueError:
        said = (errors or output).strip().splitlines()
        raise DavarError(_("Claude Code did not answer: {message}").format(message=said[-1] if said else done.returncode))
    text = str(reply.get("result") or "").strip()
    if reply.get("is_error") or not text:
        if "login" in text.lower() or "logged in" in text.lower():
            raise DavarError(_("Claude Code is not signed in. Open a terminal, type claude, sign in with /login, "
                               "and try again."))
        raise DavarError(_("Claude Code did not answer: {message}").format(message=text or _("an empty answer")))
    return text


def ask_codex(prompt, wait=WAIT):
    """Codex's answer to `prompt` (text): `codex exec` reads the prompt from its input, runs in its
    read-only sandbox outside any git repository without keeping the session, and writes its last
    message to a file."""
    program = codex_path()
    if program is None:
        raise DavarError(_("Codex is not installed on this computer; copy the prompt into an AI chat instead."))
    with tempfile.TemporaryDirectory(prefix="davar_ai_") as folder:
        answer = Path(folder) / "answer.txt"
        done = _run([str(program), "exec", "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral",
                     "--output-last-message", str(answer), "-"], prompt, folder, wait, "Codex")
        text = answer.read_text(encoding="utf-8", errors="replace").strip() if answer.is_file() else ""
    if not text and done.returncode == 0:
        text = (done.stdout or b"").decode("utf-8", "replace").strip()  # the last message also goes to the output
    if done.returncode != 0 or not text:
        errors = (done.stderr or b"").decode("utf-8", "replace").strip()
        if "login" in errors.lower() or "logged in" in errors.lower() or "auth" in errors.lower():
            raise DavarError(_("Codex is not signed in. Open a terminal, type codex login, sign in, and try again."))
        said = errors.splitlines()
        raise DavarError(_("Codex did not answer: {message}").format(
            message=said[-1] if said else (text or _("an empty answer"))))
    return text
