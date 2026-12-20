param(
    [string]$VenvPath = ".venv",
    [ValidateSet("auto", "nvidia", "torch", "cpu")]
    [string]$GpuRuntime = "auto",
    [string]$TorchVersion = "2.11.0+cu128",
    [string]$TorchIndexUrl = "https://download.pytorch.org/whl/cu128",
    [string]$CublasSpec = "nvidia-cublas-cu12>=12.4,<13",
    [string]$CudnnSpec = "nvidia-cudnn-cu12>=9.5,<10",
    [string]$CudaRuntimeSpec = "nvidia-cuda-runtime-cu12>=12.4,<13"
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvDir = Join-Path $root $VenvPath
$python = Join-Path $venvDir "Scripts\python.exe"
$pip = Join-Path $venvDir "Scripts\pip.exe"

function Invoke-Checked {
    param(
        [scriptblock]$Command
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $LASTEXITCODE"
    }
}

function Test-NvidiaGpu {
    if (Get-Command "nvidia-smi" -ErrorAction SilentlyContinue) {
        return $true
    }
    try {
        $gpus = Get-CimInstance Win32_VideoController -ErrorAction Stop
        foreach ($gpu in $gpus) {
            if ($gpu.Name -match "NVIDIA") {
                return $true
            }
        }
    } catch {
    }
    return $false
}

if (-not (Get-Command "python" -ErrorAction SilentlyContinue)) {
    throw "python not found in PATH (Python 3.12 is recommended)"
}
$baseVersion = (& python -c "import sys; print('%d.%d.%d' % sys.version_info[:3])").Trim()
$versionParts = $baseVersion.Split(".")
if ([int]$versionParts[0] -lt 3 -or ([int]$versionParts[0] -eq 3 -and [int]$versionParts[1] -lt 10)) {
    throw "Python 3.10+ is required, found $baseVersion"
}
if (-not ($versionParts[0] -eq "3" -and $versionParts[1] -eq "12")) {
    Write-Warning "Python 3.12 is recommended, found $baseVersion"
}

if (-not (Test-Path $python)) {
    Write-Host "Creating virtual environment at $venvDir..."
    Invoke-Checked { python -m venv $venvDir }
}

Write-Host "Upgrading pip in $venvDir..."
Invoke-Checked { & $python -m pip install --upgrade pip }

Write-Host "Installing overlay requirements..."
Invoke-Checked { & $pip install -r (Join-Path $root "requirements.txt") }

$hasGpu = Test-NvidiaGpu
$runtime = $GpuRuntime.ToLowerInvariant()
if ($runtime -eq "auto") {
    if ($hasGpu) {
        $runtime = "nvidia"
    } else {
        $runtime = "cpu"
    }
}

if ($runtime -eq "cpu") {
    if ($hasGpu) {
        Write-Host "NVIDIA GPU detected, but GpuRuntime=cpu was requested: skipping GPU runtime."
    } else {
        Write-Host "No NVIDIA GPU detected: skipping GPU runtime (CPU int8 mode will be used)."
    }
} elseif ($runtime -eq "nvidia") {
    if (-not $hasGpu) {
        Write-Warning "NVIDIA GPU was not detected, but GpuRuntime=nvidia was requested; installing anyway."
    }
    Write-Host "Installing slim CUDA runtime (cuBLAS + cuDNN + CUDA runtime wheels, without torch)..."
    Invoke-Checked { & $pip install $CublasSpec $CudnnSpec $CudaRuntimeSpec }
} elseif ($runtime -eq "torch") {
    $installedTorchVersion = ""
    try {
        $installedTorchVersion = (& $python -c "import importlib.util as u; import sys; spec=u.find_spec('torch'); print(__import__('torch').__version__ if spec else '')").Trim()
    } catch {
        $installedTorchVersion = ""
    }

    if ($installedTorchVersion -ne $TorchVersion) {
        Write-Host "Installing CUDA-enabled torch runtime ($TorchVersion)..."
        Invoke-Checked { & $pip install --index-url $TorchIndexUrl "torch==$TorchVersion" }
    } else {
        Write-Host "CUDA-enabled torch runtime already installed: $installedTorchVersion"
    }
}

Write-Host "Probing Whisper runtime..."
$probeScript = @'
import ctypes
import json
import os
import sys
from pathlib import Path

site_packages = Path(sys.prefix) / "Lib" / "site-packages"
dll_dirs = [
    site_packages / "torch" / "lib",
    site_packages / "ctranslate2",
]
nvidia_root = site_packages / "nvidia"
if nvidia_root.is_dir():
    dll_dirs.extend(sorted(nvidia_root.glob("*/bin")))
for dll_dir in dll_dirs:
    if os.name == "nt" and dll_dir.is_dir():
        os.add_dll_directory(str(dll_dir))

import ctranslate2

loader = ctypes.WinDLL if os.name == "nt" else ctypes.CDLL
details = {}
groups = [
    ["cublas64_12.dll", "cublasLt64_12.dll", "cudnn64_9.dll", "cudnn_ops64_9.dll", "cudnn_cnn64_9.dll"],
    ["cublas64_12.dll", "cublasLt64_12.dll", "cudnn_ops_infer64_8.dll", "cudnn_cnn_infer64_8.dll"],
]

ready_group = None
for group in groups:
    group_ok = True
    for lib in group:
        try:
            loader(lib)
            details[lib] = "ok"
        except OSError as err:
            details[lib] = str(err)
            group_ok = False
    if group_ok:
        ready_group = group
        break

print(json.dumps({
    "python": sys.executable,
    "ctranslate2": ctranslate2.__version__,
    "cuda_devices": ctranslate2.get_cuda_device_count(),
    "cudnn_ready": ready_group is not None,
    "ready_group": ready_group,
    "cudnn": details,
}, ensure_ascii=False, indent=2))
'@

$probeOutput = $probeScript | & $python -
if ($LASTEXITCODE -ne 0) {
    throw "Whisper runtime probe failed with exit code $LASTEXITCODE"
}
$probeOutput | ForEach-Object { Write-Host $_ }

try {
    $probe = ($probeOutput -join "`n") | ConvertFrom-Json
    if ($probe.cuda_devices -gt 0 -and $probe.cudnn_ready) {
        Write-Host "GPU runtime is ready ($($probe.cuda_devices) CUDA device(s), cuDNN OK)."
    } else {
        Write-Host "GPU runtime is not ready: the overlay will run on CPU (int8)."
    }
} catch {
    Write-Warning "Could not parse the runtime probe output."
}

Write-Host "Environment setup complete."
