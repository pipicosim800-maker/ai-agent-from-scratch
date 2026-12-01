import json
from dataclasses import dataclass

from toolbox import call_key, run_tool, tool_specs

INSTRUCTIONS = (
    "Відповідай українською. Для обчислень використовуй calculate, "
    "для поточного часу — current_time. Не вигадуй час. "
    "Виконуй залежні дії послідовно, спираючись на результати інструментів. "
    "Якщо інструмент повернув помилку, виправ аргументи або поясни її. "
    "Не повторюй той самий виклик з тими самими аргументами. "
    "Коли даних достатньо, дай фінальну відповідь."
)


@dataclass(frozen=True)
class Limits:
    max_steps: int = 6
    max_tool_calls: int = 8
    max_tokens: int = 20_000
    max_output_tokens: int = 1_500

    def __post_init__(self):
        if any(type(v) is not int or v < 1 for v in vars(self).values()):
            raise ValueError("Усі ліміти мають бути додатними цілими числами.")


class StopRun(RuntimeError):
    """Керована зупинка виконання політикою рантайму."""


def run(client, model, question, limits=None, log=print):
    limits = limits or Limits()
    previous_id = None
    pending = question
    seen = set()
    used_tokens = tool_calls = 0

    for step in range(1, limits.max_steps + 1):
        request = dict(
            model=model, instructions=INSTRUCTIONS, input=pending,
            tools=tool_specs(), tool_choice="auto", parallel_tool_calls=False,
            store=True, max_output_tokens=limits.max_output_tokens,
        )
        if previous_id is not None:
            request["previous_response_id"] = previous_id
        response = client.responses.create(**request)
        if response.usage is None:
            raise StopRun("API не повернув usage: бюджет невідомий.")
        used_tokens += response.usage.total_tokens
        log(f"[крок {step}] status={response.status}; токенів разом={used_tokens}")
        if used_tokens >= limits.max_tokens:
            raise StopRun("Досягнуто поріг токенів після відповіді API.")
        if response.status != "completed":
            raise StopRun(f"Відповідь не завершена: {response.status}.")

        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            if response.output_text.strip():
                return response.output_text
            raise StopRun("Немає ні виклику інструмента, ні текстової відповіді.")
        if len(calls) != 1:
            raise StopRun("Очікував щонайбільше один виклик за крок.")
        if step == limits.max_steps:
            raise StopRun("Досягнуто ліміт кроків; результат дії вже нікуди передати.")
        if tool_calls >= limits.max_tool_calls:
            raise StopRun("Досягнуто ліміт викликів інструментів.")

        call = calls[0]
        key = call_key(call.name, call.arguments)
        if key in seen:
            raise StopRun(f"Повтор виклику {call.name} з тими самими аргументами.")
        seen.add(key)
        tool_calls += 1
        log(f"[крок {step}] виклик {call.name} {call.arguments}")
        output = json.dumps(run_tool(call.name, call.arguments),
                            ensure_ascii=False, allow_nan=False)
        log(f"[крок {step}] результат {output}")
        pending = [{"type": "function_call_output", "call_id": call.call_id,
                    "output": output}]
        previous_id = response.id

    raise StopRun("Досягнуто ліміт кроків.")
