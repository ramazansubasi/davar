"""davar multicam - cuts to the camera of whoever is speaking.

The video chosen at the top is the main camera: its sound is the programme's sound and its
picture is shown whenever no other camera is. Each other camera is a file of its own, filmed
at the same time and showing one speaker (or a wide shot). Davar finds where each file
belongs in the main video by its sound, as Audio does for a separate recorder, works out who
speaks when from the transcript (and the two microphones, when each speaker has one), and
cuts:

- to the camera of whoever speaks, a little before they begin;
- not for a short reply, and never to a shot too short to see;
- back to the main camera now and then during a long answer, for a few seconds.

The other cameras go onto the Rough Cut timeline (or a timeline of the whole video when it has
none) on the track right above the video, picture only: in Resolve, deleting one of them
shows the main camera again. The titles, the pictures of Visual Assets and the logo stay above
them. Making the edit again replaces only the cameras.

    python multicam.py "wide.mp4" "close_1.mp4=1" "close_2.mp4=2"
"""

import argparse
import sys
from pathlib import Path

import audio
import roughcut
import speakers
from common import DavarError, format_time, video_info
from i18n import _

SHORTEST = 2.5  # seconds: a shot shorter than this is joined to the one before it
REPLY = 1.5  # seconds: a turn shorter than this ("yes", "of course") does not cut
LONGEST = 20.0  # seconds on one speaker's camera before a look at the main camera
BREAK = 4.0  # seconds of the main camera then
LEAD = 0.15  # seconds the cut comes before the speaker starts
OPENING = 5.0  # seconds showing everyone at the start
ENDING = 3.0  # and at the end
REACTION = 2.5  # seconds on the listener's camera, every other look away from a long answer
WIDE = "wide"
FILL = "fill"  # a camera's size: enlarged until its picture fills the frame  # the role of a camera that shows everyone


def timeline_turns(turns, parts, fps):
    """The turns (start, end, speaker; seconds of the video) as they fall on the timeline made of
    `parts`: the pieces that were cut away are gone, and what is left of a turn is kept."""
    found, position = [], 0.0
    for start, end in parts:
        a, b = start / fps, end / fps
        for t0, t1, who in turns:
            s, e = max(t0, a), min(t1, b)
            if e > s:
                found.append([position + s - a, position + e - a, who])
        position += b - a
    found.sort()
    joined = []
    for turn in found:  # the same speaker on both sides of a cut is one turn
        if joined and joined[-1][2] == turn[2] and turn[0] - joined[-1][1] < 1.0:
            joined[-1][1] = max(joined[-1][1], turn[1])
        else:
            joined.append(turn)
    return [tuple(turn) for turn in joined]


