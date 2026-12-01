import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from loop import Limits, StopRun, run
from toolbox import call_key, run_tool


def call(name="calculate", args=None, call_id="c1"):
    arguments = args if isinstance(args, str) else json.dumps(
        args or {"operation": "multiply", "a": 17, "b": 23})
    return NS(type="function_call", name=name, arguments=arguments, call_id=call_id)


def response(rid, tool=None, text="", tokens=10, status="completed"):
    return NS(id=rid, output=[] if tool is None else [tool], output_text=text,
              status=status, usage=NS(total_tokens=tokens))


class FakeClient:
    def __init__(self, *answers):
        self.answers = iter(answers)
        self.requests = []
        self.responses = self

    def create(self, **request):
        self.requests.append(request)
        return next(self.answers)


def execute(client, limits=None):
    return run(client, "fake-model", "тест", limits=limits, log=lambda _: None)


class AgentTests(unittest.TestCase):
    def test_two_tools_and_linked_outputs(self):
        client = FakeClient(
            response("r1", call(call_id="calc")),
            response("r2", call("current_time", {"timezone": "Europe/Kyiv"}, "clock")),
            response("r3", text="Готово"))
        self.assertEqual(execute(client), "Готово")
        self.assertNotIn("previous_response_id", client.requests[0])
        for request, previous, cid in zip(client.requests[1:], ("r1", "r2"), ("calc", "clock")):
            self.assertEqual(request["previous_response_id"], previous)
            output = request["input"][0]
            self.assertEqual(output["type"], "function_call_output")
            self.assertEqual(output["call_id"], cid)
            self.assertTrue(json.loads(output["output"])["ok"])
            self.assertEqual(request["tool_choice"], "auto")
            self.assertFalse(request["parallel_tool_calls"])
            self.assertEqual(request["instructions"], client.requests[0]["instructions"])
        self.assertEqual(json.loads(client.requests[1]["input"][0]["output"])["result"], 391)

    def test_dependent_calculations(self):
        client = FakeClient(
            response("r1", call(args={"operation": "power", "a": 17, "b": 3})),
            response("r2", call(args={"operation": "mod", "a": 4913, "b": 50}, call_id="c2")),
            response("r3", text="13"))
        self.assertEqual(execute(client), "13")
        results = [json.loads(r["input"][0]["output"])["result"] for r in client.requests[1:]]
        self.assertEqual(results, [4913, 13])

    def test_text_without_tools(self):
        client = FakeClient(response("r1", text="Вітаю"))
        self.assertEqual(execute(client), "Вітаю")
        self.assertEqual(len(client.requests), 1)

    def test_repeat_with_different_json_format(self):
        client = FakeClient(response("r1", call()), response("r2", call(
            args='{"b":23, "a":17, "operation":"multiply"}', call_id="other")))
        with patch("loop.run_tool", wraps=run_tool) as handler:
            with self.assertRaisesRegex(StopRun, "Повтор"):
                execute(client)
            self.assertEqual(handler.call_count, 1)
        self.assertEqual(len(client.requests), 2)

    def test_step_limit_stops_before_last_tool(self):
        client = FakeClient(*(response(f"r{i}", call(args={
            "operation": "add", "a": i, "b": 1})) for i in range(6)))
        with patch("loop.run_tool", wraps=run_tool) as handler:
            with self.assertRaisesRegex(StopRun, "ліміт кроків"):
                execute(client)
            self.assertEqual(handler.call_count, 5)
        self.assertEqual(len(client.requests), 6)

    def test_tool_call_budget(self):
        client = FakeClient(response("r1", call()), response("r2", call(
            args={"operation": "add", "a": 1, "b": 2})))
        with self.assertRaisesRegex(StopRun, "ліміт викликів"):
            execute(client, Limits(max_tool_calls=1))
        self.assertEqual(len(client.requests), 2)

    def test_token_budget_is_cumulative(self):
        client = FakeClient(response("r1", call(), tokens=10), response("r2", text="391", tokens=10))
        with self.assertRaisesRegex(StopRun, "поріг токенів"):
            execute(client, Limits(max_tokens=20))
        self.assertEqual(len(client.requests), 2)

    def test_incomplete_or_empty_response(self):
        for item in (response("r1", status="incomplete"), response("r1")):
            with self.subTest(item=item):
                with self.assertRaises(StopRun):
                    execute(FakeClient(item))

    def test_missing_usage(self):
        item = response("r1", text="391")
        item.usage = None
        with self.assertRaisesRegex(StopRun, "usage"):
            execute(FakeClient(item))

    def test_unexpected_batch(self):
        item = response("r1", call())
        item.output.append(call(call_id="c2"))
        with self.assertRaisesRegex(StopRun, "один виклик"):
            execute(FakeClient(item))

    def test_error_is_sent_to_model(self):
        client = FakeClient(response("r1", call(args={"operation": "divide", "a": 10, "b": 0})),
                            response("r2", text="Ділення на нуль"))
        self.assertEqual(execute(client), "Ділення на нуль")
        self.assertFalse(json.loads(client.requests[1]["input"][0]["output"])["ok"])

    def test_invalid_arguments(self):
        cases = [
            ("missing", "{}"), ("calculate", "{"), ("calculate", "[]"),
            ("calculate", '{"operation":"add","a":1,"b":2,"extra":0}'),
            ("calculate", '{"operation":"add","a":true,"b":2}'),
            ("calculate", '{"operation":"add","a":NaN,"b":2}'),
            ("calculate", '{"operation":"add","a":1e309,"b":2}'),
            ("calculate", '{"operation":[],"a":1,"b":2}'),
            ("calculate", '{"operation":"power","a":10,"b":100000}'),
            ("calculate", '{"operation":"power","a":-8,"b":0.5}'),
            ("calculate", '{"operation":"mod","a":10,"b":0}'),
            ("current_time", '{"timezone":"No/Such_Zone"}'),
            ("current_time", '{"timezone":123}'),
        ]
        for name, arguments in cases:
            with self.subTest(name=name, arguments=arguments):
                self.assertFalse(run_tool(name, arguments)["ok"])

    def test_limits_validation(self):
        for field in vars(Limits()):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    Limits(**{field: 0})

    def test_bad_json_repeat_key(self):
        self.assertEqual(call_key("calculate", "{"), ("calculate", "{"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
