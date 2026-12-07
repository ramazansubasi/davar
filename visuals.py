"""davar visuals - pictures cut in where the talk names something that can be shown.

Two steps. First an AI (Claude Code, or a chat the prompt is pasted into) reads the transcript,
with its times on the Rough Cut timeline, and lists the places, people, documents, institutions
and events named in it that a picture could show, each with the words said and what to look
for (<video>_visuals.txt and .json), and a folder is made for the pictures (<video>_visuals).
Then each picture put there, named by the number of its suggestion (03.jpg, 03 town hall.png),
becomes a short full-screen clip with a slow zoom, of the size and frame rate of the video, and
goes onto the Rough Cut timeline at the moment the thing is named, on a track below the titles
and the logo. A picture of another shape (a portrait document, a logo) is shown over a blurred,
darkened copy of itself. Running Rough Cut or Titles again keeps them.

    python visuals.py "talk.mp4" --claude      # asks Claude Code for the suggestions (--codex: Codex)
    python visuals.py "talk.mp4" --place       # places the pictures found in the folder
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import content
import roughcut
from common import NO_WINDOW, DavarError, format_time, parse_time, video_info
from i18n import _

SECONDS = 5.0  # on screen by default
ZOOM = 1.06  # the picture grows to this size while it is shown
GAP = 0.5  # seconds kept between two pictures
LOOK_AHEAD = 22.0  # seconds after the time of a line in which its words are looked for
PREFIX = "visual_"  # the clips' names start with this; the timeline tells them from the titles by it
PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp")
FOOTAGE = (".mp4", ".mov", ".mkv", ".avi", ".m4v", ".mts", ".webm")  # placed as it is, without its sound
KINDS = ("place", "person", "document", "institution", "event")
# full screen; in a box on the side of whoever is not speaking, so that the speaker is still seen;
# or in a box on the right or the left
PLACEMENTS = ("full", "beside", "right", "left")
BOX = 0.44  # width of the box, as a share of the picture's
FADE = 0.25  # seconds the box takes to appear and to go

WORDING = {
    "tr": {
        "prompt": """Aşağıda bir YouTube videosunun dökümü var. Her satırın başındaki [dakika:saniye] o satırın videodaki zamanıdır.
{context}
Kurgucu, konuşmada adı geçen ve gösterilebilecek şeylerin görsellerini araya koyacak. Dökümde adı geçen yerleri, kişileri, belgeleri, kurumları ve olayları listele. YALNIZCA aşağıdaki biçimde, tek bir JSON nesnesi olarak cevap ver; öncesine ya da sonrasına açıklama yazma.

{{
  "visuals": [{{"time": "12:30", "kind": "place", "subject": "Tuzla Belediyesi binası", "said": "belediye binasının önünde", "search": "Tuzla Belediyesi hizmet binası fotoğrafı"}}]
}}

Kurallar:
- "kind" şunlardan biri: place (yer), person (kişi), document (belge, rapor, karar, haber), institution (kurum, parti, şirket), event (olay).
- Yalnızca adıyla anılan, somut ve görüntüsü bulunabilecek şeyler. Soyut kavramları alma.
- Stüdyodaki konuşmacıları alma{studio}.
- "time", o şeyin adının geçtiği satırın zamanıdır; dökümdeki satır zamanlarından seç.
- "said", dökümde o şeyin adının geçtiği sözcükler, olduğu gibi, 2-6 sözcük.
- "search", kurgucunun görseli bulmak için arayacağı kısa tarif.
- 8-25 öneri; en çok 90 saniyede bir. Aynı şey birkaç kez anılıyorsa ilkini al.
- Dökümde yanlış yazılmış özel adları "subject" ve "search" içinde doğru yazımıyla kullan.
- Bilgi uydurma; yalnızca dökümde söylenenlere dayan.

