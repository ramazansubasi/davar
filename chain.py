"""davar full process - keeps count while the chosen workflows run one after the other.

The workflows themselves run in the window (davar_gui.pyw), each with the settings on its
own page; this module only says which step comes next, whether to go on after a step that
failed, and what happened in the end.
"""

import time

from i18n import _

# the steps in the order they run, by the key of their page
STEPS = ("audio", "picture", "transcribe", "rough_cut", "multicam", "content", "visuals", "titles", "social_clips", "publish")
# the later steps work on what these make (the video, the transcript), so a failure stops the rest
NEEDED = ("audio", "picture", "transcribe")


class Run:
    """One full process: `steps` are keys of STEPS. Ask next() for the step to start, and
    tell ended() how it went: "done", "nothing" (it wrote nothing), "skipped" or "failed"."""

    def __init__(self, steps, clock=time.monotonic):
        self.steps = [key for key in STEPS if key in steps]
        self.clock = clock
        self.started = clock()
        self.outcomes = {}  # key: (outcome, note)
        self.position = -1
        self.stopping = False  # asked to stop, or a step the others need has failed
        self.stopped_by = None

    def next(self):
        """The key of the next step, or None when there is none left or the run is stopping."""
        if self.stopping or self.position + 1 >= len(self.steps):
            return None
        self.position += 1
        return self.steps[self.position]

    def ended(self, key, outcome, note=""):
        self.outcomes[key] = (outcome, note)
        if outcome == "failed" and key in NEEDED:
            self.stopping, self.stopped_by = True, key

    def stop(self):
        """Stop once the step running now has ended."""
        self.stopping = True

    def left(self):
        """The steps that did not run."""
        return [key for key in self.steps if key not in self.outcomes]

    def report(self, names):
        """What happened, as readable text; `names` gives the name of each step's page."""
        words = {"done": _("done"), "nothing": _("nothing written"), "skipped": _("skipped"), "failed": _("failed")}
        seconds = self.clock() - self.started
        lines = [_("Full process finished in {minutes:.0f} min:").format(minutes=seconds / 60) if seconds >= 90
                 else _("Full process finished in {seconds:.0f} s:").format(seconds=seconds)]
        for n, key in enumerate(self.steps, 1):
            outcome, note = self.outcomes.get(key, ("", ""))
            state = words.get(outcome, _("did not run"))
            lines.append(f"  {n}. {names[key]}: {state}" + (f" ({note})" if note else ""))
        if self.stopped_by:
            lines.append(_("The rest did not run: the steps after {step} work on what it makes.").format(
                step=names[self.stopped_by]))
        elif self.left():
            lines.append(_("Stopped as asked."))
        return "\n".join(lines)
