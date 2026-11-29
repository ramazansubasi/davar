"""davar publish - the thumbnail and the upload sheet of a video.

Content Analysis has written the title suggestions, the description, the chapters, the tags
and three short texts for the thumbnail (<video>_content.json). Publish looks for good frames
around the moments the AI chose for the thumbnail and the starts of the chapters and clips:
sharp, still frames, not caught in the middle of a movement or a cut. It draws the thumbnail on
the chosen one, with the text low in the picture, below the faces, and on its calmer side (<video>_thumbnail.jpg,
1280x720 and under 2 MB, as YouTube asks), and writes what is pasted into YouTube Studio into
one sheet (<video>_publish.txt), checked against YouTube's limits.

Nothing is uploaded: that would need a key of a Google account.

    python publish.py "talk.mp4"                     # the best frame and the first text
    python publish.py "talk.mp4" --at 12:31 --text "BİR SORU"
"""

import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np

import content
import topics
from common import DavarError, format_time, parse_time, run, video_info
from i18n import _

WIDTH, HEIGHT = 1280, 720  # YouTube's thumbnail size
MOST_BYTES = 2_000_000  # YouTube takes a thumbnail of at most 2 MB
AROUND = 2.0  # seconds looked at either side of a moment
LOOK_RATE = 2  # frames a second looked at there
LOOK_WIDTH = 480  # pixels; the frames are judged and shown this wide
SHOWN = 6  # frames offered to choose from
APART = 20.0  # seconds at least between two of them
A_CUT = 30.0  # mean change of a pixel (0-255) between two frames: a cut or a flash, not a frame to keep
TITLE_MOST, DESCRIPTION_MOST, TAGS_MOST = 100, 5000, 500  # YouTube's limits, in characters

SHEET = {
    "tr": {"title": "BAŞLIK", "description": "AÇIKLAMA (bölümleriyle birlikte, olduğu gibi yapıştır)",
           "tags": "ETİKETLER", "subtitles": "ALTYAZI DOSYASI", "thumbnail": "KAPAK GÖRSELİ",
           "checks": "DENETİM", "none": "(yok)"},
    "en": {"title": "TITLE", "description": "DESCRIPTION (with its chapters, paste it as it is)",
           "tags": "TAGS", "subtitles": "SUBTITLE FILE", "thumbnail": "THUMBNAIL",
           "checks": "CHECKS", "none": "(none)"},
}


def content_file(video, folder=None):
    video = Path(video)
    return (Path(folder) if folder else video.parent) / (video.stem + "_content.json")


def load(video, folder=None):
    """What Content Analysis wrote for the video."""
    path = content_file(video, folder)
    if not path.is_file():
        raise DavarError(_("run Content Analysis first; the thumbnail and the sheet are made from its texts."))
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise DavarError(_("{path} could not be read; run Content Analysis again.").format(path=path))


def suggestions(saved):
    """The thumbnail texts of Content Analysis; an answer from before they were asked for gives
    the on-screen titles of its chapters instead."""
    texts = [str(item.get("text", "")).strip() for item in saved.get("thumbnail") or []]
    return [t for t in texts if t] or [str(title) for _at, title in saved.get("topics") or []][:3]


def moments(saved, video, folder=None, info=None):
    """The moments of the video worth looking at for a frame: those the AI chose for the
    thumbnail, a little after the start of each clip and chapter, and evenly across the
    video when there are few. Seconds of the video, without two closer than 5 seconds."""
    info = info or video_info(video)
    fps = float(info["fps"])
    parts = None
    if saved.get("on_timeline"):  # the AI's times are on the Rough Cut timeline
        parts, on_timeline = content.timeline_of(video, folder, info)
        parts = parts if on_timeline else None

    def in_video(seconds):
        return content.video_moment(parts, fps, seconds) if parts else seconds

    found = [in_video(float(item["time"])) for item in saved.get("thumbnail") or [] if item.get("time") is not None]
    found += [in_video(float(clip["start"]) + 3) for clip in saved.get("clips") or []]
    found += [in_video(float(at) + 5) for at, _title in saved.get("chapters") or []]
    duration = info["duration"]
    if len(found) < 2 * SHOWN:
        found += [duration * (n + 0.5) / (2 * SHOWN) for n in range(2 * SHOWN)]
    kept = []
    for moment in found:
        moment = min(max(moment, AROUND), max(duration - AROUND, 0))
        if all(abs(moment - other) >= 5 for other in kept):
            kept.append(moment)
    return kept


