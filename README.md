# sonos-pi

A volume knob with a round screen, on a Raspberry Pi Zero 2 W. It serves two sources: the Sonos
speakers at home, and Spotify on a Windows PC.

- What was started last is on the screen, and the knob changes the volume of what is on the screen.
- The screen shows the cover. While the volume changes, a ring of ticks, the number and an icon of the
  source lie over it.
- After five minutes of silence a screen saver starts: falling glyphs, a campfire, a clock of nixie tubes, an
  oscilloscope, a spectrum analyser, the running wave of a DJ's deck, the dancing lights of the old music
  players. After an hour the screen goes dark. All of it can be changed on the PC, and "Random" takes another
  saver every time.
- The oscilloscope (its wave "Music"), the spectrum, the DJ deck and the visualizer move with the real sound
  of Spotify. If one of them is chosen, it comes while Spotify plays, too: five seconds after a new cover. A
  Sonos speaker gives nobody its sound, so there the cover stays.
- The number is dim while the speaker or the PC has not confirmed a turn for 0.3 seconds.
- The light in the knob always shows the volume: red is silence, then green, cyan, blue, violet.
  It is bright while the knob is turned and dim the rest of the time.
- At night the screen and the light can be darker: the hours and how dark are chosen on the PC.
- Of the Sonos speakers it follows the one that was started last, or only the one that is pinned in
  the program on the PC.
- Either source may be switched off: the controller waits for it and finds it again by itself.
- The volume is a control and not a show: the ring, the number and the light follow the knob at once
  and never move by themselves.
- A new PC has to be allowed once: its name appears on the screen, turn the knob to the right.

## How the code is laid out

Start with `init.py`, it is short and names every part. Then take any file, each does one job:

| File | Job | Worth learning from it |
|---|---|---|
| `init.py` | connects the parts | callbacks, a clean stop on SIGTERM |
| `playback.py` | the record "what is playing" that the parts pass around | frozen dataclass |
| `source.py` | what every source has in common | a base class |
| `sonos_home.py` | finds all Sonos speakers, shows the one that plays | one thread for each device |
| `sonos.py` | follows one speaker, changes its volume | events with polling as a safety net |
| `pc.py` | Spotify on the PC: waits for the program there, understands its messages | a small network protocol |
| `link.py` | carries messages over one connection | sockets, a thread that writes so that nobody waits |
| `pairing.py` | lets a new PC in when a person agrees at the knob | tokens and hashes |
| `chooser.py` | decides which source is on the screen | rules without threads or hardware, easy to test |
| `covers.py` | gets a cover ready for the screen | a cache in memory |
| `volume_ring.py` | the volume over the cover, while it changes | whole arrays (numpy), and only new work for each frame |
| `picture.py` | draws the icons and the question of a new PC | Pillow, smooth edges, no hardware |
| `schedule.py` | the rules: cover, saver or darkness | time as an argument, so a test needs no waiting |
| `display.py` | draws what the rules say | a thread with a condition, an even tempo for moving pictures |
| `panel.py` | sends pictures to the round screen | one thread owns the device, sending only what changed |
| `lamp.py` | how bright the round screen is | the chip's own pulse-width modulation |
| `night.py` | when it is night, and how bright things may be then | hours that go past midnight |
| `savers/` | the screen savers, start with `savers/__init__.py` | drawing with whole arrays (numpy) |
| `savers/sound.py` | the sound of the PC, for the savers that move with it | two threads that meet without waiting |
| `savers/air.py`, `thermometer.py` | the temperature of the room, for the clock | a number that may be missing |
| `settings.py` | what was chosen on the PC | taking only what makes sense from outside |
| `mirror.py` | shows the window on the PC what is on the round screen | working only while somebody looks |
| `volume_knob.py` | reads turns, sets the LEDs | interrupts, a lock around a shared bus |
| `colors.py` | the colour for a volume | the colour wheel (HSV) |
| `knob_light.py` | how bright the light is and when | a small animation in a thread |
| `journal.py` | the last lines of the journal, for the program on the PC | asking another program |
| `memory.py` | remembers the volume and what played last through a power cut | sparing the SD card |

Two things meet in one path when the knob is turned:

    volume_knob -> init.knob_turned -> knob_light.wake
                                    -> sonos_home.change_volume -> init.source_changed -> display.show
                                       (or pc.py)                                      -> knob_light.show

The sound goes the other way. The program on the PC sends it only while a saver needs it:

    display -> init.screen_changed -> pc.py: "listen"
    pc.py: "sound" -> savers/sound.py <- savers/scope.py, savers/spectrum.py, savers/deck.py, savers/ear.py

The program on the PC is in [windows/](windows/README.md), written in Rust.

## Working on it

- **The controller describes, the window draws.** Which savers there are, what can be adjusted about them and
  how they look comes from here (`settings.py`, `savers/`), so all of that can change without a new version
  of the program for the PC. Do the same with anything new, wherever it makes sense.
- Tests, on any computer, no Raspberry Pi and no speaker needed:
  `pip install -r requirements-dev.txt`, then `python3 -m unittest discover tests`
- One frame as a picture: `python3 volume_ring.py cover.jpg 35 frame.png`
- A saver as a sheet of pictures or a film: `python3 -m savers.preview matrix sheet.png`. The films in
  `savers/films/` are what the window on the PC shows of each saver. After a new saver make the film of
  "Random" again, it has a little of every one: `python3 -m savers.preview random savers/films/random.webp`.
- `hardware_test.py`, on the Pi with `sonosd` stopped: the real screen and knob without a speaker.
- `./deploy.sh` sends the last commit to the Pi, installs `requirements.txt` and restarts `sonosd`.

## The hardware

- Pimoroni 1.3" round LCD, 240x240, ST7789, in the SPI slot of a Breakout Garden Mini.
- Pimoroni RGB Encoder Breakout in an I2C slot.
- Raspberry Pi OS Lite, Debian 13. In `/boot/firmware/config.txt`:

  ```
  dtparam=i2c_arm=on
  dtparam=spi=on
  # The screen uses GPIO 9 (MISO) as its data/command line, so SPI must not claim it.
  dtoverlay=spi0-2cs,no_miso
  # The lamp behind the screen, on GPIO 19, is dimmed by the chip itself.
  dtoverlay=pwm,pin=19,func=2
  ```