Döküm:
""",
        "studio": ": {names}",
        "list": {"title": "GÖRSEL MALZEME ÖNERİLERİ", "said": "Söylenen", "search": "Aranacak",
                 "folder": "Görselleri şu klasöre önerinin numarasıyla koy (03.jpg ya da 03 belediye.png):",
                 "kinds": {"place": "yer", "person": "kişi", "document": "belge", "institution": "kurum",
                           "event": "olay"}},
    },
    "en": {
        "prompt": """Below is the transcript of a YouTube video. The [minute:second] at the start of each line is its time in the video.
{context}
The editor will cut in pictures of what is named in the talk and can be shown. List the places, people, documents, institutions and events named in the transcript. Answer ONLY in the form below, as one JSON object, with no explanation before or after it.

{{
  "visuals": [{{"time": "12:30", "kind": "place", "subject": "the town hall", "said": "in front of the town hall", "search": "photo of the town hall building"}}]
}}

Rules:
- "kind" is one of: place, person, document (a report, a decision, a news story), institution (an authority, a party, a company), event.
- Only concrete things named in the talk whose picture can be found. No abstract ideas.
- Leave out the speakers in the studio{studio}.
- "time" is the time of the line in which the thing is named; take it from the times of the transcript lines.
- "said" is the words of the transcript in which the thing is named, as they are, 2-6 words.
- "search" is a short description of what the editor should look for.
- 8-25 suggestions; at most one every 90 seconds. When a thing is named several times, take the first.
- Where the transcript misspells proper names, use the right spelling in "subject" and "search".
- Do not invent anything; rely only on what is said in the transcript.