def plan_shots(turns, roles, total, shortest=SHORTEST, reply=REPLY, longest=LONGEST, rest=BREAK, lead=LEAD,
               opening=OPENING, ending=ENDING, main=WIDE, available=None, reactions=True):
    """The shots of the edit: (start, end, camera) covering the timeline from 0 to `total` seconds,
    where camera is a key of `roles` or None for the main video. `turns` are (start, end, speaker)
    on the timeline; `roles` maps a camera to the speaker it shows (or WIDE), and `main` says what
    the main video shows. `available` maps a camera to the (start, end) stretches of the timeline
    it was recording; elsewhere the main video stands in for it.

    The edit cuts to the camera of whoever speaks `lead` seconds before they begin (but not before
    the one before has finished); a turn shorter than `reply` does not cut. Everyone is shown (the
    wide: a camera showing everyone, or the main video when it is the wide) for the `opening` and
    the `ending`, for `rest` seconds after `longest` seconds on one speaker, and through an exchange
    too quick for any shot to last `shortest` seconds. With `reactions`, every other look away from a
    long answer goes to the listener's camera instead, for REACTION seconds (every one of them when
    there is no wide). With neither a wide nor a listener's camera, those rules give way."""
    camera_of = {main: None} if main != WIDE else {}
    for camera, role in roles.items():
        if role != WIDE:
            camera_of.setdefault(role, camera)
    if main == WIDE:
        wide = None
    else:
        wide = next((camera for camera, role in roles.items() if role == WIDE), "none")
    has_wide = wide != "none"
    kept = [turn for turn in turns if turn[1] - turn[0] >= reply]
    speaker_of = dict(roles)
    if main != WIDE:
        speaker_of[None] = main

    def listener(camera, at):
        """The camera of whoever listens to the speaker of `camera` at `at`: the last other speaker
        before then with a camera of their own; "none" when there is none."""
        who = speaker_of.get(camera, WIDE)
        if who == WIDE:
            return "none"
        before = [w for s, _e, w in kept if s < at and w != who and w in camera_of]
        others = before[-1:] or [w for w in camera_of if w != who]
        return camera_of[others[0]] if others else "none"

    cuts = [(0.0, wide if has_wide else (camera_of.get(kept[0][2]) if kept else None))]
    previous_end = 0.0
    for start, end, who in kept:
        cuts.append((max(start - lead, previous_end, 0.0), camera_of.get(who, wide if has_wide else None)))
        previous_end = end
    shots = []
    for (start, camera), (end, _next) in zip(cuts, cuts[1:] + [(total, None)]):
        start, end = max(start, 0.0), min(end, total)
        if end > start:
            shots.append([start, end, camera])
    shots = _joined(_recording(shots, available) if available is not None else shots)
    if has_wide:  # the opening and the ending show everyone
        for a, b in ((0.0, min(opening, total)), (max(total - ending, 0.0), total)):
            if b > a:
                shots = _joined(_laid_over(shots, a, b, wide))
    # a long stretch on one speaker looks away now and then: at everyone, or at the listener
    reaction = max(REACTION, shortest)
    broken = []
    for start, end, camera in shots:
        position, looks = start, 0
        while camera != wide or not has_wide:
            look = listener(camera, position + longest) if reactions and (looks % 2 or not has_wide) else "none"
            if look == "none" and not has_wide:
                break
            target, length = (look, reaction) if look != "none" else (wide, rest)
            if end - position <= longest + length + shortest:
                break
            broken += [[position, position + longest, camera], [position + longest, position + longest + length, target]]
            position += longest + length
            looks += 1
        broken.append([position, end, camera])
    shots = _joined(_recording(broken, available) if available is not None else broken)
    if has_wide:  # an exchange too quick for its shots goes to everyone
        shots = _joined([[a, b, wide if b - a < shortest else c] for a, b, c in shots])
    # what is still too short to see joins the shot before it (the first joins the one after it)
    while len(shots) > 1:
        short = next((i for i, (a, b, _c) in enumerate(shots) if b - a < shortest), None)
        if short is None:
            break
        if short > 0:
            shots[short - 1][1] = shots[short][1]
        else:
            shots[1][0] = shots[0][0]
        del shots[short]
        shots = _joined(shots)
    return [tuple(shot) for shot in shots]


def _recording(shots, available):
    """The shots with the main video wherever their camera was not recording."""
    out = []
    for start, end, camera in shots:
        if camera is None:
            out.append([start, end, None])
            continue
        position = start
        for a, b in sorted(available.get(camera, ())):
            a, b = max(a, start), min(b, end)
            if b <= a:
                continue
            if a > position:
                out.append([position, a, None])
            out.append([a, b, camera])
            position = b
        if position < end:
            out.append([position, end, None])
    return out


def recording_on_timeline(position, length, parts, fps):
    """The stretches of the timeline (seconds) a camera was recording: it starts at
    position["offset"] of the main video and records `length` seconds of its own."""
    first, last = position["offset"], position["offset"] + length * position["speed"]
    found, begins = [], 0.0
    for start, end in parts:
        a, b = max(start / fps, first), min(end / fps, last)
        if b > a:
            found.append((begins + a - start / fps, begins + b - start / fps))
        begins += (end - start) / fps
    return found


def _joined(shots):
    """Neighbouring shots on the same camera made one."""
    joined = []
    for shot in shots:
        if joined and joined[-1][2] == shot[2]:
            joined[-1][1] = shot[1]
        elif shot[1] > shot[0]:
            joined.append(list(shot))
    return joined


def _laid_over(shots, a, b, camera):
    """The shots with `camera` from a to b over whatever was there."""
    out = []
    for s, e, c in shots:
        if e <= a or s >= b:
            out.append([s, e, c])
            continue
        if s < a:
            out.append([s, a, c])
        if e > b:
            out.append([b, e, c])
    out.append([a, b, camera])
    return sorted(out)


