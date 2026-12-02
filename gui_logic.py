"""What Davar's window does, without the window: the workflows' names and remembered settings,
the work each one starts, the text it reports, and the remembering of settings between sessions.

davar_gui.pyw builds its Tk pages on top of these; another interface (Qt) can do the same. Nothing
here imports a toolkit, so it can be tested without opening a window.

A page of an interface derives from one of the *Work classes below and adds its widgets. Each
setting named in `general` or `per_video` is an attribute of the page with get() and set(): a tk
variable, a Setting, or a Held for something that is neither (a list of files, a text box).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai  # noqa: E402
import audio  # noqa: E402
import clips  # noqa: E402
import content  # noqa: E402
import i18n  # noqa: E402
import logo as corner_logo  # noqa: E402
import memory  # noqa: E402
import multicam  # noqa: E402
import picture  # noqa: E402
import publish  # noqa: E402
import roughcut  # noqa: E402
import speakers  # noqa: E402
import titles  # noqa: E402
import topics  # noqa: E402
import transcript  # noqa: E402
import visuals  # noqa: E402
from common import DavarError  # noqa: E402
from i18n import N_, _  # noqa: E402

# --- the look, shared by every interface --------------------------------------------
BACKGROUND = "#0F131A"
PANEL = "#161B24"
CARD = "#1C2330"
BORDER = "#2A3342"
FIELD = "#0F131A"
TEXT = "#E8ECF2"
MUTED = "#8C97A8"
RED = "#E30613"
RED_DARK = "#B80510"
ACCENT = "#FF7880"
CUT = "#FF4B55"  # the sound or word that will be cut
AMBER = "#F2B84B"  # low confidence
SPEECH_LANGUAGES = ["tr", "en", "de", "fr", "es", "it", "pt", "nl", "ru", "ar"]
WINDOW = (1180, 900)  # the size the window opens at when the screen has room for it
COMPACT_BELOW = 820  # a window less tall than this (a laptop) packs everything closer together


def font_ok():
    """Whether the brand's Montserrat is there for the topic titles."""
    return topics.font_path("ExtraBold")[1]


def media_types():
    """The kinds of file offered when a video or a sound is chosen: (what they are, their patterns)."""
    return [(_("Video and audio files"), "*.mp4 *.mov *.mkv *.avi *.mts *.m4v *.webm *.wav *.mp3"),
            (_("All files"), "*.*")]


def shown_in(view, candidate):
    """Whether a cut candidate belongs in a view of the review list."""
    return {"all": True,
            "ticked": candidate["selected"],
            "unticked": not candidate["selected"],
            "uncertain": candidate["confidence"] != "high",
            "sounds": candidate["kind"] in ("noise", "unknown", "throat"),
            "retakes": candidate["kind"] in ("repeat", "retake")}[view]


# --- settings -----------------------------------------------------------------------
class Setting:
    """A value shown on a page and remembered: what a tk variable is to the Tk window, without Tk.
    Those watching it are told each time it changes to another value."""

    def __init__(self, value=None):
        self._value = value
        self._watchers = []

    def get(self):
        return self._value

    def set(self, value):
        if value == self._value and type(value) is type(self._value):
            return
        self._value = value
        for watcher in list(self._watchers):
            watcher(value)

    def on_change(self, watcher):
        """Call `watcher(value)` whenever the value changes. Returns the watcher."""
        self._watchers.append(watcher)
        return watcher


class Held:
    """A setting that is not a variable (a list of files, a text box) but is read and
    filled like one, so that it can be remembered with the others."""

    def __init__(self, get, set):
        self.get, self.set = get, set