Transcript:
""",
        "studio": ": {names}",
        "list": {"title": "VISUAL ASSET SUGGESTIONS", "said": "Said", "search": "Look for",
                 "folder": "Put the pictures in this folder, named by the number of the suggestion (03.jpg or 03 town hall.png):",
                 "kinds": {kind: kind for kind in KINDS}},
    },
}


def wording(language):
    return WORDING.get(language, WORDING["en"])


def paths(video, folder=None):
    """Where the files of a video's visuals are: prompt, suggestions (json), list (txt) and the pictures' folder."""
    video = Path(video)
    target = Path(folder) if folder else video.parent
    return {"prompt": target / (video.stem + "_visuals_prompt.txt"), "json": target / (video.stem + "_visuals.json"),
            "list": target / (video.stem + "_visuals.txt"), "pictures": target / (video.stem + "_visuals")}


def prepare(video, words, folder=None, language="tr", people=(), notes="", progress=None):
    """Write the prompt (<video>_visuals_prompt.txt) and return it. `people` are (name, title) pairs."""
    if not words:
        raise DavarError(_("run Transcribe first; the suggestions are made from the transcript."))
    if progress:
        progress(50, _("Writing the prompt"))
    video = Path(video)
    info = video_info(video)
    fps = float(info["fps"])
    parts, on_timeline = content.timeline_of(video, folder, info)
    lines = content.transcript_lines(words, parts, fps, language=language)
    length = sum(end - start for start, end in parts) / fps
    words_of = wording(language)
    labels = content.wording(language)["context"]
    people = [(name, title) for name, title in people if name]  # a speaker whose name is not shown is left out
    names = ", ".join(name for name, _title in people)
    context = [f"{labels['length']}: {content.clock(length)}"]
    if people:
        context.append(f"{labels['people']}: " + ", ".join(f"{name} ({title})" if title else name
                                                          for name, title in people))
    if notes.strip():
        context.append(f"{labels['notes']}: {notes.strip()}")
    prompt = words_of["prompt"].format(
        context=("\n" + "\n".join(context) + "\n") if context else "",
        studio=words_of["studio"].format(names=names) if names else "")
    prompt += "\n".join(f"[{content.clock(at)}] {text}" for at, _name, text in lines) + "\n"
    output = paths(video, folder)["prompt"]
    output.write_text(prompt, encoding="utf-8")
    return {"prompt": prompt, "prompt_file": output, "lines": len(lines), "on_timeline": on_timeline,
            "characters": len(prompt)}


def snap(at, said, timeline_words):
    """The moment the words `said` begin, looked for from a little before the time of their line
    `at` to LOOK_AHEAD after it; `at` itself when they are not found. Times on the timeline."""
    wanted = [roughcut.plain(w) for w in str(said).split() if roughcut.plain(w)][:3]
    if not wanted:
        return at
    near = [(roughcut.plain(text), start) for text, start, _end in timeline_words if at - 2 <= start <= at + LOOK_AHEAD]
    for i in range(len(near)):
        here = [text for text, _start in near[i:i + len(wanted)]]
        if len(here) == len(wanted) and all(h.startswith(w[:max(len(w) - 2, 3)]) or w.startswith(h[:max(len(h) - 2, 3)])
                                            for h, w in zip(here, wanted) if h and w):
            return near[i][1]
    return at


def parse_answer(text, length, timeline_words=()):
    """Read the AI's answer: the suggestions in the order of their times on the timeline, each a dict
    with number, time, kind, subject, said and search."""
    found = re.search(r"\{.*\}", text or "", re.S)
    try:
        answer = json.loads(found.group(0)) if found else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict) or not isinstance(answer.get("visuals"), list):
        raise DavarError(_("the answer could not be read. Paste the whole answer of the AI chat; it should be "
                           "one block that starts with {{ and ends with }}."))
    suggestions = []
    for item in answer["visuals"]:
        if not isinstance(item, dict) or not str(item.get("subject", "")).strip():
            continue
        try:
            at = content._time(item.get("time"))
        except DavarError:
            continue
        if not 0 <= at < length:
            continue
        said = str(item.get("said", "")).strip()
        kind = str(item.get("kind", "")).strip().lower()
        suggestions.append({"time": snap(at, said, timeline_words), "kind": kind if kind in KINDS else "",
                            "subject": str(item["subject"]).strip(), "said": said,
                            "search": str(item.get("search", "")).strip()})
    suggestions.sort(key=lambda s: s["time"])
    for n, suggestion in enumerate(suggestions, 1):
        suggestion["number"] = n
    return suggestions


def write_list(path, suggestions, pictures, language="tr"):
    words = wording(language)["list"]
    out = [words["title"], ""]
    for s in suggestions:
        kind = words["kinds"].get(s["kind"], s["kind"])
        out += [f"{s['number']:02d}  {content.clock(s['time'])}  {s['subject']}" + (f"  ({kind})" if kind else "")]
        if s["said"]:
            out.append(f"    {words['said']}: “{s['said']}”")
        if s["search"]:
            out.append(f"    {words['search']}: {s['search']}")
        out.append("")
    out += [words["folder"], str(pictures)]
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8")


def finish(video, answer_text, words=None, folder=None, language="tr"):
    """Read the answer and write the suggestions (<video>_visuals.json and .txt); make the pictures' folder."""
    video = Path(video)
    info = video_info(video)
    fps = float(info["fps"])
    parts, on_timeline = content.timeline_of(video, folder, info)
    length = sum(end - start for start, end in parts) / fps
    spoken = roughcut.timeline_words(words or [], parts, fps)
    suggestions = parse_answer(answer_text, length, spoken)
    where = paths(video, folder)
    where["pictures"].mkdir(exist_ok=True)
    where["json"].write_text(json.dumps({"on_timeline": on_timeline, "visuals": suggestions}, ensure_ascii=False,
                                        indent=2), encoding="utf-8")
    write_list(where["list"], suggestions, where["pictures"], language)
    return {"suggestions": suggestions, "list": where["list"], "pictures": where["pictures"],
            "on_timeline": on_timeline}


def load(video, folder=None):
    """The suggestions written for the video, or [] when there are none."""
    path = paths(video, folder)["json"]
    if not path.is_file():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("visuals") or []
    except (ValueError, AttributeError):
        raise DavarError(_("{path} could not be read; ask for the suggestions again.").format(path=path))


