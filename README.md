# HardwareMind

HardwareMind is a local-first Streamlit assistant for inspecting the computer
running it. It supports Linux, Windows, and macOS with platform-aware
collectors, Pydantic validation, a fixed allow-list of read-only tools, and a
local Ollama model for natural-language answers.

The operating-system dropdown identifies which platform the user wants to
inspect. HardwareMind only reads the local host: selecting a different OS
shows instructions to run the app on that OS; it does not pretend to inspect a
remote or virtual machine.

## Features

- CPU model, physical/logical core counts, architecture, frequency, and current
  utilization where reported by the OS.
- Total/available memory and mounted storage capacity and utilization.
- GPU discovery using Linux `lspci`, Windows display-adapter registry entries,
  or macOS `system_profiler`; missing utilities and unknown fields are clearly
  reported.
- Detailed system specifications displayed in readable tables, including
  per-volume storage details.
- Operating system/version, kernel, architecture, and uptime.
- Safe tool registry: the model can call only six predefined no-argument
  functions. No LLM-generated shell commands are executed.
- Ollama is restricted to a loopback URL. Hardware information stays local.
- Follow-up context and short-lived cached readings; refresh clears the cache.
- Optional local SQLite conversation persistence.
- Diagnostics and cautious upgrade suggestions. No compatibility guarantees
  are made without verified hardware data.

## Prerequisites

- Python 3.11 or later.
- Ollama installed and running locally, with a model pulled (default
  `llama3.2:3b`).
- Linux, Windows, or macOS. Hardware inspection runs against the OS hosting
  this app; OS-specific data availability varies by hardware and permissions.

No Docker, cloud services, paid APIs, or administrator access for ordinary
inspection are required. On Linux, `lspci` is optional; without it GPU presence
is reported as unknown.

## Windows (PowerShell)

Install Ollama from the [official Windows download page](https://ollama.com/download/windows)
if it is not already installed. The Windows application normally starts the
local service. Pull a model:

```powershell
ollama pull llama3.2:3b
```

In the project directory:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
$env:OLLAMA_MODEL = "llama3.2:3b"
streamlit run app.py
```

If PowerShell blocks activation:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Windows processor and graphics names are read from standard Windows registry
hardware entries. No PowerShell or shell commands are launched for inspection.

## Linux

Run the app on the Linux computer whose hardware you want to inspect:

```bash
sudo apt update
sudo apt install -y python3 python3-venv pciutils
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Install Ollama using the [official Linux installation guide](https://ollama.com/download/linux).
If Ollama's local service is not already running, start `ollama serve` in a
separate terminal. Pull the model:

```bash
ollama pull llama3.2:3b
```

Then start HardwareMind:

```bash
. .venv/bin/activate
export OLLAMA_MODEL=llama3.2:3b
streamlit run app.py
```

## macOS

Install Ollama from the [official download page](https://ollama.com/download/mac)
and Python 3.11 or later. Pull a local model:

```bash
ollama pull llama3.2:3b
```

In the project directory:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
export OLLAMA_MODEL=llama3.2:3b
streamlit run app.py
```

HardwareMind uses macOS `sysctl`/`system_profiler` with fixed arguments for
available CPU/GPU details. The OS may omit model identifiers on some devices.

## WSL2 and virtual machines

WSL2 is a Linux execution environment, so selecting Linux is valid only when
HardwareMind is running inside WSL2. Its hardware readings reflect the devices
exposed to that environment. Similarly, a virtual machine reports virtualized
hardware, not necessarily the host's physical inventory.

## Platform selector and privacy

The selector defaults to the detected host OS. If another OS is selected, the
app hides collected metrics and disables chat until the selection matches the
local machine. This is intentional: a dropdown cannot switch operating
systems or grant remote hardware access.

Configuration is read from environment variables; `.env` is not loaded
automatically:

- `OLLAMA_BASE_URL` defaults to `http://127.0.0.1:11434`; only localhost and
  loopback IP addresses are accepted.
- `OLLAMA_MODEL` defaults to `llama3.2:3b`.
- Set `HARDWAREMIND_HISTORY_DB` to a local SQLite filename to opt in to
  persistent chat history. If unset, messages stay in Streamlit session
  memory. Example (PowerShell):

  ```powershell
  $env:HARDWAREMIND_HISTORY_DB = "$HOME\.hardwaremind\conversations.sqlite3"
  ```

Hardware results are sent only to the local Ollama endpoint. No telemetry,
personal files, passwords, or cloud APIs are used. SQLite history stores
conversation messages locally and should be enabled only if desired.

## Tests

```powershell
python -m pytest -q
```

Or, from an activated Linux/macOS virtual environment:

```bash
python -m pytest -q
```

Unit tests mock hardware and Ollama responses; collectors reject unsupported
platforms and the platform-selection UI prevents misrepresenting other
machines.

## Demo and screenshots

1. Start Ollama and make sure the selected model is available (`ollama list`).
2. Run `streamlit run app.py` on a supported OS.
3. Show the detected operating system in the sidebar, view the dashboard, ask
   “What processor does my computer have?” and then “How many cores does it
   have?”, inspect system information, refresh, and view diagnostics.
4. Demonstrate selecting another OS: the app explains that it must be run on
   that machine and does not display mismatched hardware data.
5. Capture screenshots from the actual OS being demonstrated; never present
   one system's hardware as another platform's data.

## Project layout

```text
ai/                 Ollama client, question routing, and safe tool registry
hardware/            Cross-platform local hardware collectors
models/schemas.py    Pydantic validation models
tests/               Pytest unit and safety tests
app.py               Streamlit UI
database.py          Optional local SQLite conversation history
```
"# Hardware-Assistant" 
