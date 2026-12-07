# Changelog

## Unreleased

### Added

- **Titles: a speaker without a name.** A line with only a dash (`-`) on the Speakers list is someone whose name should not appear, such as the one asking the questions. They still count as a voice and keep their place in the order, so in a programme that opens with a question (`-` and then `Halil Özen | Genel Yayın Yönetmeni`) the name waits for the second voice instead of going over the question. Rough Cut, Content Analysis, Multicam Edit and Visual Assets count them too and call them by number.

### Changed

- **The window on Qt.** The window is now built on Qt (PySide6) instead of Tk: the same pages, settings, colours and windows (the Rough Cut's list of candidates and the transcript editor), and listening works on every system, not only on Windows. What needs no window is shared by both in `gui_logic.py`, and the settings file is the same, so nothing is entered again. `Davar.bat` opens the Qt window; `Davar-Tk.bat` opens the Tk one, kept for a while. Needs `pip install PySide6` (in requirements.txt).

## 0.5.0 - 2026-12-01

### Added

- **Rough Cut: repeated words and talk about the recording.** From the transcript: a word or a few said twice in a row ("rahat konuşun rahat konuşun", "yayın yayından"), a sentence begun again after a pause, and what is said to the crew ("baştan alıyorum", "bunu keseriz", "kayıttayız"). When the words after "baştan alıyorum" were already said a little earlier, the whole abandoned take is offered. They arrive unticked, as speech also repeats on purpose, and **Show → Repeats and retakes** lists them. On by default when there is a transcript.
- **Rough Cut: the rhythm of finished episodes.** **Take the rhythm of finished episodes…** measures the pauses of episodes already finished, cut by hand or by Davar, and sets the three silence settings from them: a pause that is cut keeps the usual length of a pause between two phrases (two thirds of it after the speech, one third before), and only pauses longer than 95 in 100 of theirs are cut. A hand-cut 18-minute episode gave 0.41 s between phrases and kept pauses up to 0.77 s; Davar's defaults leave about 0.30 s. The idea comes from ffmpeg-skill (MIT) by Shogo Kajiyama.
- **Rough Cut: joins to listen to.** A cut made in a silence is never heard; one made at an "uh" glued to a word cuts into sound on purpose. The joins worth a listen are those where a cut goes through a word of the transcript, part of it kept and part of it gone, with sound right at the join: about 20 in a 50-minute talk. Each gets a marker on the timeline ("Davar: listen to this join"), and the log lists them with their times on the timeline. The markers stay when Titles adds names, topic titles or the logo. As Resolve does not read the markers of an FCPXML file, they are also written to `<video>_cut_markers.edl`, for Timelines > Import > Timeline Markers from EDL.
- **Two microphones tell who speaks.** When two people each wear a microphone recorded on one of the two channels of the camera, Davar notices it and gives each word of the transcript to the microphone on which it is louder. The moment a turn changes is then known to the word instead of to a few seconds, for Move closer to the speaker, the name titles and Content Analysis. On two programmes it agreed with the voices for 98 in 100 words and placed a change of speaker the voices had put five seconds early. Otherwise the voices are used as before.
- **Content Analysis: asking Claude Code straight away.** With Claude Code installed and signed in, Start hands it the prompt and turns its answer into the texts at once, with the user's own Claude subscription: no copying and pasting. Claude Code runs with none of its tools, in an empty folder, and the conversation is not kept. Without it, or when it does not answer, the prompt is copied as before. The command line takes `--claude` for the same.
- **Social Clips: the candidates of Content Analysis, made in one go.** Content Analysis now also writes the two-line headline of each clip (the most striking words said in it, quoted, in capitals). **Take the candidates** lists them on the Social Clips page with their ranges moved to whole sentences of the transcript; Start makes the ticked ones one after the other as `Clip 1 - <headline>.mp4`, and **Fill in** puts one in the boxes to change it first.
- **Multicam Edit.** The fifth workflow now works, so all ten do. The video at the top is the main camera; the other cameras' files are put in their places by their sound (as Audio places a recorder) and cut in whenever the speaker they show talks: 0.15 s before they begin, not for a reply under 1.5 s, no shot under 2.5 s, everyone shown at the start and the end, through a quick exchange and for 4 s after 20 s on one speaker. They go onto the Rough Cut timeline as picture only, on the track right above the video, each ending at a join of the cut; the titles, the pictures and the logo stay above them and keep them. A camera that does not match is left out; one that is not recording leaves the main video on screen. Tried on two cameras made from a recording (another size and frame rate, starting 5:00 and 5:45.5 into it): both were placed to the frame, in 13 s. With two microphones, Davar now also tells replies down to 1.5 s for this. Running Rough Cut again takes the cameras off and says so. Full Process runs it after Rough Cut when cameras are set.
- **Multicam Edit: each camera's size.** A camera whose picture is of another shape than the main video's (a phone at 2336x1080 under a 1920x1080 camera) left bands above and below it where the main video showed through. Each camera now has **Fill the frame** (on by default: the picture is enlarged until no band shows, 121.7% for that phone) and a **Size** field: untick to set it yourself, 100% showing the whole picture. The main video is never changed. The size is kept on the timeline, and when it is written again.
- **Transcribe on an NVIDIA graphics card.** With the CUDA 12 libraries installed (`pip install nvidia-cublas-cu12 nvidia-cudnn-cu12`), Transcribe and the subtitles of Social Clips run on the graphics card, and fall back to the processor when the card runs out of memory. On a 2 GB Quadro P620, 5 minutes of speech took 48 s with large-v3-turbo instead of 161 s, and 30 s with small instead of 100 s. Davar looks for the card as it starts and says in the log what it found; it is used by default, and unticking **Use the NVIDIA graphics card** on the Transcribe page puts all transcription on the processor.
- **Codex as well as Claude Code.** Content Analysis and Visual Assets can also ask Codex, OpenAI's command-line program, with the user's own ChatGPT subscription: `codex exec` in its read-only sandbox, in an empty folder, without keeping the session, its last message read back. When both are installed, the program is chosen beside **Ask straight away** on the Content Analysis page, and Visual Assets asks the same one; Claude Code comes first. The command lines take `--codex`. Not yet tried on a real Codex answer.
- **Social Clips: the other cameras.** When Multicam Edit has placed other cameras on the Rough Cut timeline, a vertical clip takes its frame from them while they are shown (cut around their largest face) instead of cropping the main video, so the close-ups stay sharp; the sound stays the main video's.
- **Multicam Edit: the listener.** In a long answer every other look away from the speaker goes to the listener's camera for 2.5 s instead of to everyone; with no wide shot every one does, so a programme filmed only with close-ups also gets its breaks. It can be switched off on the page.
- **Visual Assets: a box beside the speaker.** **Place** can now put the pictures in a white-edged box that fades in and out on the listener's side (from who speaks and where each sits), so that the speaker is still seen, or in a box always on the right or the left; full screen stays the default. On Tuzla Meydanı the three boxes went over the listener while the guest spoke.
- **Visual Assets: footage.** A video file put in the pictures' folder (`05.mp4`) is cut in like a picture, but as it is: no clip is made, it goes on the pictures' track from its start and without its sound, for as long as a picture is shown. Multicam Edit and Rough Cut tell it from the other cameras and keep it.
- **Social Clips: a cover on the clip's own frame.** The 2.5 second intro cover was a plain colour; it is now the clip's best frame, chosen as Publish chooses its frames (sharp, still, eyes open), cut vertically around whoever speaks the most in the clip (around the largest face without Follow whoever speaks), and darkened towards the bottom into a dark shade of the channel's colour, with the kicker and the headline low on it. Without a usable frame it stays a plain colour.
- **Publish: faces.** The frames for the thumbnail are judged by their faces too: a frame where every face is seen, sharp and with its eyes open comes first, and the text goes to the side where it hides no face, narrower if need be. Faces are found with YuNet (OpenCV Zoo, MIT), a 230 KB model downloaded once and checked against its fingerprint; without it the frames are judged as before. On Tuzla Meydanı all six frames offered showed both speakers, the first a smiling host looking at his guest.
- **Visual Assets.** The eighth workflow now works. The first Start asks Claude Code (or an AI chat, through a copied prompt) which places, people, documents, institutions and events named in the talk a picture could show, with the words in which each is named, its time moved to where they begin, and what to look for (`<video>_visuals.txt`); a folder is made for the pictures. Pictures put there, named by the number of their suggestion (`03.jpg`, `03 town hall.png`), become full-screen clips with a slow zoom (a picture of another shape stands over a blurred copy of itself) and go onto the Rough Cut timeline at their times, on the track right above the video, below the titles and the logo. On a 42-minute talk show Claude Code made 17 suggestions in 46 seconds; each picture takes about 6 seconds to make. Full Process runs it after Content Analysis.
- **Publish.** The tenth workflow now works. It draws the YouTube thumbnail (`<video>_thumbnail.jpg`, 1280x720, under 2 MB) on a sharp, still frame found around the moments Content Analysis chose and the starts of its chapters and clips; the six best are shown to choose from. The text stands low in the picture, below the faces, on its calmer side, its last line on a band of the Titles colour, with the logo in the corner. It also writes the upload sheet (`<video>_publish.txt`): the chosen title, the description with its chapters in one block, the tags and the subtitle file, checked against YouTube's limits. Content Analysis now asks the AI for three thumbnail texts too. Full Process runs it last.
- **Full Process.** A new page at the top of the menu runs the workflows you tick one after the other, unattended, each with the settings on its own page: by default Transcribe, Rough Cut (only the sure cuts, without the list), Content Analysis (with Claude Code), Titles (with the chapters just written as topic titles) and Social Clips (every candidate). A step that cannot run is skipped; when Audio, Picture or Transcribe fails, the rest stop. Each step's status is shown on the page and a summary comes at the end.
- **Social Clips: the frame follows whoever speaks.** For two people in one wide shot, **Follow whoever speaks** cuts the vertical frame to the speaker at each change of turn. Who speaks when comes from the transcript (and the two microphones, when each has one); where each sits is found from the picture, since whoever speaks moves more than whoever listens. When the picture does not tell, the slider's framing is used.
- **Transcribe: large-v3-turbo.** **Accuracy** now offers `small` and `large-v3-turbo`. On a 5-minute piece of a Turkish talk show, judged at 17 hard places, small got 3 right in 113 s and large-v3-turbo 11 in 161 s (295 s before the guards below), the only one to write the guest's name; large-v3 got 12 in 562 s and medium 12 in 710 s, after skipping the first 45 seconds and writing nonsense in their place, so neither is offered. The command line still takes any size.
- **Transcribe: loops of the speech model.** Whisper now and then writes one word or a few over and over ("ben ben ben …" 300 times at the end of a piece). The model is no longer fed what it wrote just before, which lets such a mistake feed itself, and words heard in a silence of two seconds or more are dropped. A word or up to four said 8 times in a row or more are kept once; 4 times or more are listed in the log with their times, to be checked by ear. On that piece large-v3-turbo then wrote neither the loop nor left out the sentence it had skipped, and finished in 161 s instead of 295 s. Social Clips does the same when it transcribes a range.
- **Times given by hand move to a pause.** A trim time of Rough Cut (start, end, Also remove) or the start and end of a social clip that falls inside a word moves to the nearest pause, looked for up to 0.9 seconds before it and 0.3 seconds after, so no word is clipped. The log says when times moved.
- **Social Clips: soft joins.** Where the Rough Cut's cuts join two pieces of a clip, the sound fades out and in over 8 milliseconds, so a cut in the middle of a sound does not click.

### Changed

- **One colour for the channel.** The colour set on the Titles page, now under **Logo and colour**, is used everywhere: the name and topic titles, the kicker and cover of Social Clips (its cover ground a dark shade of it) and the band of the Publish thumbnail. The topic titles and the clips had a red of their own written into Davar; the topic titles now take #E30613 like the name titles unless another colour is set.
- When the speakers are told apart, short turns are given to a neighbour shortest first, so that a single word heard louder on the other microphone, or in the other voice, no longer hands that person a whole short turn.

### Fixed

- Social Clips took its vertical frame from a camera that shows everyone too, as Multicam Edit cuts to it now and then; cut down to 9:16 its faces are small. Multicam Edit now marks such a camera on the timeline, and vertical clips leave it out. Found on a two-camera Çağdaş Yorum recording.
- Multicam Edit named the speakers from the Titles page even when not all of them are written there (an interviewer off camera, say), so the first name could go to the wrong voice. With fewer than two names it now says whoever speaks first and second, with their first words.
- After choosing another workflow on the left, the mouse wheel often did not scroll the page until the mouse had left it and come back: Tk reports leaving an area when the mouse passes from its margin into what it holds. One handler for the whole window now scrolls the area under the mouse, and a text box or list that can scroll itself takes the wheel instead.
- In a narrow window the reason Start could not be pressed was cut off; it now has a line of its own under the button.
- On a laptop, or with enlarged text in Windows' display settings, the window was taller than the screen and the last workflows in the menu could not be reached. The window now opens to fit the screen (filling it when it is smaller than the usual size); in a low window the menu, the header and the log take less room, the menu scrolls when it still does not fit, and descriptions wrap to the width there is.
- Titles: on a video with no Rough Cut timeline (an episode already cut in Resolve and exported), making the name titles again took the topic titles, the corner logo and the markers off the timeline. They now stay, as they already did on a Rough Cut timeline.

## 0.4.0 - 2026-11-25

### Added

- **Titles: topic titles.** A lower third for the question or the subject being talked about: a white panel with the programme's name on a red tab, a large headline, a red line under it (the guest) and the channel's logo on the right; it opens from the left like the name titles. One line per title, `time | headline`, filled from the chapters of Content Analysis with one click. Each title opens three seconds into its chapter on the Rough Cut timeline and waits while a name is on screen; the name titles and the topic titles keep each other when either is made again.
- **Titles: the logo in a corner.** The channel's logo can be put in a corner of the picture (top right, top left, bottom right, bottom left) from the start of the timeline to its end, at a chosen width. It goes on a track of its own above the titles, so in Resolve it can still be moved or switched off, and running Rough Cut or Titles again keeps it.
- **Brand folder.** The topic titles use Montserrat when it is in `.davar/brand/fonts` in the home folder, and the logo chosen on the Titles page.
- **Content Analysis** asks the AI for a short on-screen title for each chapter, used by the topic titles.

### Changed

- On the Titles page the speakers and the topic titles each have their own tick, so either can be made alone.
- The README and the log after every timeline written say how two microphones recorded on a camera's two channels come into Resolve on tracks of their own: tick **Import multi-channel audio tracks as linked groups** when importing. Each microphone then comes on a track of its own, cut along with the picture and linked to it.

### Fixed

- Timelines of recordings whose camera writes a start timecode of its own (Sony counts on from where the last recording ended) came into Resolve offline, as Resolve finds clips by that timecode. The timelines now keep it.
- Transcribe said “Loading the model (downloaded on first use)” on every run, though the model is downloaded only once. The download is now mentioned only while the model is not on the computer yet.

## 0.3.0 - 2026-11-17

### Added

- **Picture**, a new workflow (02) for footage shot on a phone:
  - **Reframe to 16:9.** Cuts the sides of a picture wider than 16:9, from the left, the right or both, so it fills the frame with no black bars.
  - **Lock the frame.** For a camera on a tripod. While a phone hunts for focus the whole picture grows, shrinks and hops, and over a long recording the frame creeps by several pixels. Every frame is lined up with one reference frame, so the background stands still and cuts show less.
  - The audio is copied untouched, and a transcript already made is carried over to the new video.
- **Rough Cut: subtitles for the cut.** With a transcript, Rough Cut also writes subtitles that follow the cut timeline (`<video>_cut.srt`); words cut away are left out and the rest move to their time on the timeline. Correcting the text rewrites them too.
- **Rough Cut: move closer to the speaker.** To hide jump cuts the timeline is framed as with a second camera: closer to whoever gives a long answer, toward the side they sit on, and on everyone during quick exchanges. Inside a long answer the framing changes about every half minute, at the cut that jumps most. Who speaks comes from the transcript, who sits where from the Titles page; name titles already on the timeline stay.
- **Rough Cut: throat clearing found with a sound model.** An option finds the throat clearing that runs into speech, which the silence rule misses. YAMNet (16 MB, downloaded once and checked) describes the audio and a small classifier trained on throat clearings marked by ear picks about 25 likely places an hour, offered unticked as "throat clearing? (listen)". The stretch offered is the shortest one whose removal takes the sound away, so the words around it stay.
- **Rough Cut: views of the review list.** The **Show** choice lists all candidates, those to be cut, those not to be cut, the uncertain ones or the non-speech sounds.
- **Content Analysis**, a new workflow (06): an AI chat of your choice writes the YouTube texts, with no key and no fee. Davar writes a prompt holding the transcript with its times on the Rough Cut timeline and who says what; the answer pasted back becomes title suggestions, a description with chapters, tags, a summary and social clip candidates (`<video>_youtube.txt`). The chapters follow YouTube's rules.
- **Titles: names placed on the timeline.** Write the speakers in the order they first speak; Davar tells the voices apart and puts each lower third on the track above the video, a few seconds after that person first speaks. The names go into the Rough Cut timeline when there is one, the log shows the words spoken at each place, a time can be given by hand (`Name | Title | 0:41`), and running Rough Cut again keeps the names.
- **Titles: a place for each name.** A line may say where its name goes on the screen (`Name | Title | right`), for people sitting on different sides; the place chosen on the page is for the lines that say nothing.
- **Social Clips: the Rough Cut's cuts applied.** When the video has a Rough Cut timeline, the silences, hesitations and trimmed parts it cut are left out of the clip too, and the burned-in subtitles follow. On by default; the times given stay those of the video.
- **Settings are remembered.** Nothing has to be entered again when Davar is opened:
  - General settings (thresholds, paddings, filler words, ticked options, speaker names) come back as last used.
  - Settings that belong to one video (trim times, the range of a social clip, separate audio files, the output folder) are kept with that video and come back when it is chosen again.
  - Davar opens with the video and the page last worked on, and a video it wrote from another one starts with the settings of its source.
  - Each page has a **Back to defaults** button, and the settings survive a change of the interface language.

### Changed

- The workflows after Audio moved down by one: Transcribe is now 03, Rough Cut 04, Content Analysis 06, Titles 07, Social Clips 09.
- The review list's box "Show only the uncertain ones", which hid only the confident candidates, is replaced by the **Show** choice.
- Publish (10) now plans only the thumbnail; its texts are written by Content Analysis.

### Fixed

- A time just under a whole minute was shown as 4:60.00 instead of 5:00.00; an hour or more is now shown as 1:02:03.00.
- A trim time past the end of the video, such as `16:40:00` (read as 16 hours), was silently ignored. It is now refused with an explanation.

## 0.2.0 - 2026-11-16

### Added

- **Rough Cut: trimming.** Give the time the programme starts and ends, and ranges to drop in between (a repeated take, a break). The page can show the first and last lines of the transcript to help find those times.
- **Rough Cut: coughs and other non-speech sounds.** Coughs, throat clearing, loud breaths and clicks standing between silences are found and offered as candidates. With a transcript, a sound no word was written for counts as non-speech; a clear voice with no word is listed for you to listen to, not cut.
- **Interface languages.** The interface is available in English and Turkish, chosen at the top left of the window. It starts in the language of the system.
- The version number is shown in the window title.

### Changed

- **Hesitations are cut whole.** An "uh" fades and wavers for another 0.1-0.3 seconds after its steady part; the cut now follows that tail, and a second steady stretch right after the first, so no stub is left behind.
- **More hesitations are cut by default** when the transcript heard them too: those between two words with no pause (0.2 seconds or longer) and those glued to the end of a word. A hesitation that creeps in slowly after a pause is recognised as one.
- **A cut never swallows a word by default.** A candidate with a transcribed word inside it arrives unticked.
- **Review list.** The sentence is shown in white and only the sound to be cut in red.
- Code, messages and the names of the files Davar writes are now English (`_cut.fcpxml`, `_transcript.txt`). Transcripts saved by 0.1 still load.

## 0.1.0 - 2026-11-15

First public release: Audio, Transcribe, Rough Cut, Titles and Social Clips.
