import json
import math
import operator
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

OPERATIONS = {
    "add": operator.add, "subtract": operator.sub,
    "multiply": operator.mul, "divide": operator.truediv,
    "power": operator.pow, "mod": operator.mod,
}


def calculate(operation, a, b):
    if not isinstance(operation, str) or operation not in OPERATIONS:
        raise ValueError("Невідома операція.")
    if any(type(v) not in (int, float) for v in (a, b)):
        raise ValueError("a та b мають бути числами, не bool.")
    if any(not math.isfinite(v) or abs(v) > 1e12 for v in (a, b)):
        raise ValueError("Очікую скінченні числа з модулем до 10^12.")
    if operation == "power" and abs(b) > 100:
        raise ValueError("Модуль показника степеня має бути не більший за 100.")
    result = OPERATIONS[operation](a, b)
    if type(result) not in (int, float) or not math.isfinite(result):
        raise ValueError("Результат має бути дійсним скінченним числом.")
    return {"ok": True, "result": result}


def current_time(timezone):
    if not isinstance(timezone, str) or not timezone.strip():
        raise ValueError("Очікую назву часового поясу IANA.")
    now = datetime.now(ZoneInfo(timezone))
    return {"ok": True, "timezone": timezone, "iso": now.isoformat(timespec="seconds")}


TOOLS = {
    "calculate": {
        "description": "Apply one operation to a then b. Use for calculations. "
                       "Absolute operands <= 1e12; absolute power exponent <= 100.",
        "properties": {
            "operation": {"type": "string", "enum": list(OPERATIONS)},
            "a": {"type": "number"}, "b": {"type": "number"},
        },
        "handler": calculate,
    },
    "current_time": {
        "description": "Read current system time in an IANA timezone, e.g. Europe/Kyiv.",
        "properties": {"timezone": {"type": "string"}},
        "handler": current_time,
    },
}


def tool_specs():
    return [{
        "type": "function", "name": name,
        "description": tool["description"], "strict": True,
        "parameters": {
            "type": "object", "properties": tool["properties"],
            "required": list(tool["properties"]), "additionalProperties": False,
        },
    } for name, tool in TOOLS.items()]


def reject_constant(value):
    raise ValueError(f"Недопустиме значення JSON: {value}.")


def load_arguments(arguments):
    data = json.loads(arguments, parse_constant=reject_constant)
    if not isinstance(data, dict):
        raise ValueError("Аргументи мають бути JSON-об'єктом.")
    return data


def call_key(name, arguments):
    try:
        normalized = json.dumps(load_arguments(arguments), sort_keys=True,
                                ensure_ascii=False, allow_nan=False)
    except (ValueError, OverflowError, RecursionError):
        normalized = arguments
    return name, normalized


def run_tool(name, arguments):
    if name not in TOOLS:
        return {"ok": False, "error": "Невідомий інструмент."}
    try:
        data = load_arguments(arguments)
        tool = TOOLS[name]
        if data.keys() != tool["properties"].keys():
            raise ValueError("Неправильний набір полів аргументів.")
        return tool["handler"](**data)
    except ZeroDivisionError:
        return {"ok": False, "error": "Ділення або остача від ділення на нуль."}
    except OverflowError:
        return {"ok": False, "error": "Число виходить за підтримуваний діапазон."}
    except ZoneInfoNotFoundError:
        return {"ok": False, "error": "Невідомий часовий пояс або відсутня база tzdata."}
    except (ValueError, RecursionError) as error:
        return {"ok": False, "error": str(error)}
