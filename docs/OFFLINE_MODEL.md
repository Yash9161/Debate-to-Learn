# Embedding model: install and offline use

DeepLearnEdu matches syllabus topics with NPTEL content using the sentence-transformers model **all-MiniLM-L6-v2**. It runs locally on the CPU; nothing is sent to any online service.

## Where the model lives

```
models/all-MiniLM-L6-v2/      (about 87 MB, not committed to git)
  config.json
  modules.json
  model.safetensors
  tokenizer.json
  ...
```

The folder is set by `MODEL_DIR` in `.env` (default `models/all-MiniLM-L6-v2`, relative to the project folder).

## Option A: PC with internet (one-time download)

1. Keep `ALLOW_MODEL_DOWNLOAD=1` in `.env`.
2. The first time matching runs, or when an admin clicks **Load now** on *Matching & model*, the model downloads from Hugging Face and is saved into `models/all-MiniLM-L6-v2/`.
3. After that, it loads from the folder with no internet needed.

You can also download it by hand from the project folder:

```powershell
.venv\Scripts\python.exe -c "from sentence_transformers import SentenceTransformer as S; S('sentence-transformers/all-MiniLM-L6-v2', device='cpu').save('models/all-MiniLM-L6-v2')"
```

## Option B: PC without internet

1. On any PC with internet and this project installed, run the command above, or copy the `models/all-MiniLM-L6-v2/` folder from a working installation.
2. Copy the whole `all-MiniLM-L6-v2` folder into `models/` on the target PC.
3. Set `ALLOW_MODEL_DOWNLOAD=0` in `.env`, so the app never tries the network.
4. Start the app. *Admin → Matching & model* should show **ready** after **Load now**.

The Python packages also need installing offline. On a PC with internet, run each command below from the project folder.

1. Download the packages into a `wheels` folder:

   ```powershell
   .venv\Scripts\python.exe -m pip download -r requirements-lock.txt -d wheels
   ```

2. Copy the `wheels/` folder to the target PC, then install from it there:

   ```powershell
   .venv\Scripts\python.exe -m pip install --no-index --find-links wheels -r requirements-lock.txt
   ```

Both PCs need the same Python version (3.12 or 3.13, 64-bit) for the wheels to match. `run.bat` installs from a `wheels` folder automatically when it finds one (see `docs/INSTALL.md`).

## If the model is missing or broken

- Matching and evaluation return a clear error: *"Embedding model unavailable: …"*, followed by these instructions.
- Everything else (sign-in, records, syllabi, NPTEL data, imports) keeps working.
- *Admin → Matching & model* shows the state (`ready`, `not_loaded`, `unavailable`) and the reason.

## Notes

- Package sizes: `torch` (CPU-only build) is about 200 MB. `requirements.txt` points pip at the official PyTorch CPU index to avoid the 2 GB CUDA build.
- Embeddings are cached in the database (`embeddings` table), so unchanged texts are never encoded twice.
- Similarity scores are evidence of related content, not proof that an NPTEL module covers a syllabus topic.

## Multimodal models

The multimodal step (Admin → *Multimodal AI*) uses two more local models. Both are optional: without them the app keeps
working, recommendations use text, records, score history and faculty input, and the page says which model is missing.

| Model | Folder | Size | Used for |
|---|---|---|---|
| faster-whisper **base** (MIT) | `models/faster-whisper-base/` (`model.bin`, `config.json`, …) | about 145 MB | turning the first minutes of an intro video's speech into text |
| CLIP **ViT-B/32** via sentence-transformers | `models/clip-ViT-B-32/` (`modules.json`, …) | about 600 MB | comparing key frames and thumbnails with syllabus topics |

They follow the same rules as the text model: loaded from `models/` with no network; downloaded once into that folder
on the first analysis only when `ALLOW_MODEL_DOWNLOAD=1`; never downloaded while recommendations are being made.

Download them by hand (PC with internet, from the project folder):

```powershell
.venv\Scripts\python.exe -c "from faster_whisper.utils import download_model as d; d('base', output_dir='models/faster-whisper-base')"
.venv\Scripts\python.exe -c "from sentence_transformers import SentenceTransformer as S; S('sentence-transformers/clip-ViT-B-32', device='cpu').save('models/clip-ViT-B-32')"
```

For a PC without internet, copy both folders into `models/` and set `ALLOW_MODEL_DOWNLOAD=0`.