def picture_for(number, folder):
    """The picture or footage put in the folder for suggestion `number` (03.jpg, 3.png,
    03 town hall.mp4), or None."""
    folder = Path(folder)
    if not folder.is_dir():
        return None
    for path in sorted(folder.iterdir()):
        match = re.match(r"(\d+)(\D|$)", path.stem)
        if path.suffix.lower() in PICTURES + FOOTAGE and match and int(match.group(1)) == number:
            return path
    return None


def parse_rows(rows, folder):
    """Lines "time | picture | subject" as dicts with time, picture (a path, None when not found yet),
    subject and number. The picture is the number of a suggestion or the path of a file."""
    found = []
    for row in rows:
        fields = [field.strip() for field in row.split("|")]
        if not any(fields):
            continue
        if len(fields) < 2 or not fields[1]:
            raise DavarError(_("could not read the line “{line}”. It reads: time | picture | subject").format(
                line=row.strip()))
        at = parse_time(fields[0])
        number = int(fields[1]) if fields[1].isdigit() else None
        picture = picture_for(number, folder) if number is not None else Path(fields[1].strip('"'))
        if picture is not None and not picture.is_file():
            picture = None
        found.append({"time": at, "picture": picture, "number": number,
                      "subject": fields[2] if len(fields) > 2 else "", "row": row.strip()})
    return sorted(found, key=lambda item: item["time"])


def suggestion_rows(suggestions):
    return "\n".join(f"{content.clock(s['time'])} | {s['number']:02d} | {s['subject']}" for s in suggestions)


def plan(times, length, total, gap=GAP):
    """When each picture starts on the timeline: at its time, or after the previous one has ended;
    None for one that would run past the end."""
    starts, previous_end = [], -1.0
    for moment in times:
        start = max(moment, previous_end + gap)
        if start + length > total:
            starts.append(None)
            continue
        starts.append(start)
        previous_end = start + length
    return starts


def framed(picture, width, height):
    """The picture filling width x height when its shape is near the video's; otherwise fitted whole
    over a blurred, darkened copy of itself filling the frame."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    image = ImageOps.exif_transpose(Image.open(picture))
    image = image.convert("RGBA")
    flat = Image.new("RGB", image.size, (20, 20, 20))
    flat.paste(image, (0, 0), image)  # a transparent picture stands on a dark ground
    shape = flat.width / flat.height
    if 0.85 * width / height <= shape <= 1.15 * width / height:
        return ImageOps.fit(flat, (width, height), Image.LANCZOS)
    ground = ImageOps.fit(flat, (width, height), Image.LANCZOS).filter(ImageFilter.GaussianBlur(width / 40))
    ground = ImageEnhance.Brightness(ground).enhance(0.45)
    scale = min(width * 0.92 / flat.width, height * 0.92 / flat.height)
    shown = flat.resize((max(round(flat.width * scale), 1), max(round(flat.height * scale), 1)), Image.LANCZOS)
    if image.mode == "RGBA" and image.getextrema()[3][0] < 255:  # keep the transparent parts transparent
        mask = image.getchannel("A").resize(shown.size, Image.LANCZOS)
        ground.paste(shown, ((width - shown.width) // 2, (height - shown.height) // 2), mask)
    else:
        ground.paste(shown, ((width - shown.width) // 2, (height - shown.height) // 2))
    return ground


def render(picture, output, info, seconds=SECONDS, zoom=ZOOM):
    """A clip of the picture with a slow zoom, of the video's size and frame rate, without sound."""
    from PIL import Image
    width, height, fps = info["width"], info["height"], info["fps"]
    frames = max(round(seconds * float(fps)), 1)
    base = framed(picture, width, height)
    command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
               "-framerate", f"{fps.numerator}/{fps.denominator}", "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)]
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    except FileNotFoundError:
        raise DavarError(_("{tool} was not found. ffmpeg must be installed and on PATH.").format(tool="ffmpeg"))
    try:
        for n in range(frames):
            scale = 1 + (zoom - 1) * n / max(frames - 1, 1)
            w, h = width / scale, height / scale  # the part of the picture shown, by fractions of a pixel
            box = ((width - w) / 2, (height - h) / 2, (width + w) / 2, (height + h) / 2)
            process.stdin.write(base.resize((width, height), Image.BICUBIC, box=box).tobytes())
        process.stdin.close()
    except OSError:
        pass
    errors = process.stderr.read().decode("utf-8", "replace")
    if process.wait() != 0:
        raise DavarError(_("{tool} failed:").format(tool="ffmpeg") + "\n" + errors.strip())
    return frames