def sharpness(gray):
    """How sharp a picture is: the spread of its Laplacian (a blurred frame has little)."""
    g = gray.astype(np.float32)
    edges = 4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    return float(edges.var())


def judge(frames):
    """A score for each frame of a short run of frames (array of shape (n, h, w, 3)): sharp and
    still is good; a frame next to a cut or a flash scores nothing."""
    gray = frames.astype(np.float32).mean(axis=3)
    change = np.abs(np.diff(gray, axis=0)).mean(axis=(1, 2)) if len(gray) > 1 else np.zeros(0)
    scores = []
    for i in range(len(gray)):
        around = [change[j] for j in (i - 1, i) if 0 <= j < len(change)]
        motion = float(np.mean(around)) if around else 0.0
        if any(c > A_CUT for c in around):
            scores.append(0.0)
            continue
        light = float(gray[i].mean())
        score = np.sqrt(sharpness(gray[i])) / (1 + motion / 2)
        scores.append(score * (0.5 if light < 40 or light > 220 else 1.0))
    return scores


def look(video, moment, info):
    """The best frame around a moment: dict with "time", "score" and "picture" (a small image)."""
    from PIL import Image
    height = max(round(info["height"] * LOOK_WIDTH / info["width"] / 2) * 2, 2)
    start = max(moment - AROUND, 0)
    raw = run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{2 * AROUND:.3f}", "-i", str(video),
               "-vf", f"fps={LOOK_RATE},scale={LOOK_WIDTH}:{height},format=rgb24", "-f", "rawvideo", "-"])
    size = LOOK_WIDTH * height * 3
    frames = np.frombuffer(raw, np.uint8)[:len(raw) // size * size].reshape(-1, height, LOOK_WIDTH, 3)
    if not len(frames):
        return None
    scores = judge(frames)
    best = int(np.argmax(scores))
    return {"time": start + best / LOOK_RATE, "score": scores[best], "picture": Image.fromarray(frames[best])}


def find_frames(video, folder=None, saved=None, progress=None):
    """The SHOWN best frames of the video, the best first, at least APART seconds from each other."""
    video = Path(video)
    info = video_info(video)
    saved = saved if saved is not None else load(video, folder)
    looked = []
    places = moments(saved, video, folder, info)
    for n, moment in enumerate(places):
        if progress:
            progress(5 + 75 * n // len(places), _("Looking for good frames ({n} of {total})").format(
                n=n + 1, total=len(places)))
        found = look(video, moment, info)
        if found and found["score"] > 0:
            looked.append(found)
    chosen = []
    for frame in sorted(looked, key=lambda f: -f["score"]):
        if all(abs(frame["time"] - other["time"]) >= APART for other in chosen):
            chosen.append(frame)
        if len(chosen) == SHOWN:
            break
    if not chosen:
        raise DavarError(_("no usable frame was found in the video."))
    return chosen


def grab(video, seconds):
    """The frame of the video at `seconds`, at its full size."""
    from PIL import Image
    raw = run(["ffmpeg", "-v", "error", "-ss", f"{max(seconds, 0):.3f}", "-i", str(video), "-frames:v", "1",
               "-f", "image2pipe", "-c:v", "png", "-"])
    if not raw:
        raise DavarError(_("there is no frame at {time} in the video.").format(time=format_time(seconds)))
    return Image.open(io.BytesIO(raw)).convert("RGB")


