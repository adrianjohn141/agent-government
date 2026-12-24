import http.client
import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from town import brain


def reply(content, finish="stop"):
    return {"choices": [{"finish_reason": finish, "message": {"content": content}}]}


class Ask(unittest.TestCase):
    def ask(self, replies, check=lambda r: r):
        self.sent, queue = [], list(replies)

        def post(body):
            self.sent.append(body)
            return queue.pop(0)
        return brain.ask("role", "task", {"speech": {"type": "string"}}, check, post)

    def test_good_reply(self):
        self.assertEqual(self.ask([reply('{"speech": "hi"}')]), {"speech": "hi"})
        self.assertEqual(self.sent[0]["reasoning_effort"], "none")

    def test_bad_replies_are_asked_again_with_the_reason(self):
        self.assertEqual(self.ask([reply("not json"), reply("{}", "length"), reply('{"speech": "ok"}')]), {"speech": "ok"})
        self.assertIn("too long", self.sent[2]["messages"][1]["content"])

    def test_gives_up_with_a_clear_error(self):
        def refuse(_):
            raise ValueError("bad plan")
        with self.assertRaisesRegex(brain.BadReply, "bad plan"):
            self.ask([reply(json.dumps({}))] * 3, refuse)

    def test_model_not_running_or_cut_off(self):
        for problem in (ConnectionRefusedError(), http.client.IncompleteRead(b"x")):
            with patch("urllib.request.urlopen", side_effect=problem), self.assertRaises(brain.ModelAsleep):
                brain.ask("role", "task", {})

    def test_a_question_that_is_too_long_is_skipped_not_repeated_for_ever(self):
        error = urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b"exceeds the context length"))
        self.addCleanup(error.close)
        with patch("urllib.request.urlopen", side_effect=error), self.assertRaises(brain.BadReply):
            brain.ask("role", "task", {})