def box_layout(width, height, side):
    """Where the box stands: (left, top, box width, box height), 16:9, above the lower-third zone."""
    box_w = round(width * BOX) // 2 * 2
    box_h = round(box_w * 9 / 16) // 2 * 2
    margin = round(width * 0.04)
    left = width - margin - box_w if side == "right" else margin
    return left, round(height * 0.12), box_w, box_h


def render_box(picture, output, info, seconds=SECONDS, zoom=ZOOM, side="right"):
    """A transparent clip of the video's size with the picture in a white-edged box on one side,
    slowly zooming inside it, fading in and out (ProRes 4444, as the titles)."""
    from PIL import Image, ImageDraw, ImageFilter
    width, height, fps = info["width"], info["height"], info["fps"]
    frames = max(round(seconds * float(fps)), 1)
    left, top, box_w, box_h = box_layout(width, height, side)
    edge = max(round(width / 320), 2)
    inner = framed(picture, box_w, box_h)
    still = Image.new("RGBA", (width, height), (0, 0, 0, 0))  # the shadow and the white edge, drawn once
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rectangle((left - edge + 8, top - edge + 10, left + box_w + edge + 8, top + box_h + edge + 10),
                                     fill=(0, 0, 0, 120))
    still.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(width / 160)))
    ImageDraw.Draw(still).rectangle((left - edge, top - edge, left + box_w + edge - 1, top + box_h + edge - 1),
                                    fill=(255, 255, 255, 255))
    command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{width}x{height}",
               "-framerate", f"{fps.numerator}/{fps.denominator}", "-i", "-", "-c:v", "prores_ks", "-profile:v",
               "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0", "-an", str(output)]
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    except FileNotFoundError:
        raise DavarError(_("{tool} was not found. ffmpeg must be installed and on PATH.").format(tool="ffmpeg"))
    fade = max(round(FADE * float(fps)), 1)
    try:
        for n in range(frames):
            scale = 1 + (zoom - 1) * n / max(frames - 1, 1)
            w, h = box_w / scale, box_h / scale
            shown = inner.resize((box_w, box_h), Image.BICUBIC,
                                 box=((box_w - w) / 2, (box_h - h) / 2, (box_w + w) / 2, (box_h + h) / 2))
            frame = still.copy()
            frame.paste(shown, (left, top))
            seen = min(1.0, (n + 1) / fade, (frames - n) / fade)
            if seen < 1.0:
                frame.putalpha(frame.getchannel("A").point(lambda a, seen=seen: round(a * seen)))
            process.stdin.write(frame.tobytes())
        process.stdin.close()
    except OSError:
        pass
    errors = process.stderr.read().decode("utf-8", "replace")
    if process.wait() != 0:
        raise DavarError(_("{tool} failed:").format(tool="ffmpeg") + "\n" + errors.strip())
    return frames


def footage_info(path):
    """What the timeline needs of a piece of footage: its size, frame rate, start timecode and
    length. Footage without sound will do, unlike a video for the other workflows."""
    from fractions import Fraction
    from common import STANDARD_FPS, run, start_timecode
    data = json.loads(run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format",
                            str(path)]))
    stream = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if stream is None:
        raise DavarError(_("{name} has no picture.").format(name=Path(path).name))
    rate = Fraction(stream.get("avg_frame_rate") or "0/1") if not str(stream.get("avg_frame_rate", "0/0")).endswith(
        "/0") else Fraction(stream["r_frame_rate"])
    rate = min(STANDARD_FPS, key=lambda f: abs(f - rate)) if rate else Fraction(25)
    duration = float(stream.get("duration") or data["format"]["duration"])
    return {"width": int(stream["width"]), "height": int(stream["height"]), "fps": rate,
            "timecode": start_timecode(data, rate), "frames": int(duration * rate)}