def camera_clips(shots, parts, fps, cameras):
    """The overlays of the other cameras for write_fcpxml: each shot on one of them, cut at the
    joins of the timeline and kept to the time the camera was recording. `cameras` maps a camera
    to a dict with "path", "info" (its video_info) and "position" (as audio.find_position gives it), and
    "role" (WIDE marks the clips of a camera that shows everyone, which vertical clips leave out) and
    "zoom" (how much its picture is enlarged on the timeline; 1 or none: as it is)."""
    clips, starts, position = [], [], 0.0
    for start, end in parts:
        starts.append(position)
        position += (end - start) / fps
    for t0, t1, camera in shots:
        if camera is None:
            continue
        found = cameras[camera]
        info, place = found["info"], found["position"]
        length = info["frames"] / float(info["fps"])
        for (start, end), begins in zip(parts, starts):
            s, e = max(t0, begins), min(t1, begins + (end - start) / fps)
            if e <= s:
                continue
            video_s, video_e = start / fps + s - begins, start / fps + e - begins
            # the camera's own time: the video's time less where the camera starts, at its own speed
            source_s, source_e = ((v - place["offset"]) / place["speed"] for v in (video_s, video_e))
            if source_s < 0:  # it was not recording yet
                video_s, source_s = video_s - source_s * place["speed"], 0.0
            if source_e > length:  # it had stopped
                video_e -= (source_e - length) * place["speed"]
            at, last = round(video_s * fps), round(video_e * fps)
            if last - at < round(fps / 2):
                continue
            clips.append({"path": Path(found["path"]), "at": at, "frames": last - at,
                          "source": (at / fps - place["offset"]) / place["speed"],
                          "camera": {"width": info["width"], "height": info["height"], "fps": info["fps"],
                                     "timecode": info.get("timecode", 0), "frames": info["frames"]},
                          **({"wide": True} if found.get("role") == WIDE else {}),
                          **({"zoom": found["zoom"]} if found.get("zoom", 1) != 1 else {})})
    return clips


def sync(samples, path):
    """Where a camera's file belongs in the main video, found from the sound."""
    try:
        position = audio.find_position(samples, audio.read_audio(path))
    except DavarError as e:
        raise DavarError(_("{name}: {message}").format(name=Path(path).name, message=e))
    if not audio.is_match(position):
        raise DavarError(_("{name}: its sound could not be matched to the main video. Was it filmed at the same "
                           "time, with its own microphone on?").format(name=Path(path).name))
    return position


def first_words(turns, words, count=8):
    """What each speaker says first in a turn of some length: speaker -> text. It shows at a glance
    whether "the first to speak" is who it was taken to be."""
    said = {}
    for start, end, who in turns:
        if who in said or end - start < 4:
            continue
        said[who] = " ".join(text for text, word_start, _end in words if start <= word_start < end)
        said[who] = " ".join(said[who].split()[:count])
    return said