# --- the workflows ------------------------------------------------------------------
class Work:
    """One workflow, without its page. An interface's page derives from a subclass of this and
    adds build / missing / read_settings / finish; the work itself and its report are here."""

    name = ""  # shown in the menu
    description = ""
    ready = True  # False for a workflow that is not written yet
    needs_video = True  # False if it can also run without a selected video
    numbered = True  # False for a page shown without a number in the menu
    key = ""  # the page's name in the settings file
    general = ()  # settings remembered as last used, whatever the video
    per_video = ()  # settings remembered with the video they were entered for
    unreadable = (KeyError, ValueError)  # what a setting raises when it cannot be read at the moment
    initial = {}  # what a fresh page shows; taken by the page once its settings are made

    def run(self, settings, progress):
        """Do the work (called in the background); return a dict that contains "output"."""

    def result_text(self, result):
        return ""

    def refresh_state(self):
        """Show whether Start can be pressed; the page does this."""

    # --- remembered settings -----------------------------------------------------
    def values(self, names):
        """The current value of each named setting. One that cannot be read at the moment
        (a number box in the middle of being typed in) is left out."""
        found = {}
        for name in names:
            try:
                found[name] = getattr(self, name).get()
            except self.unreadable:
                pass
        return found

    def set_values(self, values):
        for name, value in values.items():
            getattr(self, name).set(value)
        self.refresh_state()

    def take_initial(self):
        """Note what the freshly made settings hold, for Back to defaults and for remembering."""
        self.initial = self.values(self.general + self.per_video)

    def back_to_defaults(self):
        """The settings shared by every video go back to what Davar starts with. What belongs to
        the video (trim times and the like) stays."""
        self.set_values({name: self.initial[name] for name in self.general})


class AudioWork(Work):
    name = N_("Audio")
    description = N_("Puts separately recorded audio in its place in the video and sets the loudness. "
                     "The picture is not re-encoded; the result is written as a new video and the next "
                     "steps continue with it.")
    key = "audio"
    general = ("normalize", "balance", "denoise")
    per_video = ("clips",)

    def run(self, settings, progress):
        return audio.process(progress=progress, **settings)

    def result_text(self, result):
        return (audio.report(result) + "\n"
                + _("The video field now points to this new file; the next steps work on it."))


class PictureWork(Work):
    name = N_("Picture")
    description = N_("Reframes the video to 16:9 and holds a tripod shot still. The picture is re-encoded and "
                     "written as a new video; the audio is not touched, so a transcript already made stays "
                     "valid. The next steps continue with the new video.")
    key = "picture"
    general = ("reframe", "position", "lock")

    def run(self, settings, progress):
        return picture.process(progress=progress, **settings)

    def result_text(self, result):
        return (picture.report(result) + "\n"
                + _("The video field now points to this new file; the next steps work on it."))


class TranscribeWork(Work):
    name = N_("Transcribe")
    description = N_("Transcribes the speech once, word by word with timing, and saves it next to the "
                     "video. The later workflows use this; the same video is not transcribed again.")
    key = "transcribe"
    general = ("srt", "text", "model", "use_card")  # the speech language is kept apart: other pages read it too

    def run(self, settings, progress):
        return transcript.transcribe(progress=progress, **settings)

    def result_text(self, result):
        return transcript.report(result)


class RoughCutWork(Work):
    name = N_("Rough Cut")
    description = N_("Finds silences, “uh / um” hesitations and the filler words you choose, and prepares "
                     "a trimmed timeline for DaVinci Resolve. The original video is not touched. "
                     "In Resolve: File → Import → Timeline…")
    key = "rough_cut"
    general = ("silence", "hesitations", "noises", "throat", "retakes", "review_file", "mark_joins", "ask", "min_silence", "pad_before",
               "pad_after", "min_hesitation", "fillers", "punch", "closeup", "every")
    per_video = ("keep_from", "keep_to", "remove")

    def run(self, settings, progress):
        state = roughcut.analyze(progress=progress, **settings["analysis"])
        if settings["close_up"] and state["words"]:  # done here, away from the window, as it takes a while
            progress(95, _("Listening for who speaks when"))
            state["turns"] = speakers.who_speaks(state["video"], state["words"], settings["speakers"],
                                                 state["language"], samples=state["samples"],
                                                 microphones=state.get("microphones"))
        return {"state": state, "settings": settings}

    def result_text(self, result):
        return roughcut.report(result, detailed=False)