def slug(text):
    """A short file name made of a subject: Tuzla Belediyesi → tuzla_belediyesi."""
    text = str(text).replace("İ", "i").replace("I", "ı").lower().translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:40] or "picture"


def box_sides(video, moments, words, info, language="tr"):
    """For each moment (seconds of the video), the side for the box: away from whoever speaks
    then, as told by the transcript and where each sits in the picture (see clips.find_places);
    "right" where that cannot be told."""
    import clips
    import speakers
    if not words:
        return ["right"] * len(moments)
    turns = speakers.who_speaks(video, words, 2, language)
    places = clips.find_places(video, turns, 0.0, info["duration"], info) or {}
    sides = []
    for moment in moments:
        who = next((w for a, b, w in turns if a <= moment < b), None)
        where = places.get(who)
        sides.append("right" if where is None or where < 0.5 else "left")
    return sides


def place(video, rows, folder=None, seconds=SECONDS, zoom=ZOOM, placement="full", words=None, language="tr",
          progress=None):
    """Make a clip of each picture of `rows` (see parse_rows) that is there and put them on the Rough
    Cut timeline of the video (or on a timeline of the whole video when it has none), replacing the
    pictures placed before; the titles, the logo and the markers stay. `placement` is one of
    PLACEMENTS: full screen, or in a box, on the listener's side ("beside", which needs the
    transcript as `words`) or on the right or the left."""
    if placement not in PLACEMENTS:
        raise DavarError(_("the placement can be: {choices}").format(choices=", ".join(PLACEMENTS)))
    video = Path(video)
    target = Path(folder) if folder else video.parent
    info = video_info(video)
    fps = float(info["fps"])
    items = parse_rows(rows, paths(video, folder)["pictures"])
    cut = target / (video.stem + "_cut.fcpxml")
    known = roughcut.read_timeline(cut, video, info)
    output, label = (cut, "cut") if known else (target / (video.stem + "_titles.fcpxml"), "titles")
    if known is None:
        earlier = roughcut.read_timeline(output, video, info)
        known = {"parts": [(0, info["frames"])], "overlays": earlier["overlays"] if earlier else [],
                 "framings": None, "still": earlier["still"] if earlier else None,
                 "markers": earlier["markers"] if earlier else []}
    parts = known["parts"]
    total = sum(end - start for start, end in parts) / fps
    ready = [item for item in items if item["picture"] is not None]
    waiting = [item for item in items if item["picture"] is None]
    overlays = [o for o in known["overlays"] if not roughcut.is_visual(o) and o["path"].is_file()]
    placed, missed = [], []
    starts = plan([item["time"] for item in ready], seconds, total)
    sides = [placement] * len(ready)
    if placement == "beside" and ready:
        if progress:
            progress(3, _("Watching where the speakers sit"))
        sides = box_sides(video, [content.video_moment(parts, fps, s) if s is not None else 0.0 for s in starts],
                          words, info, language)
    for n, (item, start, side) in enumerate(zip(ready, starts, sides)):
        if start is None:
            missed.append(item)
            continue
        if progress:
            progress(5 + 85 * n // max(len(ready), 1), _("Making the picture clips ({n} of {total})").format(
                n=n + 1, total=len(ready)))
        at = round(content.video_moment(parts, fps, start) * fps)
        if item["picture"].suffix.lower() in FOOTAGE:  # footage is placed as it is, from its start
            footage = footage_info(item["picture"])
            frames = min(round(seconds * fps), round(footage["frames"] / float(footage["fps"]) * fps))
            overlays.append({"path": item["picture"], "at": at, "frames": frames, "source": 0.0,
                             "camera": footage, "visual": True})
            placed.append({**item, "timeline": start, "clip": item["picture"]})
            continue
        name = f"{PREFIX}{item['number'] or n + 1:02d}_{slug(item['subject'] or item['picture'].stem)}"
        if placement == "full":
            clip = target / (name + ".mp4")
            frames = render(item["picture"], clip, info, seconds, zoom)
        else:
            clip = target / (name + ".mov")
            frames = render_box(item["picture"], clip, info, seconds, zoom, side)
        overlays.append({"path": clip, "at": at, "frames": frames})
        placed.append({**item, "timeline": start, "clip": clip})
    if progress:
        progress(95, _("Writing the timeline"))
    roughcut.write_fcpxml(output, video, info, parts, label=label, overlays=overlays, framings=known["framings"],
                          still=known["still"], markers=known["markers"])
    if progress:
        progress(100, _("Finished"))
    return {"timeline": output, "in_cut": label == "cut", "placed": placed, "missed": missed, "waiting": waiting}


