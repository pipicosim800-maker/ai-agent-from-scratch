import argparse
import os

from loop import Limits, StopRun, run


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Очікую додатне ціле число.")
    return number


def main():
    defaults = Limits()
    parser = argparse.ArgumentParser(description="Кілька інструментів і цикл агента.")
    parser.add_argument("question")
    parser.add_argument("--max-steps", type=positive, default=defaults.max_steps)
    parser.add_argument("--max-tool-calls", type=positive, default=defaults.max_tool_calls)
    parser.add_argument("--max-tokens", type=positive, default=defaults.max_tokens)
    parser.add_argument("--max-output-tokens", type=positive, default=defaults.max_output_tokens)
    args = parser.parse_args()
    if not os.getenv("OPENAI_API_KEY", "").strip():
        parser.exit(1, "Задайте OPENAI_API_KEY у поточному терміналі.\n")
    # Імпорт тут дає змогу тестувати ядро без установленого SDK.
    from openai import APIConnectionError, APIStatusError, OpenAI

    model = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")
    limits = Limits(args.max_steps, args.max_tool_calls,
                    args.max_tokens, args.max_output_tokens)
    try:
        with OpenAI(timeout=30.0, max_retries=0) as client:
            print(run(client, model, args.question, limits))
    except StopRun as error:
        parser.exit(2, f"Зупинка агента: {error}\n")
    except APIConnectionError:
        parser.exit(1, "Не вдалося з'єднатися з OpenAI API.\n")
    except APIStatusError as error:
        parser.exit(1, f"OpenAI API повернув HTTP {error.status_code}.\n")


if __name__ == "__main__":
    main()