class TitlesWork(Work):
    name = N_("Titles")
    description = N_("Makes lower thirds: a speaker's name and title, and the topic being talked about. "
                     "Ready videos with a transparent background and a soft entrance and exit; Davar puts "
                     "them on the timeline, or drag them onto the track above the video in Resolve.")
    needs_video = False
    key = "titles"
    general = ("names_on", "speakers", "duration", "spot", "colour", "timeline",
               "topics_on", "tag", "topic_line", "topic_duration", "logo", "logo_on", "corner", "logo_size")
    per_video = ("topic_rows",)

    def run(self, settings, progress):
        result = {}
        if settings["names"]:
            names = settings["names"]
            share = 0.5 if settings["topics"] else 1.0
            rows = names.pop("rows")
            result["names"] = titles.make_lower_thirds(rows, progress=lambda p, t: progress(p * share, t), **names)
            result["output"] = result["names"]["output"]
        if settings["topics"]:
            start = 50 if settings["names"] else 0
            rows = settings["topics"].pop("rows")
            result["topics"] = topics.make_topics(rows, progress=lambda p, t: progress(start + p * (100 - start) / 100, t),
                                                  **settings["topics"])
            result["output"] = result["topics"]["output"]
        if settings["corner"]:  # last, so that it goes onto the timeline the titles were written to
            result["corner"] = corner_logo.place(**settings["corner"])
            result["output"] = result["corner"]["output"]
        return result

    def result_text(self, result):
        return "\n\n".join(text for text in (titles.report(result["names"]) if "names" in result else "",
                                               topics.report(result["topics"]) if "topics" in result else "",
                                               corner_logo.report(result["corner"]) if "corner" in result else "")
                             if text)


class SocialClipsWork(Work):
    name = N_("Social Clips")
    description = N_("Cuts the range you choose from a landscape video into a vertical (9:16) Reels / Shorts "
                     "video. Puts the speaker's frame over a blurred background and adds a headline, "
                     "subtitles and an intro cover.")
    key = "social_clips"
    general = ("kicker", "subtitles", "cover", "use_cut", "follow")
    per_video = ("start", "end", "horizontal", "headline1", "headline2")

    def run(self, settings, progress):
        if "candidates" in settings:
            made = clips.make_clips(progress=progress, **settings)
            return {"output": made[-1]["output"], "many": made}
        return clips.make_clip(progress=progress, **settings)

    def result_text(self, result):
        return clips.report_many(result["many"]) if "many" in result else clips.report(result)


class MultiCamWork(Work):
    name = N_("Multicam Edit")
    description = N_("For a programme filmed with several cameras: cuts to the camera of whoever is speaking, "
                     "and back to the wide shot now and then. The other cameras' files are matched to the video "
                     "by their sound and placed on the Rough Cut timeline, picture only, above the video.")
    key = "multicam"
    general = ("shortest", "longest", "rest", "reactions")
    per_video = ("cameras", "main_role")

    def run(self, settings, progress):
        return multicam.make(progress=progress, **settings)

    def result_text(self, result):
        return multicam.report(result)


class ContentAnalysisWork(Work):
    name = N_("Content Analysis")
    description = N_("Has an AI write the YouTube texts: title suggestions, a description with chapters, tags, "
                     "a summary and social clip candidates. No key and no fee: Claude Code or Codex, when one is "
                     "installed, is asked straight away with your own Claude or ChatGPT subscription; otherwise "
                     "you paste Davar's prompt into an AI chat and its answer back here.")
    key = "content"
    general = ("programme", "channel", "direct", "program")
    per_video = ("notes",)

    def run(self, settings, progress):
        settings = dict(settings)
        direct, program = settings.pop("direct"), settings.pop("program")
        result = content.prepare(progress=progress, **settings)
        if direct:  # the AI program answers here; a failure leaves the prompt to be pasted into a chat
            result["program"] = ai.name(program)
            progress(95, _("{program} is writing the texts (a few minutes)").format(program=result["program"]))
            try:
                result["answer_text"] = ai.ask(result["prompt"], program)
                result["texts"] = content.finish(settings["video"], result["answer_text"], settings["folder"],
                                                 settings["language"])
            except DavarError as e:
                result["asked_error"] = str(e)
        return result

    def result_text(self, result):
        if result.get("texts"):
            return "\n".join([content.report_prompt(result, copied=False), "",
                              _("{program} answered.").format(program=result["program"]),
                              content.report_texts(result["texts"])])
        text = content.report_prompt(result)
        if result.get("asked_error"):
            text = (_("{program} could not write the texts: {message}").format(
                program=result["program"], message=result["asked_error"]) + "\n" + text)
        return text