def cover(image, width=WIDTH, height=HEIGHT):
    """The picture filling width x height, its middle kept."""
    from PIL import Image
    scale = max(width / image.width, height / image.height)
    resized = image.resize((max(round(image.width * scale), width), max(round(image.height * scale), height)),
                           Image.LANCZOS)
    left, top = (resized.width - width) // 2, (resized.height - height) // 2
    return resized.crop((left, top, left + width, top + height))


def calm_side(image):
    """The side of the picture with less detail, where the text hides less: "left" or "right"."""
    gray = np.asarray(image.convert("L").resize((320, 180)), np.float32)
    detail = np.abs(np.diff(gray, axis=1))
    third = detail.shape[1] * 4 // 10
    return "left" if detail[:, :third].mean() <= detail[:, -third:].mean() else "right"


def split_lines(words, count, width_of):
    """The words in `count` lines, split where the longest line is shortest."""
    if count <= 1 or len(words) <= 1:
        return [" ".join(words)]
    best = None
    for cut in range(1, len(words) - count + 2):
        rest = split_lines(words[cut:], count - 1, width_of)
        lines = [" ".join(words[:cut])] + rest
        longest = max(width_of(line) for line in lines)
        if best is None or longest < best[0]:
            best = (longest, lines)
    return best[1]


