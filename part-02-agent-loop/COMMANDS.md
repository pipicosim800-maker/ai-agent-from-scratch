# Команди частини 2

Працюйте з каталогу part-02-agent-loop. Повні пояснення та команди введення ключа — у статті DOU_agent_part_02_loop.md.

## Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python test_loop.py
read -r -s -p 'OpenAI API key: ' OPENAI_API_KEY
printf '\n'
export OPENAI_API_KEY
.venv/bin/python agent.py 'Скільки буде 17 у степені 3 за модулем 50, і котра зараз година в Києві?'
.venv/bin/python agent.py 'Піднеси 17 до степеня 3 калькулятором' --max-steps 1
echo $?
unset OPENAI_API_KEY
```

## Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe test_loop.py
$secret = Read-Host "OpenAI API key" -AsSecureString
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new("", $secret).Password
$secret.Dispose()
Remove-Variable secret
.\.venv\Scripts\python.exe agent.py "Скільки буде 17 у степені 3 за модулем 50, і котра зараз година в Києві?"
.\.venv\Scripts\python.exe agent.py "Піднеси 17 до степеня 3 калькулятором" --max-steps 1
$LASTEXITCODE
Remove-Item Env:OPENAI_API_KEY
```

Коди виходу: 0 — текстова відповідь, 2 — керована зупинка, 1 — помилка API або відсутній ключ. Поведінка моделі з auto не гарантована; точні зупинки перевіряє test_loop.py.