class VisualAssetsWork(Work):
    name = N_("Visual Assets")
    description = N_("Cuts in pictures where the talk names something that can be shown: an AI lists the places, "
                     "people, documents and events named, you put a picture for each in a folder, and Davar places "
                     "them full screen with a slow zoom on the Rough Cut timeline, below the titles.")
    key = "visuals"
    general = ("direct", "seconds", "placement")
    per_video = ("visual_rows",)

    def run(self, settings, progress):
        s = settings
        result = {}
        rows = s["rows"]
        if s["ask"]:
            written = visuals.prepare(s["video"], s["words"], s["folder"], s["language"], s["people"],
                                      progress=progress)
            result["written"] = written
            if not s["direct"]:
                result["output"] = written["prompt_file"]
                return result
            progress(30, _("{program} is listing the pictures (a few minutes)").format(program=ai.name(s["program"])))
            answer = ai.ask(written["prompt"], s["program"])
            result["suggested"] = visuals.finish(s["video"], answer, s["words"], s["folder"], s["language"])
            rows = visuals.suggestion_rows(result["suggested"]["suggestions"]).splitlines()
            result["rows"] = "\n".join(rows)
            result["output"] = result["suggested"]["list"]
        if not rows:  # nothing written on the page yet: the suggestions are the lines
            rows = visuals.suggestion_rows(visuals.load(s["video"], s["folder"])).splitlines()
            result["rows"] = "\n".join(rows)
        pictures = visuals.paths(s["video"], s["folder"])["pictures"]
        if any(row["picture"] is not None for row in visuals.parse_rows(rows, pictures)):
            result["placed"] = visuals.place(s["video"], rows, s["folder"], s["seconds"], placement=s["placement"],
                                             words=s["words"], language=s["language"], progress=progress)
            result["output"] = result["placed"]["timeline"]
        elif "suggested" not in result:
            result["waiting"] = len(rows)
            result["output"] = pictures
        return result

    def result_text(self, result):
        text = []
        if "suggested" in result:
            text.append(visuals.report_suggestions(result["suggested"]))
        elif "written" in result:
            text.append(content.report_prompt(result["written"]))
        if "placed" in result:
            text.append(visuals.report_placed(result["placed"]))
        elif "waiting" in result:
            text.append(_("No picture is in the folder yet. Name each by the number of its suggestion "
                          "(03.jpg or 03 town hall.png) and press Start again."))
        return "\n\n".join(text)


class PublishWork(Work):
    name = N_("Publish")
    description = N_("Draws the YouTube thumbnail on a good frame of the video and writes what is pasted into "
                     "YouTube Studio into one sheet: the title, the description with its chapters, the tags and "
                     "the subtitle file, checked against YouTube's limits. The texts are those of Content Analysis.")
    key = "publish"
    general = ("logo_on",)
    per_video = ("title", "thumb_text", "thumb_time")
    SHOWN_WIDTH = 200  # pixels; the frames to choose from are shown this wide

    def run(self, settings, progress):
        settings = dict(settings)
        if settings["frames"] is None:  # the frames to choose from are found once for a video
            settings["frames"] = publish.find_frames(settings["video"], settings["folder"], progress=progress)
        return publish.make(progress=progress, **settings)

    def result_text(self, result):
        return publish.report(result)


class FullProcessWork(Work):
    name = N_("Full Process")
    description = N_("Runs the workflows you tick one after the other, unattended: choose the video, press Start "
                     "and come back to the timeline, the texts, the titles and the clips. Each step uses the "
                     "settings on its own page, so set them there once.")
    key = "full"
    numbered = False  # it stands above the workflows it runs
    # the steps, with what each does when it runs unattended
    STEPS = (
        ("audio", N_("places the separate audio and sets the loudness; the next steps use the new video")),
        ("picture", N_("16:9 and a still frame; slow, and the next steps use the new video")),
        ("transcribe", N_("only once; a transcript already saved is used")),
        ("rough_cut", N_("cuts the sure candidates without showing the list")),
        ("multicam", N_("places the other cameras set on its page")),
        ("content", N_("asks Claude Code or Codex; without them the prompt is only copied")),
        ("titles", N_("the names, the chapters of Content Analysis as topic titles, and the logo")),
        ("visuals", N_("asks Claude Code or Codex for the pictures to cut in; places those already in its folder")),
        ("social_clips", N_("makes every clip Content Analysis suggests")),
        ("publish", N_("the thumbnail on the best frame and the upload sheet")),
    )
    ON = ("transcribe", "rough_cut", "multicam", "content", "titles", "visuals", "social_clips", "publish")
    general = tuple("do_" + key for key, _hint in STEPS)


# the workflows in the order of the menu
WORKS = [FullProcessWork, AudioWork, PictureWork, TranscribeWork, RoughCutWork, MultiCamWork, ContentAnalysisWork,
         TitlesWork, VisualAssetsWork, SocialClipsWork, PublishWork]


