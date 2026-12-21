# Whisper Overlay

от автора: Изначально делалось как full agentic work + вообще это был тест workflow..

RU | [EN](#english)

Лёгкий Windows overlay для записи с микрофона и быстрой расшифровки речи через Whisper. Проект умеет работать локально через `faster-whisper`, автоматически использовать GPU при готовом runtime и безопасно откатываться на CPU, если CUDA недоступна.

## Возможности

- Локальная расшифровка через `faster-whisper` (включая `large-v3-turbo` и `distil-large-v3`)
- Автоопределение `GPU/CPU` без падений
- Поддержка CUDA-стека внутри `.venv`: лёгкие колёса cuBLAS/cuDNN или `torch` CUDA
- Live partial transcription во время записи
- Финальная расшифровка после остановки записи
- Горячая клавиша для старта и остановки + переназначаемая кнопка мыши (M4 / M5 / средняя / выкл)
- Быстрые фразы / snippets (блок можно скрыть в настройках)
- Автокопирование результата (через системный буфер обмена Windows — текст не пропадает после закрытия overlay)
- Опциональный OpenAI-compatible endpoint fallback
- Защита от запуска второго экземпляра
- Простой запуск через `.bat`

## Как это выглядит

Overlay показывает:

- текущую модель Whisper
- текущий runtime (`CUDA float16` или `CPU int8`)
- live-статус записи
- промежуточный текст во время записи
- финальный текст после обработки

## Почему проект удобный

- Не требует отдельной системной установки CUDA/cuDNN, если Python GPU-стек уже установлен в `.venv`
- Не падает, если GPU-runtime недоступен: просто переключается на CPU
- Хранит пользовательские настройки отдельно от репозитория
- Не запускается дважды: второй экземпляр покажет сообщение и закроется
- Подходит для диктовки, заметок, саппорта, быстрых ответов и голосового ввода

## Что входит в репозиторий

- `whisper_overlay.py` — основное приложение overlay
- `requirements.txt` — Python-зависимости
- `requirements-dev.txt` — зависимости для тестов
- `setup_overlay_env.ps1` — сборка локального окружения
- `run_overlay.bat` — быстрый запуск
- `tests/` — unit-тесты (`pytest`)
- `LICENSE` — MIT
- `.gitignore`

## Требования

- Windows
- Python 3.12 (минимум 3.10)
- NVIDIA GPU — опционально

## Установка

Открой PowerShell в папке проекта и выполни:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup_overlay_env.ps1
```

По умолчанию (`-GpuRuntime auto`) скрипт:

- создаёт `.venv`
- ставит Python-зависимости
- если найден NVIDIA GPU — ставит лёгкий CUDA-рантайм (`nvidia-cublas-cu12`, `nvidia-cudnn-cu12`, `nvidia-cuda-runtime-cu12`) без ~3 ГБ `torch`
- если NVIDIA GPU не найден — GPU-рантайм не ставится, overlay работает на CPU (`int8`)
- проверяет, готов ли Whisper runtime для GPU, и печатает итог

Дополнительные параметры:

```powershell
# классический вариант с torch CUDA (по умолчанию 2.11.0+cu128)
powershell -ExecutionPolicy Bypass -File .\setup_overlay_env.ps1 -GpuRuntime torch

# принудительно только CPU (без GPU-рантайма)
powershell -ExecutionPolicy Bypass -File .\setup_overlay_env.ps1 -GpuRuntime cpu

# свой индекс/версия torch
powershell -ExecutionPolicy Bypass -File .\setup_overlay_env.ps1 -GpuRuntime torch -TorchVersion "2.11.0+cu128" -TorchIndexUrl "https://download.pytorch.org/whl/cu128"
```

## Запуск

```bat
run_overlay.bat
```

## GPU и CPU

Если GPU runtime доступен, приложение использует `CUDA`.

Если нужные библиотеки недоступны или GPU-стек не готов, приложение автоматически переключается на `CPU`, не ломая workflow. Если в настройках явно указан CUDA-тип вычислений (`float16`, `int8_float16`), при откате на CPU он приводится к поддерживаемому (`float32` / `int8`).

## Локальные модели

Если рядом есть папка `models/` с CTranslate2-моделью Whisper, overlay использует её.

Если локальной модели нет, можно работать с именем модели вроде `large-v3`, `large-v3-turbo` или `distil-large-v3` и использовать стандартный механизм загрузки/кеша `faster-whisper`.

## Настройки

Пользовательские настройки сохраняются в:

```text
~/.whisper_support.json
```

Там хранятся:

- модель
- язык
- hotkey
- кнопка мыши (`mouse_button`: `x1` = M4, `x2` = M5, `middle`, `none` = выкл)
- прозрачность (0.3–1.0)
- snippet-фразы и показ блока быстрых фраз (`show_snippets`)
- `chunk_sec` и `partial_context_sec` (live-окно)
- backend (`auto` / `local` / `endpoint`), endpoint и `endpoint_timeout_sec`
- настройки backend/runtime (`device`, `compute_type`)

В окне настроек кнопку мыши можно переназначить: нажать «Назначить» и затем нужную боковую (M4/M5) или среднюю кнопку мыши; «Выкл» отключает реакцию на мышь, «Сохранить» применяет выбор. Галочка «Показывать быстрые фразы» скрывает или возвращает блок сниппетов.

## Endpoint fallback

По умолчанию в конфиге есть endpoint:

```text
http://localhost:8000/v1/audio/transcriptions
```

Если нужен только локальный Whisper, можно оставить локальный backend и не использовать endpoint вообще.

Таймаут запроса — 5 секунд на соединение + `endpoint_timeout_sec` (по умолчанию 120 секунд) на чтение ответа.

## Тесты

```powershell
pip install -r requirements-dev.txt
python -m pytest tests -q
```

## Лицензия

MIT — см. `LICENSE`.

---

## English

Lightweight Windows overlay for microphone recording and fast Whisper transcription. The app can run locally with `faster-whisper`, automatically use GPU when the runtime is ready, and safely fall back to CPU when CUDA is unavailable.

## Features

- Local transcription with `faster-whisper` (including `large-v3-turbo` and `distil-large-v3`)
- Automatic `GPU/CPU` runtime detection
- CUDA runtime support inside `.venv`: slim cuBLAS/cuDNN wheels or CUDA-enabled `torch`
- Live partial transcription while recording
- Final transcription after stopping recording
- Hotkey-based start/stop + rebindable mouse button (M4 / M5 / middle / off)
- Quick text snippets (the block can be hidden in settings)
- Auto-copy support (written via the Windows clipboard API, so text survives app exit)
- Optional OpenAI-compatible endpoint fallback
- Single-instance guard
- Simple `.bat` launcher

## What You See

The overlay shows:

- current Whisper model
- current runtime (`CUDA float16` or `CPU int8`)
- live recording status
- partial text while recording
- final transcription result

## Why It Is Handy

- No separate system-wide CUDA/cuDNN installation is required if the Python GPU stack is already present inside `.venv`
- No hard crash when GPU runtime is unavailable: it falls back to CPU
- User settings stay outside the repository
- A second instance refuses to start and shows a message instead
- Useful for dictation, notes, support work, quick replies, and general voice input

## Repository Contents

- `whisper_overlay.py` — main overlay application
- `requirements.txt` — Python dependencies
- `requirements-dev.txt` — test dependencies
- `setup_overlay_env.ps1` — local environment setup
- `run_overlay.bat` — quick launcher
- `tests/` — unit tests (`pytest`)
- `LICENSE` — MIT
- `.gitignore`

## Requirements

- Windows
- Python 3.12 (3.10 minimum)
- NVIDIA GPU is optional

## Setup

Open PowerShell in the project folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup_overlay_env.ps1
```

With the default `-GpuRuntime auto` the script:

- creates `.venv`
- installs Python dependencies
- if an NVIDIA GPU is detected, installs the slim CUDA runtime (`nvidia-cublas-cu12`, `nvidia-cudnn-cu12`, `nvidia-cuda-runtime-cu12`) instead of the ~3 GB `torch` stack
- if no NVIDIA GPU is detected, skips the GPU runtime and runs in CPU mode (`int8`)
- probes whether the Whisper GPU runtime is ready and prints a summary

Extra options:

```powershell
# legacy torch CUDA runtime (defaults to 2.11.0+cu128)
powershell -ExecutionPolicy Bypass -File .\setup_overlay_env.ps1 -GpuRuntime torch

# force CPU only (no GPU runtime installed)
powershell -ExecutionPolicy Bypass -File .\setup_overlay_env.ps1 -GpuRuntime cpu

# custom torch index/version
powershell -ExecutionPolicy Bypass -File .\setup_overlay_env.ps1 -GpuRuntime torch -TorchVersion "2.11.0+cu128" -TorchIndexUrl "https://download.pytorch.org/whl/cu128"
```

## Run

```bat
run_overlay.bat
```

## GPU and CPU Behavior

If the GPU runtime is available, the app uses `CUDA`.

If the required libraries are missing or the GPU stack is not ready, the app automatically switches to `CPU` instead of breaking. Explicit CUDA-only compute types (`float16`, `int8_float16`) are mapped to CPU-friendly ones (`float32` / `int8`) on fallback.

## Local Models

If a local `models/` folder contains a CTranslate2 Whisper model, the overlay will use it.

If no local model is available, you can still use a model name such as `large-v3`, `large-v3-turbo` or `distil-large-v3` and rely on the standard `faster-whisper` download/cache flow.

## Settings

User settings are stored in:

```text
~/.whisper_support.json
```

This file can contain:

- model selection
- language
- hotkey
- mouse button (`mouse_button`: `x1` = M4, `x2` = M5, `middle`, `none` = off)
- opacity (0.3–1.0)
- snippets and whether the quick phrases block is shown (`show_snippets`)
- `chunk_sec` and `partial_context_sec` (live window)
- backend (`auto` / `local` / `endpoint`), endpoint and `endpoint_timeout_sec`
- backend/runtime settings (`device`, `compute_type`)

In the settings window you can rebind the mouse button: click "Назначить" and press the desired side (M4/M5) or middle mouse button; "Выкл" disables mouse triggering and "Сохранить" applies the choice. The "Показывать быстрые фразы" checkbox hides or restores the snippets block.

## Endpoint Fallback

The default config contains this endpoint:

```text
http://localhost:8000/v1/audio/transcriptions
```

If you want a fully local workflow, just keep using the local Whisper backend and ignore the endpoint.

Request timeout is 5 seconds to connect plus `endpoint_timeout_sec` (120 seconds by default) to read the response.

## Tests

```powershell
pip install -r requirements-dev.txt
python -m pytest tests -q
```

## License

MIT — see `LICENSE`.
