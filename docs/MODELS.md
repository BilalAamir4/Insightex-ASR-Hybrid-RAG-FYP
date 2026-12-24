# Models

Table version of `config/models.yaml` (the registry is authoritative). Never choose a model whose status is `pending` or `undecided`; the user makes final model calls.

## Registry

| Key | Model | Runtime / device | Status | Peak VRAM (MiB) | Decision / notes |
|---|---|---|---|---|---|
| asr | faster-whisper (checkpoint not chosen; candidates `Systran/faster-whisper-medium`, `Systran/faster-whisper-large-v3`) | CTranslate2, CUDA fp16 | pending | not recorded (large-v3: 5,530 in the 10-minute run) | Waits on WER evaluation |
| llm | Ollama `qwen3.5:latest` (9.7B Q4_K_M, id `6488c96fa5fa`) | Ollama on Windows, CUDA | pending | 7,566 at `num_ctx` 8192 | Fallback candidate Gemma 4 E4B; unload with `keep_alive: 0` |
| embedding | `BAAI/bge-m3` (1024-d, 30 s windows) | sentence-transformers, CUDA | decided, built (M5) | 1,142.4 MiB torch-allocated peak encoding 23 windows in fp16 (11 Oct 2026, `docs/evidence/m5/`); 1,365 to 1,383 MiB above the nvidia-smi baseline. Questions run on the CPU in the API process: 2.3 GiB RAM | `docs/reports/Embedding_Report.md`, `docs/adr/0001-bge-m3.md`. Rejected (tied): `Qwen/Qwen3-Embedding-0.6B` |
| reranker | `BAAI/bge-reranker-v2-m3`, revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` (downloaded 24 Dec 2026, 2,293,567,489 bytes) | transformers, CPU fp32 in the API process | pending (only candidate of the ADR-0061 decision 9 gate; not built, not run) | none (CPU) | `docs/adr/0061-m9-router-gates-and-test-lectures.md` decision 9 |
| ocr_vlm | PaddleOCR-VL (0.9B), folder `PaddleOCR-VL-1.6` | Paddle, CUDA, `~/envs/paddleocr-vl` | optional | about 3,097 allocated; about 7,950 reserved by the allocator | `docs/reports/OCR_report.md`; gated on a 30-frame bake-off |

## Storage map

| What | Master / location | Runtime location |
|---|---|---|
| HuggingFace models (bge-m3, Qwen3-Embedding-0.6B, faster-whisper medium and large-v3, bge-reranker-v2-m3) | `${INSIGHTEX_MODEL_CACHE_MASTER}/huggingface` (`/mnt/e/FYP/cache`) | `${HF_HOME}` (`~/cache/huggingface`, ext4) |
| Ollama models | `E:\FYP\LLMs` (Windows `OLLAMA_MODELS`) | served by Windows Ollama at `localhost:11434` |
| PaddleX / PaddleOCR-VL | `${INSIGHTEX_MODEL_CACHE_MASTER}/paddlex` (about 302 MB) | `~/.paddlex` (about 1,985 MB). The difference is unresolved. |
| Pip / torch caches | `${INSIGHTEX_MODEL_CACHE_MASTER}/pip` | `~/cache/pip`, `~/cache/torch` |

Do not point runtime caches at `/mnt/e` (DrvFS loads were measured 3.5x to 7.4x slower). Weights are never stored in the repo.

## VRAM budget (RTX 3070, 8,192 MiB)

Measured values from `docs/ENVIRONMENT.md` and the old `ENV_AUDIT_REPORT.md` (removed 2026-10-07, in git history). The Windows desktop holds about 1,000 MiB at idle.

| Stage | Peak (MiB) | Note |
|---|---|---|
| Whisper large-v3, 10 min | 5,530 | verified 3 Oct 2026 |
| Ollama qwen3.5, `num_ctx` 8192 | 7,566 | leaves 626 MiB |
| bge-m3 | 1,142 (allocated peak); 1,365 to 1,383 above baseline | M5, 11 Oct 2026, `docs/evidence/m5/` (the earlier 3,089 was not re-run and is superseded) |
| PaddleOCR-VL | about 7,950 reserved (about 3,097 used) | allocator behaviour; 2 of 5 probe runs hung (`OCR_report.md`) |

Contract: never run two CUDA stages at once. Each stage is its own subprocess and exits fully before the next starts. Free VRAM first (`ollama ps`, then `ollama stop <model>`).

Note (24 Dec 2026): newer `huggingface_hub` versions store large files in the master cache as symlinks into a shared `hub/blobs/<xx>/` folder, so `cp -ru` copies only the links. For the reranker, the three linked blobs were copied into the runtime model folder as real files (`cp -L`); both copies were then checked blob by blob.
