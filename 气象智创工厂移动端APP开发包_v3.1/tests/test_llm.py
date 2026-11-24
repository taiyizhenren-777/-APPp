import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "app"))

import llm  # noqa: E402


class _FakeResponse:
    def __init__(self, payload, status=200):
        self._data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.status = status

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_error(code, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return urllib.error.HTTPError("http://x", code, "err", {}, io.BytesIO(body))


class NormalizeTest(unittest.TestCase):
    def test_normalize_key(self):
        self.assertEqual(llm.normalize_key(" sk-abc123 "), "sk-abc123")
        self.assertEqual(llm.normalize_key("Bearer sk-abc123"), "sk-abc123")
        self.assertEqual(llm.normalize_key("bearer  sk-abc"), "sk-abc")
        self.assertEqual(llm.normalize_key('"sk-abc"'), "sk-abc")
        self.assertEqual(llm.normalize_key("Bearer sk-abc\n"), "sk-abc")
        self.assertEqual(llm.normalize_key("token sk-abc"), "tokensk-abc")  # 只去掉 Bearer
        self.assertEqual(llm.normalize_key("Authorization: Bearer sk-abc"), "sk-abc")

    def test_deepseek_base_url(self):
        self.assertEqual(
            llm.normalize_endpoint("https://api.deepseek.com", "deepseek"),
            "https://api.deepseek.com/v1/chat/completions",
        )
        self.assertEqual(
            llm.normalize_endpoint("https://api.deepseek.com/v1", "deepseek"),
            "https://api.deepseek.com/v1/chat/completions",
        )
        self.assertEqual(
            llm.normalize_endpoint("api.deepseek.com", "deepseek"),
            "https://api.deepseek.com/v1/chat/completions",
        )
        self.assertEqual(
            llm.normalize_endpoint("", "deepseek"),
            "https://api.deepseek.com/v1/chat/completions",
        )

    def test_full_url_kept(self):
        url = "https://api.deepseek.com/v1/chat/completions"
        self.assertEqual(llm.normalize_endpoint(url, "deepseek"), url)

    def test_custom_provider(self):
        self.assertEqual(
            llm.normalize_endpoint("https://my.host/v1", "custom"),
            "https://my.host/v1/chat/completions",
        )
        self.assertEqual(
            llm.normalize_endpoint("https://my.host/x/chat/completions", "custom"),
            "https://my.host/x/chat/completions",
        )

    def test_qwen_base(self):
        self.assertEqual(
            llm.normalize_endpoint(
                "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen"),
            "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        )

    def test_candidates_dedupe(self):
        items = llm.endpoint_candidates("https://a.com/v1")
        self.assertEqual(items[0], "https://a.com/v1")
        self.assertIn("https://a.com/v1/chat/completions", items)
        self.assertEqual(len(items), len(set(items)))


class ChatTest(unittest.TestCase):
    def test_success(self):
        fake = _FakeResponse({"choices": [{"message": {"content": "你好"}}]})
        with mock.patch.object(llm.urllib.request, "urlopen", return_value=fake):
            result = llm.chat([{"role": "user", "content": "hi"}],
                              "https://a.com/v1/chat/completions", "m", "sk-1")
        self.assertEqual(result["content"], "你好")
        self.assertEqual(result["model"], "m")

    def test_content_list(self):
        fake = _FakeResponse({"choices": [{"message": {"content": [
            {"type": "text", "text": "第一段"}, {"type": "text", "text": "第二段"}]}}]})
        with mock.patch.object(llm.urllib.request, "urlopen", return_value=fake):
            result = llm.chat([], "https://a.com/v1/chat/completions", "m", "")
        self.assertEqual(result["content"], "第一段第二段")

    def test_401_message_surfaced(self):
        error = _http_error(401, {"error": {"message": "Authentication Fails, Your api key is invalid"}})
        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(llm.LlmError) as ctx:
                llm.chat([], "https://api.deepseek.com/v1/chat/completions", "m", "bad")
        self.assertIn("401", ctx.exception.message)
        self.assertIn("Authentication Fails", ctx.exception.message)
        self.assertEqual(ctx.exception.status, 401)

    def test_404_falls_back_to_next_candidate(self):
        calls = []

        def fake_urlopen(request, timeout=45):
            calls.append(request.full_url)
            if len(calls) == 1:
                raise _http_error(404, {"error": {"message": "not found"}})
            return _FakeResponse({"choices": [{"message": {"content": "ok"}}]})

        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=fake_urlopen):
            result = llm.chat([], "https://a.com/v1", "m", "k")
        self.assertEqual(result["content"], "ok")
        self.assertGreaterEqual(len(calls), 2)

    def test_no_endpoint(self):
        with self.assertRaises(llm.LlmError):
            llm.chat([], "", "m", "k")

    def test_no_model(self):
        with self.assertRaises(llm.LlmError):
            llm.chat([], "https://a.com/v1/chat/completions", "", "k")

    def test_network_error(self):
        with mock.patch.object(llm.urllib.request, "urlopen",
                               side_effect=urllib.error.URLError("boom")):
            with self.assertRaises(llm.LlmError) as ctx:
                llm.chat([], "https://a.com/v1/chat/completions", "m", "k")
        self.assertIn("连不上", ctx.exception.message)


if __name__ == "__main__":
    unittest.main()