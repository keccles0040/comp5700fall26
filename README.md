# COMP 5700 Course Project: Security Requirements Change Detector

NOTE: THE PROJECT WAS NOT FULLY COMPLETED. TASK 3 WAS NOT FINISHED IN TIME AND HAS NOT BEEN UPLOADED TO THIS REPO.
THE PYTHON BINARY FILE WAS TOO LARGE TO UPLOAD TO GITHUB DUE TO SOME CUDA LIBRARIES, IT CAN BE OBTAINED THROUGH THE LINK BELOW
https://auburnit-my.sharepoint.com/:u:/p/kaidon/IQBlPYt61Qe2R7yDRJM1oQXeAaji9nqRxrW3N8ceGo5E3dQ?e=dtA0b6

This tool finds the key data elements (KDEs) in two CIS Docker Benchmark PDFs
with an LLM, then reports how those KDEs differ between the two documents.

## Team

| Name          | Banner ID | University email   |
|---------------|-----------|--------------------|
| Kaidon Eccles | 904220032 | kae0040@auburn.edu |
## LLM used

**Gemma-3-1B** `google/gemma-3-1b-it`, with greedy decoding.

## Repository layout

| Path | Contents |
|------|----------|
| `src/extractor.py` | Task-1: `load_documents`, `build_zero_shot_prompt`, `build_few_shot_prompt`, `build_chain_of_thought_prompt`, `extract_kdes`, `dump_llm_outputs` |
| `src/comparator.py` | Task-2: `load_yaml_files`, `compare_element_names`, `compare_element_requirements` |
| `tests/` | One test for each of the nine functions (pytest) |
| `main.py` | Command-line entry point, also used as the PyInstaller entry point |
| `PROMPT.md` | The zero-shot, few-shot and chain-of-thought prompts (regenerate with `python scripts/make_prompt_md.py`) |
| `comp5700.spec` | PyInstaller build spec |
| `.github/workflows/tests.yml` | GitHub Action that runs all tests |
| `docker-cis-v0.pdf`, `docker-cis-v1.pdf`, `docker-cis-v2.pdf` | Input documents (CIS Docker Benchmark v1.6.0, v1.7.0 and v1.8.0) |

## How it works

1. **Extractor (Task-1).** The tool checks each input PDF: it must exist, have a `.pdf` extension and a `%PDF-` header, be under 50 MB, parse, and contain CIS recommendations. It pulls out every recommendation and sends them to Gemma in groups of 10. Each group is sent once with each prompt type. The KDEs from all three prompt types are merged. Any requirement ID the model returns that was not in the prompt is thrown away. The output is one YAML file per document plus `llm_outputs.txt`, which logs every prompt and response.
2. **Comparator (Task-2).** The tool loads both YAML files and writes two files:
   - `element_name_differences.txt`: KDE names found in only one of the two files.
   - `element_requirement_differences.txt`: `NAME,REQU` rows for requirements that differ.
3. **Executor (Task-3).** NOT COMPLETED

## Running from source 

Gemma-3-1B is a gated model. Accept its license at <https://huggingface.co/google/gemma-3-1b-it>, then log in once with `hf auth login`.

```bash
python3 -m venv comp5700-venv
source comp5700-venv/bin/activate          # Windows: comp5700-venv\Scripts\activate
pip install -r requirements.txt
hf auth login

python main.py docker-cis-v0.pdf docker-cis-v1.pdf   # one pair
python main.py --all                                  # the five TA input pairs
python -m pytest -v                                   # tests
```

Results go to `outputs/<doc1>_vs_<doc2>/`. If the same file is given twice, the YAML files are named `<doc>-1-kdes.yaml` and `<doc>-2-kdes.yaml`.

Optional flags:
- `--prompt-types zero-shot few-shot chain-of-thought`
- `--chunk-size 10`
- `--max-new-tokens 512`
- `--output-dir outputs`
- `--input-dir .` (used with `--all`)

## Binary (PyInstaller)

```bash
source comp5700-venv/bin/activate
pip install -r requirements.txt
pyinstaller comp5700.spec --noconfirm
./dist/comp5700/comp5700 --all --input-dir .          # Windows: dist\comp5700\comp5700.exe
./dist/comp5700/comp5700 docker-cis-v1.pdf docker-cis-v2.pdf
```

The binary still needs Hugging Face access to Gemma: run `hf auth login` or set `HF_TOKEN`. It uses a GPU when CUDA is available and the CPU otherwise.

TA input combinations (all run by `--all`):

| Input | Documents |
|-------|-----------|
| 1 | docker-cis-v0.pdf, docker-cis-v1.pdf |
| 2 | docker-cis-v0.pdf, docker-cis-v2.pdf |
| 3 | docker-cis-v1.pdf, docker-cis-v2.pdf |
| 4 | docker-cis-v1.pdf, docker-cis-v1.pdf |
| 5 | docker-cis-v2.pdf, docker-cis-v2.pdf |

## Continuous integration

GitHub can't detect a local `git pull`. Instead, `.github/workflows/tests.yml` runs every test on each push and pull request, including on forks, and can also be started by hand. Those are the events that change what a contributor pulls. The tests replace Gemma with a fake model, so CI doesn't need a Hugging Face token.