def draw(frame, text, colour=(227, 6, 19), logo=None, side=None):
    """The thumbnail: the frame filling the picture and darkened towards its bottom, where the
    text stands below the faces, in capitals in up to three lines with the last on a band of the
    colour, from the calmer side; the logo in the top corner of that side. Returns (image, side)."""
    from PIL import Image, ImageDraw
    image = cover(frame)
    side = side or calm_side(image)
    # the darkening: strongest at the bottom, gone above the lower half, and a little more on the text's side
    down = np.clip((np.linspace(0, 1, HEIGHT, dtype=np.float32) - 0.4) / 0.6, 0, 1) ** 1.3
    across = np.linspace(0, 1, WIDTH, dtype=np.float32)
    towards = 1 - (across if side == "left" else 1 - across) * 0.35
    alpha = (np.outer(down, towards) * 0.88 * 255).astype(np.uint8)
    shade = Image.fromarray(alpha, "L")
    image = Image.composite(Image.new("RGB", image.size, (0, 0, 0)), image, shade)
    canvas = ImageDraw.Draw(image)

    margin = round(WIDTH * 0.05)
    box_w, box_h = WIDTH - 2 * margin, round(HEIGHT * 0.46)
    words = topics.upper(" ".join(str(text).split())).split()
    if words:
        for size in range(150, 70, -4):
            font = topics._font("ExtraBold", size)
            lines = None
            for count in range(1, min(3, len(words)) + 1):
                tried = split_lines(words, count, lambda line: canvas.textlength(line, font=font))
                if (max(canvas.textlength(line, font=font) for line in tried) <= box_w
                        and count * size * 1.18 <= box_h):
                    lines = tried
                    break
            if lines:
                break
        else:  # even the smallest size is too large: the words are shortened to fit
            font, last = topics._fit(canvas, " ".join(words), "ExtraBold", 72, box_w * 3, 72)
            lines = split_lines(last.split(), 3, lambda line: canvas.textlength(line, font=font))
        step = round(size * 1.18)
        top = HEIGHT - round(HEIGHT * 0.07) - step * len(lines)
        x, anchor = (margin, "lm") if side == "left" else (WIDTH - margin, "rm")
        for n, line in enumerate(lines):
            y = top + step * n + step // 2
            if n == len(lines) - 1:  # the last line stands on a band of the colour
                left, upper, right, lower = canvas.textbbox((x, y), line, font=font, anchor=anchor)
                pad = round(size * 0.18)
                canvas.rectangle((left - pad, upper - pad, right + pad, lower + pad), fill=colour)
                canvas.text((x, y), line, font=font, fill=(255, 255, 255), anchor=anchor)
            else:
                canvas.text((x, y), line, font=font, fill=(255, 255, 255), anchor=anchor,
                            stroke_width=max(size // 16, 3), stroke_fill=(0, 0, 0))
    if logo:
        try:
            mark = Image.open(logo).convert("RGBA")
        except OSError:
            raise DavarError(_("the logo could not be opened: {path}").format(path=logo))
        shown_w = round(WIDTH * 0.2)
        mark = mark.resize((shown_w, max(round(mark.height * shown_w / mark.width), 1)), Image.LANCZOS)
        place = (margin, round(HEIGHT * 0.06)) if side == "left" else (WIDTH - margin - shown_w, round(HEIGHT * 0.06))
        image.paste(mark, place, mark)
    return image, side


def save_jpeg(image, path):
    """Save as JPEG, at a lower quality step by step until it is small enough for YouTube; returns its size."""
    for quality in range(92, 55, -6):
        data = io.BytesIO()
        image.save(data, "JPEG", quality=quality, optimize=True)
        if data.tell() <= MOST_BYTES:
            break
    Path(path).write_bytes(data.getvalue())
    return data.tell()


def subtitle_file(video, folder=None, on_timeline=True):
    """The subtitle file to upload: the one of the Rough Cut timeline when the texts follow it."""
    video = Path(video)
    target = Path(folder) if folder else video.parent
    names = ([video.stem + "_cut.srt"] if on_timeline else []) + [video.stem + ".srt"]
    for place in (target, video.parent):
        for name in names:
            if (place / name).is_file():
                return place / name
    return None


def check(title, description, tags, chapters, subtitles, size):
    """What YouTube would refuse or ignore: a list of warnings, empty when all is well."""
    warnings = []
    if not title:
        warnings.append(_("There is no title."))
    elif len(title) > TITLE_MOST:
        warnings.append(_("The title is {n} characters long; YouTube takes at most {most}.").format(
            n=len(title), most=TITLE_MOST))
    if len(description) > DESCRIPTION_MOST:
        warnings.append(_("The description is {n} characters long; YouTube takes at most {most}.").format(
            n=len(description), most=DESCRIPTION_MOST))
    if any(mark in title + description for mark in "<>"):
        warnings.append(_("YouTube does not accept < or > in the title or the description."))
    tag_length = len(",".join(tags)) + 2 * sum(1 for tag in tags if " " in tag)  # YouTube quotes tags with spaces
    if tag_length > TAGS_MOST:
        warnings.append(_("The tags are {n} characters together; YouTube takes at most {most}.").format(
            n=tag_length, most=TAGS_MOST))
    if 0 < len(chapters) < content.FEWEST_CHAPTERS or (chapters and chapters[0][0] != 0):
        warnings.append(_("YouTube shows chapters only when there are at least three and the first is at 0:00."))
    if subtitles is None:
        warnings.append(_("No subtitle file was found: tick Subtitles on the Transcribe page, or run Rough Cut, "
                          "which writes the subtitles of the cut."))
    if size > MOST_BYTES:
        warnings.append(_("The thumbnail is larger than 2 MB; YouTube will refuse it."))
    return warnings


def write_sheet(path, title, description, chapters, tags, subtitles, thumbnail, warnings, language="tr",
                on_timeline=True):
    words = SHEET.get(language, SHEET["en"])
    texts = content.wording(language)["texts"]
    out = [words["title"], title, "", words["description"], description]  # the description holds the chapters
    out += ["", words["tags"], ", ".join(tags), "",
            words["subtitles"], str(subtitles) if subtitles else words["none"], "",
            words["thumbnail"], str(thumbnail), "", words["checks"]]
    out += [f"- {warning}" for warning in warnings] or [_("Everything is within YouTube's limits.")]
    if on_timeline and chapters:
        out += ["", texts["timeline_note"]]
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8")


def full_description(saved, language="tr"):
    """The description with its chapters, as it goes into YouTube."""
    chapters = [(float(at), str(name)) for at, name in saved.get("chapters") or []]
    text = str(saved.get("description") or "").strip()
    if chapters:
        text += "\n\n" + content.wording(language)["texts"]["chapters"] + "\n" + "\n".join(
            f"{content.clock(at)} {name}" for at, name in chapters)
    return text, chapters


def make(video, folder=None, text="", title="", moment=None, frames=None, colour="#E30613", logo=None,
         language="tr", progress=None):
    """Draw the thumbnail and write the upload sheet. `moment` is the second of the video to take the
    frame from; without it the best of `frames` (found when not given) is taken."""
    def step(percent, message):
        if progress:
            progress(percent, message)

    import titles
    video = Path(video)
    target = Path(folder) if folder else video.parent
    saved = load(video, folder)
    if moment is None:
        frames = frames or find_frames(video, folder, saved, progress)
        moment = frames[0]["time"]
    text = text.strip() or next(iter(suggestions(saved)), "")
    title = title.strip() or next(iter(saved.get("titles") or []), "")
    step(85, _("Drawing the thumbnail"))
    image, side = draw(grab(video, moment), text, titles.parse_colour(colour), logo or None)
    thumbnail = target / (video.stem + "_thumbnail.jpg")
    size = save_jpeg(image, thumbnail)
    step(95, _("Writing the upload sheet"))
    on_timeline = bool(saved.get("on_timeline"))
    description, chapters = full_description(saved, language)
    tags = [str(tag) for tag in saved.get("tags") or []]
    subtitles = subtitle_file(video, folder, on_timeline)
    warnings = check(title, description, tags, chapters, subtitles, size)
    sheet = target / (video.stem + "_publish.txt")
    write_sheet(sheet, title, description, chapters, tags, subtitles, thumbnail, warnings, language, on_timeline)
    step(100, _("Finished"))
    return {"output": sheet, "sheet": sheet, "thumbnail": thumbnail, "bytes": size, "moment": moment,
            "text": text, "title": title, "side": side, "frames": frames, "warnings": warnings,
            "subtitles": subtitles}


def report(r):
    lines = [_("Thumbnail    : {path} ({kb} KB), the frame at {time}").format(
                 path=r["thumbnail"], kb=r["bytes"] // 1024, time=format_time(r["moment"])),
             _("Its text     : {text}").format(text=r["text"] or "-"),
             _("Upload sheet : {path}").format(path=r["sheet"]),
             _("Title        : {title}").format(title=r["title"] or "-")]
    if r["warnings"]:
        lines += [_("Check before uploading:")] + [f"  - {warning}" for warning in r["warnings"]]
    else:
        lines.append(_("Everything is within YouTube's limits."))
    lines.append(_("In YouTube Studio: paste the title, the description and the tags from the sheet, upload "
                   "the thumbnail and, under Subtitles, the subtitle file."))
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Draw the YouTube thumbnail and write the upload sheet.")
    p.add_argument("video", type=Path, help="path of the video file")
    p.add_argument("--at", default=None, help="the time in the video to take the frame from (default: the best)")
    p.add_argument("--text", default="", help="the text of the thumbnail (default: the first suggestion)")
    p.add_argument("--title", default="", help="the title (default: the first suggestion)")
    p.add_argument("--logo", default=None, help="a logo for the corner of the thumbnail")
    p.add_argument("--colour", default="#E30613", help="the colour of the band under the text")
    a = p.parse_args()
    try:
        import transcript
        saved = transcript.load(a.video)
        print(report(make(a.video, text=a.text, title=a.title, moment=parse_time(a.at) if a.at else None,
                          colour=a.colour, logo=a.logo, language=saved.get("language", "tr") if saved else "tr")))
    except DavarError as e:
        sys.exit(_("ERROR: {message}").format(message=e))


if __name__ == "__main__":
    main()