def report_suggestions(r):
    lines = [_("Suggestions  : {n}, listed in {path}").format(n=len(r["suggestions"]), path=r["list"]),
             _("Pictures go in: {path}").format(path=r["pictures"]),
             _("Name each picture by the number of its suggestion (03.jpg or 03 town hall.png) and press Start "
               "again to put them on the timeline.")]
    return "\n".join(lines)


def report_placed(r):
    lines = [_("Pictures placed: {n}").format(n=len(r["placed"]))]
    for item in r["placed"]:
        lines.append(f"  {content.clock(item['timeline'])}  {item['subject'] or item['picture'].name}")
    if r["waiting"]:
        lines.append(_("Waiting for a picture: {list}").format(
            list=", ".join(f"{item['number']:02d}" if item["number"] else item["row"] for item in r["waiting"])))
    if r["missed"]:
        lines.append(_("Did not fit before the end: {list}").format(
            list=", ".join(item["subject"] or item["picture"].name for item in r["missed"])))
    lines += [_("Placed on the Rough Cut timeline, on a track below the titles and the logo.") if r["in_cut"]
              else _("No Rough Cut timeline was found for this video, so a timeline of the whole video was written."),
              _("Timeline written: {path}").format(path=r["timeline"]),
              _("In Resolve: File → Import → Timeline…")]
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Suggest pictures to cut in, and place them on the timeline.")
    p.add_argument("video", type=Path, help="path of the video file")
    p.add_argument("--claude", action="store_true", help="ask Claude Code, installed on this computer, for the suggestions")
    p.add_argument("--codex", action="store_true", help="ask Codex, installed on this computer, for the suggestions")
    p.add_argument("--answer", type=Path, default=None, help="a file holding the AI chat's answer")
    p.add_argument("--place", action="store_true", help="place the pictures found in the folder")
    p.add_argument("--seconds", type=float, default=SECONDS, help="how long each picture is shown")
    a = p.parse_args()
    try:
        import transcript
        saved = transcript.load(a.video)
        language = saved.get("language", "tr") if saved else "tr"
        words = saved["words"] if saved else None
        if a.place:
            rows = suggestion_rows(load(a.video)).splitlines()
            print(report_placed(place(a.video, rows, seconds=a.seconds)))
        elif a.answer or a.claude or a.codex:
            if a.answer:
                answer = a.answer.read_text(encoding="utf-8")
            else:
                import ai
                answer = ai.ask(prepare(a.video, words, language=language)["prompt"], "codex" if a.codex else "claude")
            print(report_suggestions(finish(a.video, answer, words, language=language)))
        else:
            written = prepare(a.video, words, language=language)
            print(_("Prompt written: {path} ({lines} lines, {characters} characters)").format(
                path=written["prompt_file"], lines=written["lines"], characters=written["characters"]))
    except DavarError as e:
        sys.exit(_("ERROR: {message}").format(message=e))


if __name__ == "__main__":
    main()