def page_number(work, works=None):
    """The number of a workflow in the menu, or None for a page shown without one.
    `work` is a class of `works` (WORKS, or an interface's own list of pages)."""
    numbered = [w for w in (WORKS if works is None else works) if w.numbered]
    return numbered.index(work) + 1 if work.numbered else None


def start_page(settings, keys):
    """The index in `keys` (the pages' keys, menu order) of the page to open with."""
    page = settings.get("last_page")  # the key of the page; a number from before the Full Process page
    if type(page) is int and 0 <= page < len(keys) - 1:
        page = keys[page + 1]
    return keys.index(page) if page in keys else keys.index("audio")


# --- remembering between sessions (see memory.py) -------------------------------------
class Remembering:
    """Keeps the settings of the pages in the settings file and puts them back.

    `pages` are the interface's pages (Work subclasses with their settings made and `initial`
    taken). `folder` is the output folder field (get/set); it belongs to the video, like the
    `per_video` settings. `shown_key()` names the page on screen. The interface writes soon after
    a change (`remember`), unless `restoring` is set: then the change is Davar putting settings back.
    """

    def __init__(self, folder, shown_key):
        self.folder = folder
        self.shown_key = shown_key
        self.pages = []
        self.owner = None  # the video whose own settings (trim times ...) are on screen
        self.restoring = True  # while settings are being put back nothing is written
        self.inherit = False  # the next video chosen was made from the one on screen

    def recall(self):
        """Fill the freshly built pages with the settings last used."""
        self.restoring = True
        settings = i18n.load_settings()
        defaults = settings.get("defaults") if isinstance(settings.get("defaults"), dict) else {}
        for page in self.pages:
            page.set_values(memory.chosen(defaults, page.key + ".", {n: page.initial[n] for n in page.general}))
        if self.owner is not None:
            self.show_own(memory.video_values(settings, self.owner) or {})
        self.restoring = False

    def own_start(self):
        """What a video's own settings are before anything is entered for it."""
        start = {"folder": ""}
        for page in self.pages:
            start.update({f"{page.key}.{name}": page.initial[name] for name in page.per_video})
        return start

    def own_values(self):
        """The video's own settings as they stand on screen."""
        values = {"folder": self.folder.get().strip()}
        for page in self.pages:
            values.update({f"{page.key}.{name}": value for name, value in page.values(page.per_video).items()})
        return values

    def show_own(self, stored):
        """Put a video's own settings on screen; what was never entered for it starts empty."""
        was, self.restoring = self.restoring, True
        self.folder.set(memory.chosen(stored, "", {"folder": ""})["folder"])
        for page in self.pages:
            if page.per_video:
                page.set_values(memory.chosen(stored, page.key + ".", {n: page.initial[n] for n in page.per_video}))
        self.restoring = was

    def video_changed(self, path):
        """Another video was chosen (`path`, a file that is there): keep the settings of the one
        left, bring back those of the new one. True when settings entered earlier for it came back."""
        if self.restoring:
            return False
        if self.owner is not None and memory.key(path) == memory.key(self.owner):
            return False
        self.remember()  # what is on screen still belongs to the video being left
        stored = memory.video_values(i18n.load_settings(), path)
        inherit, self.inherit = self.inherit, False
        previous, self.owner = self.owner, str(path)
        brought_back = False
        # A video made from the one on screen keeps what is on screen. So does the first video
        # chosen in a session when nothing is remembered for it: something may have been typed already.
        if not inherit and (stored is not None or previous is not None):
            self.show_own(stored or {})
            start = self.own_start()
            brought_back = bool(stored) and any(memory.fits(stored.get(name), value) and stored[name] != value
                                                for name, value in start.items())
        self.remember(touch=True)
        return brought_back

    def remember(self, touch=False):
        """Write what is on screen to the settings file (only when something changed)."""
        settings = i18n.load_settings()
        before = json.dumps(settings, sort_keys=True)
        defaults = settings.get("defaults") if isinstance(settings.get("defaults"), dict) else {}
        for page in self.pages:
            defaults.update({f"{page.key}.{name}": value for name, value in page.values(page.general).items()})
        settings["defaults"] = defaults
        settings["last_page"] = self.shown_key()
        if self.owner is not None:
            memory.store_video(settings, self.owner, self.own_values(), touch=touch)
            settings["last_video"] = self.owner
        if json.dumps(settings, sort_keys=True) != before:
            try:
                i18n.save_settings(settings)
            except OSError:
                pass  # remembering is a convenience; the work itself must not stop for it