def make(video, cameras, words, folder=None, language="tr", main=WIDE, speakers_count=2, shortest=SHORTEST,
         longest=LONGEST, rest=BREAK, names=(), reactions=True, progress=None):
    """Put the other cameras on the timeline of the main video. `cameras` are (path, role) or (path,
    role, size) entries, a role being the number of the speaker it shows (0 for whoever speaks first)
    or WIDE, and a size FILL (enlarged until it fills the frame: the default) or how much the picture is
    enlarged (1 shows the whole of it, fitted into the frame, as Resolve does); `main` is
    what the main video shows; `names` are the speakers' names, in the order they first speak. A
    camera whose sound cannot be matched is left out."""
    def step(percent, text):
        if progress:
            progress(percent, text)

    if not cameras:
        raise DavarError(_("add at least one other camera."))
    if not words:
        raise DavarError(_("run Transcribe first; who speaks when is found with the help of the transcript."))
    video = Path(video)
    target = Path(folder) if folder else video.parent
    info = video_info(video)
    fps = float(info["fps"])
    cut = target / (video.stem + "_cut.fcpxml")
    known = roughcut.read_timeline(cut, video, info)
    output, label = (cut, "cut") if known else (target / (video.stem + "_titles.fcpxml"), "titles")
    if known is None:
        earlier = roughcut.read_timeline(output, video, info)
        known = {"parts": [(0, info["frames"])], "overlays": earlier["overlays"] if earlier else [],
                 "framings": None, "still": earlier["still"] if earlier else None,
                 "markers": earlier["markers"] if earlier else []}
    parts = known["parts"]

    step(5, _("Reading the sound of the main video"))
    samples = audio.read_audio(video)
    found, left_out = {}, []
    for n, (path, role, *size) in enumerate(cameras):
        step(10 + 40 * n // len(cameras), _("Finding where {name} belongs").format(name=Path(path).name))
        try:
            found[n] = {"path": Path(path), "role": role, "info": video_info(path), "position": sync(samples, path)}
            size = size[0] if size else FILL
            found[n]["zoom"] = roughcut.fill_zoom(found[n]["info"], info) if size == FILL else float(size)
        except DavarError as e:
            left_out.append(str(e))
    if not found:
        raise DavarError("\n".join(left_out))
    step(55, _("Listening for who speaks when"))
    roles = [role for _path, role, *_size in cameras if role != WIDE] + ([main] if main != WIDE else [])
    count = max(speakers_count, 1 + max(roles, default=1))
    turns = speakers.who_speaks(video, words, count, language, shortest=REPLY)
    total = sum(end - start for start, end in parts) / fps
    available = {n: recording_on_timeline(c["position"], c["info"]["frames"] / float(c["info"]["fps"]), parts, fps)
                 for n, c in found.items()}
    shots = plan_shots(timeline_turns(turns, parts, fps), {n: c["role"] for n, c in found.items()}, total,
                       shortest=shortest, longest=longest, rest=rest, main=main, available=available,
                       reactions=reactions)
    step(90, _("Writing the timeline"))
    clips = camera_clips(shots, parts, fps, found)
    overlays = [o for o in known["overlays"] if not roughcut.is_camera(o) and o["path"].is_file()] + clips
    zoomed = bool(known["framings"]) and any(framing != roughcut.WIDE for framing in known["framings"])
    roughcut.write_fcpxml(output, video, info, parts, label=label, overlays=overlays, framings=None,
                          still=known["still"], markers=known["markers"])
    step(100, _("Finished"))
    on_camera = {n: sum(c["frames"] for c in clips if c["path"] == found[n]["path"]) / fps for n in found}
    return {"timeline": output, "in_cut": label == "cut", "cameras": found, "left_out": left_out, "shots": shots,
            "clips": len(clips), "on_camera": on_camera, "total": total, "output": output, "main": main,
            "said": first_words(turns, words), "zoom_removed": zoomed, "names": list(names),
            "other_rates": [c["path"].name for c in found.values() if c["info"]["fps"] != info["fps"]]}


def report(r):
    def shows(role):
        if role == WIDE:
            return _("everyone")
        return r["names"][role] if role < len(r["names"]) and r["names"][role] else _("speaker {n}").format(n=role + 1)

    lines = []
    for n, camera in r["cameras"].items():
        place = camera["position"]
        lines.append(_("{name}: shows {role}; starts at {time} of the main video; on screen {seconds:.0f} s; "
                       "size {size:.1f}%").format(
            name=camera["path"].name, role=shows(camera["role"]), time=format_time(max(place["offset"], 0)),
            seconds=r["on_camera"][n], size=100 * camera.get("zoom", 1)))
    for message in r["left_out"]:
        lines.append(_("Left out: {message}").format(message=message))
    for who, text in sorted(r["said"].items()):
        lines.append(_("{who} begins: “{text} …”").format(who=shows(who), text=text))
    main = r["total"] - sum(r["on_camera"].values())
    lines.append(_("Edit         : {shots} shots; the main video is on screen for {share:.0f}% of the time").format(
        shots=len(r["shots"]), share=100 * main / r["total"] if r["total"] else 0))
    if r["zoom_removed"]:
        lines.append(_("The closer framing of Rough Cut was taken off: the cameras do that work now."))
    if r["other_rates"]:
        lines.append(_("Another frame rate than the main video's: {list}. Check in Resolve that the lips "
                       "move with the sound.").format(list=", ".join(r["other_rates"])))
    lines += [_("Placed on the Rough Cut timeline, on the track right above the video.") if r["in_cut"]
              else _("No Rough Cut timeline was found for this video, so a timeline of the whole video was written."),
              _("Timeline written: {path}").format(path=r["timeline"]),
              _("In Resolve: File → Import → Timeline…")]
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Cut to the camera of whoever is speaking.")
    p.add_argument("video", type=Path, help="the main camera, with the programme's sound")
    p.add_argument("cameras", nargs="+", help='each other camera as "file=speaker" (1, 2 ...) or "file=wide"')
    a = p.parse_args()
    try:
        import transcript
        saved = transcript.load(a.video)
        cameras = []
        for item in a.cameras:
            path, _sep, role = item.rpartition("=")
            if not path:
                raise DavarError(_('write each camera as "file=speaker", for example "close.mp4=1"'))
            cameras.append((Path(path), WIDE if role.lower() == WIDE else int(role) - 1))
        print(report(make(a.video, cameras, saved["words"] if saved else None,
                          language=saved.get("language", "tr") if saved else "tr")))
    except (DavarError, ValueError) as e:
        sys.exit(_("ERROR: {message}").format(message=e))


if __name__ == "__main__":
    main()
