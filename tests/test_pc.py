"""The connection with the PC, over a real socket; the program on the PC is played by the test."""
import base64
import io
import json
import pathlib
import socket
import tempfile
import threading
import unittest
from unittest import mock

from helpers import wait_until

import numpy
from PIL import Image

import covers
import journal
import pairing
import pc
from savers import sound


class FakeProgram:
    def __init__(self, port):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=3)
        self.lines = self.socket.makefile("rb")

    def send(self, **message):
        self.socket.sendall(json.dumps(message).encode() + b"\n")

    def read(self):
        """The next message, None: the controller hung up."""
        try:
            line = self.lines.readline()
        except ConnectionError:
            return None
        return json.loads(line) if line else None

    def hello(self, token=None):
        self.send(type="hello", name="TEST-PC", token=token)
        return self.read()

    def close(self):
        self.lines.close()
        self.socket.close()


class Connection(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patch in (mock.patch.object(pairing, "_file", pathlib.Path(folder.name) / "pcs.json"),
                      mock.patch.object(pairing, "TOO_EARLY", 0),
                      mock.patch("builtins.print")):
            patch.start()
            self.addCleanup(patch.stop)
        self.pairing = pairing.Pairing(on_question=lambda: None)
        self.seen, self.picked, self.pinned, self.watched, self.restarted = [], [], [], [], threading.Event()
        self.source = pc.PcSource(self.pairing, self.seen.append, self.picked.append, self.pinned.append,
                                  self.picked.append, self.picked.append, self.watched.append, self.restarted.set)
        threading.Thread(target=self.source.run, args=(0,), daemon=True).start()
        self.assertTrue(wait_until(lambda: hasattr(self.source, "port")))

    def connect(self):
        program = FakeProgram(self.source.port)
        self.addCleanup(program.close)
        return program

    def paired(self):
        program = self.connect()
        self.assertEqual(program.hello(self.pairing._new_token("TEST-PC"))["type"], "welcome")
        return program

    def answer(self, steps):
        self.assertTrue(wait_until(lambda: self.pairing.asking == "TEST-PC"))
        self.assertTrue(self.pairing.answer(steps))

    def test_new_pc_gets_a_token_that_works_after_a_restart(self):
        program = self.connect()
        self.assertEqual(program.hello()["type"], "waiting")
        self.answer(+1)
        token = program.read()["token"]
        self.assertTrue(pairing.Pairing(on_question=None).knows(token))
        self.assertNotIn(token, pairing._file.read_text())
        self.assertEqual(self.connect().hello(token), {"type": "welcome", "token": None})
        self.assertFalse(self.pairing.answer(1), "the knob is for the volume again")

    def test_refused_by_the_knob(self):
        program = self.connect()
        program.hello("a wrong token")
        self.answer(-1)
        self.assertEqual(program.read()["type"], "refused")
        self.assertIsNone(program.read())
        self.assertEqual(self.seen, [])

    def test_nobody_answers(self):
        with mock.patch.object(pairing, "WAIT_FOR_ANSWER", 0.1):
            program = self.connect()
            program.hello()
            self.assertEqual(program.read()["type"], "refused")

    def test_turn_that_came_too_early_is_not_an_answer(self):
        with mock.patch.object(pairing, "TOO_EARLY", 60):
            self.connect().hello()
            self.answer(+1)
            self.assertFalse(wait_until(lambda: self.pairing.asking is None, seconds=0.1), "it still asks")

    def test_state_and_knob(self):
        program = self.paired()
        program.send(type="state", running=True, playing=True, volume=40, muted=False)
        self.assertTrue(wait_until(lambda: self.seen))
        now = self.seen[-1]
        self.assertEqual((now.online, now.playing, now.volume, now.muted), (True, True, 40, False))
        self.source.change_volume(-3)
        self.assertEqual(program.read(), {"type": "volume", "steps": -3})
        program.close()
        self.assertTrue(wait_until(lambda: not self.seen[-1].online))
        self.assertEqual(self.seen[-1].volume, 40)

    def test_a_turn_waits_for_its_answer(self):
        """While it does, the number on the screen gets dim."""
        program = self.paired()
        state = dict(type="state", running=True, playing=True, volume=40, muted=False)
        program.send(**state)
        self.assertTrue(wait_until(lambda: self.seen))
        self.source.change_volume(1)
        first = self.seen[-1].asked_at
        self.source.change_volume(1)
        self.assertEqual(self.seen[-1].asked_at, first, "the oldest turn counts")
        self.assertGreater(first, 0)
        program.send(**state)  # nothing has changed, but this is an answer too
        self.assertTrue(wait_until(lambda: self.seen[-1].asked_at == 0))
        program.send(**{**state, "volume": 100})
        self.assertTrue(wait_until(lambda: self.seen[-1].volume == 100))
        self.source.change_volume(1)
        self.assertEqual(self.seen[-1].asked_at, 0, "it cannot get louder, so there may be no answer")
        self.source.change_volume(-1)
        self.assertGreater(self.seen[-1].asked_at, 0)
        program.close()
        self.assertTrue(wait_until(lambda: not self.seen[-1].online))
        self.assertEqual(self.seen[-1].asked_at, 0)

    def test_journal_and_restart(self):
        program = self.paired()
        with mock.patch.object(journal, "read", lambda: "one line\nand another"):
            program.send(type="journal")
            self.assertEqual(program.read(), {"type": "journal", "text": "one line\nand another"})
        self.assertFalse(self.restarted.is_set())
        program.send(type="restart")
        self.assertTrue(self.restarted.wait(3))

    def test_only_music_that_was_started_now_counts_as_a_start(self):
        """The one that was started last gets the screen."""
        def started_at(program, running, playing, volume):
            program.send(type="state", running=running, playing=playing, volume=volume, muted=False)
            self.assertTrue(wait_until(lambda: self.seen and self.seen[-1].volume == volume))
            return self.seen[-1].started_at

        program = self.paired()
        self.assertEqual(started_at(program, True, True, 1), 0, "it played before we were started")
        started_at(program, False, False, 2)
        opened = started_at(program, True, True, 3)
        self.assertGreater(opened, 0)
        program.close()
        self.assertTrue(wait_until(lambda: not self.seen[-1].online))
        self.assertEqual(started_at(self.paired(), True, True, 4), opened, "it went on while the PC was away")

    def test_screen_and_choice(self):
        screen = {"type": "screen", "source": "sonos", "manual": False, "online": ["sonos"], "speaker": "Test"}
        self.source.tell("screen", source="sonos", manual=False, online=["sonos"], speaker="Test")
        program = self.paired()
        self.assertEqual(program.read(), screen)
        self.source.tell("screen", source="sonos", manual=False, online=["sonos"], speaker="Test")  # no news, no message
        program.send(type="show", source="pc")
        self.assertEqual(program.read(), screen, "the choice changed nothing, but it is answered")
        self.assertEqual(self.picked, ["pc"])
        self.source.tell("screen", source="pc", manual=True, online=["pc"], speaker="Test")
        self.assertEqual(program.read()["source"], "pc")

    def test_pinned_speaker(self):
        program = self.paired()
        program.send(type="pin", speaker="🫒 Move 🫒")
        program.send(type="pin", speaker=None)
        self.assertTrue(wait_until(lambda: len(self.pinned) == 2))
        self.assertEqual(self.pinned, ["🫒 Move 🫒", None])

    def test_settings_and_trying_out(self):
        self.source.tell("settings", saver="fire", dark_after=60)
        program = self.paired()
        answer = {"type": "settings", "saver": "fire", "dark_after": 60}
        self.assertEqual(program.read(), answer)
        wish = {"type": "settings", "saver": "matrix"}
        program.send(**wish)
        self.assertEqual(program.read(), answer, "nobody took the wish here, and the program sees that")
        program.send(type="try_out", saver="../../etc/passwd")
        program.send(type="try_out", saver="nixie")
        program.send(type="try_out", saver="random")
        program.send(type="try_out", saver=None)
        self.assertTrue(wait_until(lambda: len(self.picked) == 4))
        self.assertEqual(self.picked, [wish, "nixie", "random", None])

    def test_mirror(self):
        self.assertFalse(self.source.show(b"nobody is there"))
        program = self.paired()
        program.send(type="watch", on=True)
        self.assertTrue(wait_until(lambda: self.watched == [True]))
        self.assertTrue(self.source.show(b"jpeg"))
        self.assertEqual(program.read(), {"type": "mirror", "image": base64.b64encode(b"jpeg").decode()})
        self.assertTrue(wait_until(lambda: self.source.show(None)))
        self.assertEqual(program.read(), {"type": "mirror", "image": None})
        program.close()
        self.assertTrue(wait_until(lambda: self.watched == [True, False]), "nobody looks any more")

    def test_sound(self):
        self.source.tell("listen", on=True)
        program = self.paired()
        self.assertEqual(program.read(), {"type": "listen", "on": True}, "again with every connection")
        samples = numpy.linspace(-32768, 32767, 1024).astype("<i2")
        with mock.patch.object(sound, "put") as put:
            program.send(type="sound", samples=base64.b64encode(samples.tobytes()).decode())
            self.assertTrue(wait_until(lambda: put.called))
            got, = put.call_args.args
            self.assertEqual((got.shape, got[0], got.dtype), ((1024,), -1, numpy.float32))
            program.send(type="sound", samples=base64.b64encode(samples[1:].tobytes()).decode())
            self.assertIsNone(program.read(), "a piece of another size is nonsense")
            self.assertEqual(put.call_count, 1)

    def test_look_for_an_update(self):
        self.source.look_for_update()  # nobody is there, nothing happens
        program = self.paired()
        self.source.look_for_update()
        self.assertEqual(program.read(), {"type": "look_for_update"})

    def test_cover(self):
        picture = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
        picture.paste((200, 30, 30, 255), (33, 0, 267, 234))
        file = io.BytesIO()
        picture.save(file, "PNG")
        self.paired().send(type="cover", image=base64.b64encode(file.getvalue()).decode())
        self.assertTrue(wait_until(lambda: self.seen))
        cover = self.seen[-1].cover
        self.assertEqual((cover.size, cover.mode), ((240, 240), "RGB"))
        for corner in ((0, 0), (239, 239)):
            self.assertEqual(cover.getpixel(corner), (200, 30, 30), "the frame is cut off")

    def test_picture_without_a_frame_is_not_cut(self):
        file = io.BytesIO()
        Image.linear_gradient("L").rotate(90).resize((300, 300)).convert("RGB").save(file, "PNG")
        cover = covers.from_spotify(file.getvalue())
        darkest, brightest = sorted((cover.getpixel((0, 100))[0], cover.getpixel((239, 100))[0]))
        self.assertTrue(darkest < 5 and brightest > 250)
        self.assertIsNone(covers.from_spotify(b"not a picture"))

    def test_nonsense_ends_only_its_own_connection(self):
        good = self.paired()
        for nonsense in (b"GET / HTTP/1.1\r\n\r\n", b"[1]\n", b'{"type": "state"}\n', b"x" * 5000 + b"\n"):
            bad = self.connect()
            bad.socket.sendall(nonsense)
            self.assertIsNone(bad.read(), nonsense)
        good.send(type="ping")
        self.assertEqual(good.read(), {"type": "pong"})

    def test_slow_stranger_is_dropped(self):
        with mock.patch.object(pc, "HELLO_WITHIN", 0.1):
            stranger = self.connect()
            stranger.socket.sendall(b"{")
            self.assertIsNone(stranger.read())

    def test_newest_connection_wins(self):
        old = self.paired()
        old.send(type="watch", on=True)
        self.assertTrue(wait_until(lambda: self.watched == [True]))
        new = self.paired()
        self.assertIsNone(old.read())
        self.assertEqual(self.watched, [True, False], "the new one did not say that its window is open")
        new.send(type="state", running=True, playing=False, volume=None, muted=False)
        self.assertTrue(wait_until(lambda: self.seen and self.seen[-1].online))


if __name__ == "__main__":
    unittest.main()
