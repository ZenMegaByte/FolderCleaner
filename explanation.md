# How a Python agent learns to empty a folder

Imagine you open a folder and see two directories. One is empty. The other contains a file. You can remove the empty directory first, or you can clear both directories in one go. Which move saves work?

That small decision is what this project teaches a program to make. If you know Python functions, loops, and dictionaries, you already know enough to follow the example.

- [Try a preview](#try-a-preview)
- [Follow one cleanup](#follow-one-cleanup)
- [Architecture](#architecture)
  - [Folder structure and file purposes](#folder-structure-and-file-purposes)
  - [How the parts work together](#how-the-parts-work-together)
  - [Tech stack](#tech-stack)
  - [Design choices and trade-offs](#design-choices-and-trade-offs)
- [Understand Q-learning with three numbers](#understand-q-learning-with-three-numbers)
- [Read main.py in the order it runs](#read-mainpy-in-the-order-it-runs)
- [Run the agent with Ollama](#run-the-agent-with-ollama)
  - [Install and start Ollama](#1-install-and-start-ollama)
  - [Choose a model for your GPU](#2-choose-a-model-for-your-gpu)
  - [Download and check the model](#3-download-and-check-the-model)
  - [Preview and run the cleaner](#4-preview-and-run-the-cleaner)
  - [Follow a model decision through the code](#5-follow-a-model-decision-through-the-code)
  - [Troubleshoot Ollama](#6-troubleshoot-ollama)
- [Read test_main.py and see what each test proves](#read-test_mainpy-and-see-what-each-test-proves)
- [Build a support agent](#build-a-support-agent)
- [Offer the service to five companies](#offer-the-service-to-five-companies)

## Try a preview

**A normal run permanently deletes everything inside `FolderShouldBeCleaned` next to `main.py`.** The folder itself stays. There is no confirmation prompt, trash bin, or undo.

Use Python 3.10 or newer on Linux. The default version uses only Python's **standard library**, the modules that come with Python. It also reads `/proc`, a special directory where Linux provides information about running programs.

The commands in this first section use the built-in score table. **To have a language model choose the tools, [jump to the Ollama guide](#run-the-agent-with-ollama).**

From the project directory, start with a **dry run**. That means the program prints what it would do and leaves your files alone.

```bash
python main.py --dry-run
```

A line like `Would unlink_files: 'random.py' (file_or_link)` means that file is marked for deletion. A line saying `remove_trees` covers the named directory **and everything inside it**, even when the preview only shows the directory name.

To practice real deletion in disposable folders, run the tests instead.

```bash
python -m unittest -v
```

Only when you're ready to empty the actual folder, run this command.

```bash
python main.py
```

Each run starts fresh and exits when finished. Close programs that write to this folder first. A file added after your preview could be deleted during the real run.

## Follow one cleanup

A **directory** is a folder. An **entry** is one name inside a directory. **Top-level** means directly inside the folder we're cleaning. In this made-up example there are three top-level entries. The file `output.txt` is one level deeper.

```text
FolderShouldBeCleaned/
├── .env
├── logs/
└── build/
    └── output.txt
```

An **agent** is a program that looks at its surroundings, picks an action to reach a goal, takes that action, and looks again. Here the surroundings are the folder, and the goal is zero entries.

A **tool** is an operation the agent is allowed to use. One call can handle a whole group of entries. The code calls that group a **batch**.

| Tool in the code | What one call does | Cost in practice points |
| --- | --- | ---: |
| `unlink_files` | Removes top-level files, links, and other entries that aren't directories. Includes hidden files like `.env`. | 1 |
| `remove_empty_dirs` | Removes all empty top-level directories. | 1 |
| `remove_trees` | Removes all top-level directories, empty or full, including everything inside them. A directory and all its descendants form a **tree**. | 3 |

The costs are numbers the programmer chose to make simple actions preferable when they do the same job. They don't measure seconds, money, or file size.

Here's what the default agent does with the example.

| What the agent sees | What it chooses | What changes |
| --- | --- | --- |
| A file, an empty directory, and a full directory | `unlink_files` | `.env` disappears. |
| An empty directory and a full directory | `remove_trees` | `logs/`, `build/`, and `output.txt` disappear together. |
| Nothing | Stop | The last scan confirms the folder is empty. |

If you started with just the empty `logs/`, the agent would pick `remove_empty_dirs`. Both directory tools would finish the job, and this one costs fewer points.

**What did the agent actually learn?** It learned how to rank the tools in different situations. The programmer supplied the goal, the costs, the effects of each tool, and the code that deletes things. The agent has no way to judge whether a file is valuable. A folder of family photos and a folder of throwaway files can look identical to it.

## Architecture

**Architecture** describes how a program divides up the work and how its parts communicate. In this project, the key design decision is who gets to choose **what to do** and who gets to decide **which files to touch**. The score table or Ollama chooses a tool. Python controls the folder, finds the matching names, and checks the result.

### Folder structure and file purposes

The top folder, `FolderClean/`, is the project. The smaller folder inside it, `FolderShouldBeCleaned/`, holds the data the agent works on.

```text
FolderClean/
├── main.py
├── test_main.py
├── explanation.md
└── FolderShouldBeCleaned/
    ├── random.py
    ├── random.txt
    └── … other sample files
```

| File or directory | What it's for | When you use it |
| --- | --- | --- |
| [`main.py`](main.py) | Contains the entire cleaner, including the decision logic, Linux folder checks, and deletion tools. | Run it to preview or clean. Open it to change how the agent behaves. |
| [`test_main.py`](test_main.py) | Creates disposable folders and checks seven behaviors, including how the cleaner handles links, errors, and unexpected model replies. | Run `python -m unittest -v` after a code change. |
| `explanation.md` | This guide. The `.md` extension means Markdown, a text format that supports headings, links, and code examples. | Read it to learn the design or look up a command. |
| `FolderShouldBeCleaned/` | The fixed target next to `main.py`. The program expects it to exist and keeps the folder itself. | Put only disposable material here. A real run attempts to remove everything inside. |
| `random.py`, `random.txt`, and the other `random.*` files | Empty examples with different filename extensions. The cleaner treats them all as data. | Try a preview and notice that the cleaner handles `random.py` the same way as `random.txt`. It never runs the sample Python file. |

The [support agent tutorial](#build-a-support-agent) asks you to create `agent.py` for a reusable loop and `support.py` for the ticket example. Those are optional exercises. Save them beside `main.py`, **outside the cleanup folder**.

### How the parts work together

The cleaner uses a **single-agent design**. One function, [`clean()`](main.py#L133), coordinates each step. Even with Ollama enabled, the same function stays in charge of the loop.

```text
Terminal command
       |
       v
main()  Read options and open the fixed target
       |
       v
clean()  Start with a scan from observe()
       |
       v
Any work left?  ── no ──> Check the result and exit
       |
      yes
       v
Choose one available tool
       ├── Default     Look up the highest score in Python
       └── --ollama    Ask the local model and check its reply
       |
       v
Match that tool to names from the scan
       ├── Preview     Print the plan and update the list in memory
       └── Real run    Change the folder and scan it again
       |
       └── Return to “Any work left?”
```

The diagram shows the usual path. A failed deletion goes on a list of names to skip. If every remaining name has failed, the loop ends and reports incomplete cleanup. The limit of 12 batches also keeps the loop from running forever if another program keeps adding files.

To see what crosses the boundary between Python and the model, imagine a file named `budget.csv`. Python records `{"budget.csv": "file_or_link"}`. In Ollama mode the question includes a count of one `file_or_link` and the available tool description. The model can answer `{"tool": "unlink_files"}`. Python then looks up `budget.csv` in its own scan. That division lets you switch decision makers without giving the model a way to supply a path.

### Tech stack

A **tech stack** is the set of languages, libraries, and services that make an application work. The default cleaner runs with Python and Linux alone.

| Job | Technology | Why it's here |
| --- | --- | --- |
| Run the program | Python 3.10+ on Linux | Runs the loop and uses Linux's `/proc` information to check directory boundaries. |
| Read terminal options | Python's `argparse` and `sys` | Read `--dry-run` and `--ollama` and report success or failure to the terminal. |
| Work with folders | `pathlib`, `os`, and `contextlib` | Locate the project, scan entries, perform deletions, and close open directories even after errors. |
| Choose a tool by default | `random` and a Python dictionary | Practice on simulated folders and store scores using [Q-learning](#understand-q-learning-with-three-numbers). |
| Choose a tool using a language model | Optional [Ollama](#run-the-agent-with-ollama) and a model such as `qwen3:4b` | Run the model in a separate program on the same computer. Python uses `Counter` to summarize entries and `http.client` and `json` to exchange messages with it. |
| Check behavior | `unittest`, `unittest.mock`, `tempfile`, and `subprocess` | Create temporary projects, simulate failures and model replies, and run a copy of the cleaner from another directory. |

### Design choices and trade-offs

| Choice | Benefit | Cost or limit |
| --- | --- | --- |
| Keep the cleaner in one Python file | You can trace a whole run without jumping between files. | Adding many more tools would make the file harder to navigate. |
| Use a feedback loop, meaning each scan informs the next move | The agent can notice a directory created during cleanup. | A real run may delete files added after you previewed it. |
| Offer two ways to choose a tool | The default works offline with no setup. Ollama lets you experiment with language-model decisions using the same tools. | Ollama needs a running server and a downloaded model. Waiting for a reply adds time to each batch. |
| Keep progress in memory for one run | No database, saved scores, or cleanup history to maintain. | After an interruption, the next run starts with a fresh scan. Earlier deletions cannot be undone. |

**How could the design grow?** Suppose you wanted a second program that reports folder contents without deleting anything. You could move `directory()`, `mount_id()`, and `observe()` into a shared `scanner.py`. Both programs could import the scanner, while only the cleaner would contain deletion code. That's a practical reason to split a project into modules, the Python files you import to reuse code. The current project keeps those functions in `main.py`.

## Understand Q-learning with three numbers

Think of a Python dictionary that answers one question. **Given what I see right now, how good is this move?** Here are three scores from the actual program, rounded for readability.

| Situation | Move | Score |
| --- | --- | ---: |
| Only empty directories | Remove empty directories | 9 |
| Empty and full directories | Remove all directories and their contents | 7 |
| Empty and full directories | Remove only empty directories first | 5.3 |

The last two rows explain the choice in our example. Seven beats 5.3. Now we can give the parts their technical names.

| Term | Meaning in this program |
| --- | --- |
| **State** | A summary of what the agent sees. It records whether there are files or links, empty directories, and full directories. One file and a hundred files give the same yes-or-no answer. |
| **Action** | One move, such as calling `remove_trees`. |
| **Reward** | Points earned immediately after a move. Finishing earns 10 points. Every move also pays its cost. |
| **Q-value** | The estimated score for picking one action in one state, including what the agent expects to earn on later moves. You can remember Q as “quality of this move.” |
| **Policy** | The rule for choosing a move. During a real run, pick the available tool with the highest Q-value. |

**Reinforcement learning** means learning from the rewards that follow actions. **Q-learning** is a way to do that by updating a score for each situation and move. **Tabular** just means the scores fit in a table. In Python, the entire table is a dictionary named `q`, with a pair `(state, action)` as the key.

### Where do 9, 7, and 5.3 come from?

- **9** comes from finishing with the cheap tool. Earn 10 and pay 1.
- **7** comes from finishing with the more expensive tool. Earn 10 and pay 3.
- **5.3** comes from removing the empty directories first when a full one remains. Pay 1 now. The next move is worth 7. The program gives future points 90% of their value, so the calculation is `-1 + 0.9 * 7 = 5.3`.

That 0.9 is the **discount factor**. It controls how much later rewards count today. The 5.3 is a score, not a probability of success.

### Watch the table learn

In [`train_policy()`](main.py#L25), the computer practices on pretend folders. This is a **simulation**. It represents a folder using a few labels in memory. No files are created or deleted during practice.

Three yes-or-no questions give `2 × 2 × 2 = 8` possible states. The program draws 3,000 practice situations, skips already empty ones, and tries a randomly chosen tool on the others. The number 42 in `random.Random(42)` is a **seed**, a starting value that lets us repeat the same sequence of practice choices.

Here's the important calculation from line 41, spread across two lines.

```python
target = reward + 0.9 * future
q[state, action] = old + 0.5 * (target - old)
```

`future` is the best score currently known for the next situation. `old` is the previous score for this move, starting at zero. The 0.5 is the **learning rate**. It tells the program to move halfway from the old score to the new estimate each time.

Suppose a move finishes the job for 7 points. There are no more moves, so `future` is zero. The first time the program tries it, the score moves from 0 to 3.5. Next time it moves to 5.25, then 6.125, and eventually very close to 7. That's how the table gets its numbers.

Try this in a Python session opened in the project directory. It trains the table and prints only the tools that can help with the example. Importing `main` doesn't start cleanup.

```python
from main import TOOLS, train_policy

q = train_policy()
state = frozenset({"empty_dir", "nonempty_dir"})
for tool, (covered, cost) in TOOLS.items():
    if covered & state:
        print(tool, round(q[state, tool], 2))
```

```text
remove_empty_dirs 5.3
remove_trees 7.0
```

Remove `"nonempty_dir"` from the example and run it again. Which tool wins now?

The default agent rebuilds this small table on every run and discards it when the program exits. It learns only from practice. It keeps no history of your real folders. A fixed sequence of Python commands could also empty this folder. The point of this project is to see how a program can learn which action to choose.

## Read main.py in the order it runs

Open [main.py](main.py) beside this section. Python reads the function definitions from top to bottom, but the first call that starts the program is at the bottom.

### 1. Start at the bottom and find the right folder

[Lines 205–206](main.py#L205) explain why the earlier example can safely import `train_policy`.

```python
if __name__ == "__main__":
    sys.exit(main())
```

When you run `python main.py`, Python sets `__name__` to `"__main__"` and calls `main()` through this block. When another file does `import main`, the condition is false. That distinction also lets the tests prepare a disposable folder before calling the program.

In [`main()`, lines 174–202](main.py#L174), `argparse` reads command-line options, the extra words you type after the script name. `--dry-run` turns on the preview. `--ollama` takes the name of a language model. The program then checks that it's running on Linux.

[Lines 13–22](main.py#L13) hold the settings. In `Path(__file__).resolve().parent`, `__file__` points to the script, `resolve()` finds its full location, and `parent` gets the folder containing it. That's why starting the script from a different directory still cleans the folder next to the script. `TARGET` fixes the folder name, `MAX_STEPS` caps the number of batches at 12, and `TOOLS` holds the three sets of effects and their costs.

### 2. Open the directory and check the boundary

[`directory()` and `mount_id()`, lines 88–104](main.py#L88), handle the Linux details. The reason for these checks is simple. Something that looks like a folder inside the target could actually lead somewhere else.

| Code or term | What it means |
| --- | --- |
| `fd`, short for **file descriptor** | A small number Linux gives the program when it opens a file or directory. The number refers to that open object. |
| `dir_fd=parent` | Look up a name inside this already opened parent directory. |
| **Symbolic link**, or **symlink** | A name that points to another path. A link inside the folder can be removed while leaving its destination alone. |
| `O_DIRECTORY` and `O_NOFOLLOW` | Require a directory and refuse to open a symbolic link as that directory. This also protects against replacing the target itself with a link. |
| **Mount** | A place where Linux makes another filesystem or directory appear in the current folder structure. Even a second view of the same directory can have a different [mount ID](https://man7.org/linux/man-pages/man5/proc_pid_fdinfo.5.html). The code reads that number from `/proc/self/fdinfo` and refuses to cross into a different mount. |
| `@contextmanager`, `yield`, and `finally` | These make `with directory(...) as root` work. The function opens the folder, lends its number to the `with` block at `yield`, then closes it in `finally` even if something fails. |

### 3. Turn real names into a small state

[`clean()`, lines 133–146](main.py#L133), prepares the decision maker and calls [`observe()`, lines 107–118](main.py#L107). The scan uses `os.scandir` to list entries. For a directory, `next(contents, None)` looks for just one item. Finding one is enough to call it full. No file contents need to be read.

For our example, the scan returns a dictionary like this.

```python
entries = {
    ".env": "file_or_link",
    "logs": "empty_dir",
    "build": "nonempty_dir",
}
```

The program keeps names so it can act on them later. It builds `pending` by excluding names that already failed. Then it builds `state` from just the remaining labels.

Three Python expressions do most of the work here and in training.

| Expression | How to read it |
| --- | --- |
| `frozenset(pending.values())` | Keep each label once. A `frozenset` is a set that can't be edited, so Python can use it as part of a dictionary key. |
| `types & state` | Find labels shared by the tool and the current situation. An empty result means this tool can't help right now. |
| `state - covered` | During practice, remove the labels this tool handles. What remains is the pretend next state. |

### 4. Pick a tool and do the work

The default decision happens on [line 146](main.py#L146).

```python
action = max(choices, key=lambda a: policy[state, a])
```

Read that as “look up each available tool's score and give me the name of the highest-scoring tool.” A `lambda` is a short function. Here it takes a tool name `a` and returns its score. The variable `policy` holds the learned table.

[Lines 147–166](main.py#L147) collect the matching names into a batch. A preview uses `entries.pop(name)` to remove a name from the in-memory dictionary. A real run uses one of these operations on disk.

- `os.unlink` removes a file or link name.
- `os.rmdir` removes a directory only if it's empty.
- [`remove_tree()`, lines 121–130](main.py#L121), handles nested directories. It calls itself when it finds a subdirectory. This technique is called **recursion**. For `build/output.txt`, it deletes `output.txt` before removing `build/`. A symbolic link is removed as a link.

### 5. Check the result and report problems

After a real batch, [line 166](main.py#L166) scans again. This is how the agent notices something created during cleanup. If a deletion fails, it records the top-level name in `failed`, reports the problem, and can still try other names. A scan failure can stop the run immediately.

Remaining entries after the loop cause an error. Back in `main()`, `samestat` checks that the target name still refers to the directory the program opened. This final check can detect a replacement, but it can't undo a deletion. Use a dedicated folder and avoid moving it while the program runs.

An **exit code** is the number a program sends back to the system when it finishes. Here 0 means success and 1 means a handled cleanup failure. Bad command-line arguments can produce 2. Error messages go to `stderr`, a separate output channel from ordinary messages on `stdout`. The tests check both.

## Run the agent with Ollama

**For this laptop, start with `qwen3:4b`.** The RTX 5070 Laptop GPU has about 8 GiB of video memory. That gives this roughly 2.5 GB model room to run with the cleaner's short instructions. Step 3 shows how to verify where it actually runs.

There are three pieces to keep straight.

| Piece | Its job |
| --- | --- |
| **[Ollama](https://ollama.com/)** | Runs a service on your computer that waits for questions from other programs. |
| **`qwen3:4b`** | The **large language model** or **LLM**. It has learned from text and can respond to instructions. Here it picks one tool name. |
| **`main.py`** | Scans the folder, asks the model for a decision, checks the answer, and performs the permitted operation. |

Installing Ollama, downloading a model, and telling Python to use that model are separate steps. **The switch that connects this project to Ollama is `--ollama qwen3:4b`.** Running `python main.py` alone still uses the learned score table.

### 1. Install and start Ollama

This project runs on Linux. On this laptop that means Omarchy, based on Arch Linux, inside **WSL 2**. WSL lets you run Linux inside Windows. Use a Linux terminal for all the commands below.

First check what you have.

```bash
ollama --version
ollama list
```

If `ollama list` prints column headings, the server is already answering. An empty list means you still need to download a model. Check GPU support below even if the base installation works.

**Omarchy with NVIDIA graphics.** Check for the base package and its NVIDIA support.

```bash
pacman -Q ollama ollama-cuda
```

If either is missing, use Omarchy's package installer.

```bash
omarchy pkg add ollama ollama-cuda
```

The `ollama` package supplies the program. [`ollama-cuda`](https://archlinux.org/packages/extra/x86_64/ollama-cuda/) adds support for **CUDA**, NVIDIA's way of running calculations on the graphics processor. It can bring in several gigabytes of additional software. The base package can also run models on the main processor, or **CPU**. If you added CUDA while a server was running, restart that server so it can see the new software.

**Other Linux installations.** Choose one installation method. On a fresh system without a packaged copy, you can use [Ollama's official Linux installer](https://docs.ollama.com/linux). This downloads a script and runs it in your shell. Use it only if you trust the source.

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

**Start the server if needed.** If `ollama list` reports a connection error, run the next command and leave it running. Use a second terminal for the rest of the guide.

```bash
ollama serve
```

To restart a manual server, press Ctrl+C in its terminal and run `ollama serve` again. If Linux's background service manager, **systemd**, runs Ollama for you, use `sudo systemctl restart ollama` instead. Use one server at a time. A background service may use a different account and model directory from a server started in your terminal.

To check the exact address used by this project, run the following in your second terminal.

```bash
curl -fsS http://127.0.0.1:11434/api/version
```

A version number means the server is reachable. `127.0.0.1` means this computer. The number `11434` is the **port**, which tells the computer which service should receive the request.

### 2. Choose a model for your GPU

The **GPU** is the graphics processor. It can perform many calculations at once. **VRAM** is its fast working memory. On NVIDIA hardware, check both total and currently free memory.

```bash
nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv
```

One reading from this laptop was `NVIDIA GeForce RTX 5070 Laptop GPU, 8151 MiB, 7891 MiB`. Divide by 1,024 to convert MiB to GiB. That's about 8 GiB total and 7.7 GiB free at that moment. Games and other programs can reduce the free amount.

In WSL, try `/usr/lib/wsl/lib/nvidia-smi` if the short command isn't found. [NVIDIA's WSL guide](https://docs.nvidia.com/cuda/wsl-user-guide/index.html) explains how Windows supplies the GPU driver. Keep the display driver on the Windows side.

In `qwen3:4b`, `qwen3` names the model family and `4b` is the **tag**, or variant. Here 4B means about four billion **parameters**, the numbers the model learned during training. It doesn't mean four gigabytes of memory.

Use the [Qwen3 download sizes](https://ollama.com/library/qwen3/tags) as a starting point. Pick **one** model. These suggestions assume short requests like the cleaner's.

| Model name | Approximate download | When to try it |
| --- | ---: | --- |
| `qwen3:0.6b` | 523 MB | A quick test on a CPU or a machine with little memory. Check its decisions carefully. |
| `qwen3:1.7b` | 1.4 GB | A smaller option when only a few GiB are free or the 4B model feels slow. |
| **`qwen3:4b`** | **2.5 GB** | First choice for this 8 GiB laptop. |
| `qwen3:8b` | 5.2 GB | An optional experiment when you have more free memory. Confirm it fits before relying on it. |

Why leave room? The download size tells you how much data you fetch. While running, the model also needs space for calculations and the **context**, the text it can keep track of during a request. A [larger context uses more memory](https://docs.ollama.com/context-length). The cleaner sends a short summary even if there are thousands of files. Leave the default context setting alone for your first test.

### 3. Download and check the model

Use the same exact model name throughout. If you chose `qwen3:1.7b`, replace every `qwen3:4b` below with `qwen3:1.7b`.

```bash
ollama pull qwen3:4b
ollama list
ollama run qwen3:4b "Reply with the single word READY."
ollama ps
```

- `pull` downloads the model and stores it on disk. You need internet access for the download. You can reuse the local copy on later runs.
- `list` shows downloaded models. Check that the exact name appears.
- `run` sends a harmless question directly to the model. This checks whether it can load and reply. It has no access to the cleaner's tools. You can skip this manual test on later runs.
- `ps` shows models currently loaded in memory. Run it right after the reply. A model can remain downloaded after Ollama unloads it from memory.

Read the [`PROCESSOR` column](https://docs.ollama.com/faq) in `ollama ps`. **`100% GPU` means the whole model is loaded on the GPU.** A CPU/GPU split means some of it is in system memory. `100% CPU` means all of it is in system memory. These figures describe where the model lives, not how busy the GPU is.

If the model is split across CPU and GPU, close other GPU-heavy programs or try a smaller model. To free the current model's working memory while keeping its downloaded files, use `ollama stop qwen3:4b`. Ollama can load it again on the next request.

### 4. Preview and run the cleaner

From the directory containing `main.py`, **preview first**.

```bash
python main.py --ollama qwen3:4b --dry-run
```

This makes real model requests when there is work to do. Only the changes to the folder are simulated. For a folder containing just `random.py`, you should see something like this.

```text
Would unlink_files: 'random.py' (file_or_link)
Preview complete. Nothing deleted.
```

If the target is already empty, Python finishes without contacting Ollama. To see a model decision even when the target is empty, try the stand-alone example in step 5.

**Only run the next command if you want to permanently delete all contents of `FolderShouldBeCleaned`.** This starts a fresh scan and asks the model again. The folder itself stays in place.

```bash
python main.py --ollama qwen3:4b
```

A successful real run ends with `Verified FolderShouldBeCleaned is empty.` The model may choose a different order on a later run. Python checks the outcome by looking at the folder.

### 5. Follow a model decision through the code

Imagine the folder contains an empty `logs/` and a `build/` with one file. Here's how a single decision travels through [main.py](main.py).

**Read the model name.** [Lines 181–191](main.py#L181) put `qwen3:4b` in `args.ollama` and pass it to `clean()` as `model`. [Line 134](main.py#L134) skips training the Q-table when a model is selected.

**Offer only useful actions.** [Lines 141–146](main.py#L141) narrow the choices to `remove_empty_dirs` and `remove_trees`. There are no top-level files, so `unlink_files` isn't offered. This is the branch where the model takes over the decision.

```python
if model:
    action = ask_ollama(model, cleanup_prompt(pending, choices), choices)
else:
    action = max(choices, key=lambda a: policy[state, a])
```

**See the exact question.** Run this small experiment from the project directory. It uses a pretend folder, prints the question, and asks your local model to choose. It never calls a deletion function.

```bash
python - <<'PY'
from main import ask_ollama, cleanup_prompt

entries = {"logs": "empty_dir", "build": "nonempty_dir"}
choices = ["remove_empty_dirs", "remove_trees"]
prompt = cleanup_prompt(entries, choices)
print(prompt)
print("Model chose", ask_ollama("qwen3:4b", prompt, choices))
PY
```

The **prompt** is the text sent to the model. [`cleanup_prompt()`](main.py#L45) uses `Counter` to turn the names into counts. The model learns that one directory is empty and one is full. It receives the tool descriptions and instructions to finish in as few moves as possible. The cleaner keeps the names `logs` and `build` and all file contents out of the request.

**Send the question and read the answer.** [`ask_ollama()`, lines 56–85](main.py#L56), uses Python's built-in `http.client` to talk to [Ollama's chat API](https://docs.ollama.com/api/chat). An **API** is an agreed way for programs to ask each other for something. An **HTTP POST** is a request carrying data, here sent to `http://127.0.0.1:11434/api/chat`.

| Code | Meaning |
| --- | --- |
| `model` and `messages` | Choose the downloaded model and give it the prompt for this decision. Each request starts with a fresh message. |
| `"stream": False` | Return the whole answer at once so Python can read it in one go. |
| `format` and `enum` | **JSON** is a text format for exchanging data. A [JSON schema](https://docs.ollama.com/capabilities/structured-outputs) describes the requested shape of the answer. The `enum` lists allowed tool names. |
| `json.load(response)` | Read the outer reply from Ollama and find the text in `message.content`. |
| `json.loads(content)["tool"]` | Read the JSON inside that text. For `{"tool":"remove_trees"}`, this gives Python the string `remove_trees`. |
| `if action not in choices` | Reject an unexpected answer before invoking the tool. A model response like `../keep` can't become a file path. |

**Act and check again.** If the model chooses `remove_trees`, [lines 147–166](main.py#L147) match both directories to that tool. In preview mode Python removes their names from its temporary dictionary. In a real run it calls `remove_tree()` for each directory and scans the disk again. If the model chooses `remove_empty_dirs` first, only `logs/` goes away and Python asks again about `build/`.

### 6. Troubleshoot Ollama

| What you see | What to check |
| --- | --- |
| `ollama: command not found` | Install Ollama inside the Linux environment where you're running Python. |
| `Connection refused` | Check the version address from step 1. Start `ollama serve` if no server is listening there. |
| `address already in use` | Another process already owns the port. If the version check works, keep the existing server. |
| `Ollama returned HTTP 404 for 'qwen3:4b'` | The server answered but [couldn't find the requested resource](https://docs.ollama.com/api/errors). Run `ollama list`, check the exact tag, and run `ollama pull qwen3:4b` on the same server if it's missing. |
| `100% CPU` despite an NVIDIA GPU | Check `nvidia-smi`, the [supported hardware list](https://docs.ollama.com/gpu), and the Omarchy CUDA package in step 1. Restart the server after installing GPU support and repeat step 3. |
| Out of memory or a timeout | Try `qwen3:1.7b` and use that name in both the download and Python commands. The Python connection uses a 120-second timeout. |
| `Invalid response` or `Rejected tool choice` | Test the model with the harmless prompt in step 3, then try step 5. Python stops if it can't read or trust the tool choice. |

There is no automatic switch to Q-learning on a model error. If an error happens after a real batch has already run, earlier deletions still stand. Use `--dry-run` while diagnosing the issue.

## Read test_main.py and see what each test proves

The most revealing test asks a simple question. If a new directory appears just after the agent deletes a file, will the agent notice? We'll walk through that test first.

[Open test_main.py](test_main.py). Python's built-in testing library, `unittest`, finds the methods beginning with `test_` inside `CleanupTests`. Each method checks one behavior. An **assertion** is a statement about what must be true for a test to pass. For instance, `self.assertEqual(result, 0)` fails if the result is anything other than zero.

### How the tests keep your files out of the experiment

[`setUp()`, lines 19–28](test_main.py#L19), runs before **each** test. It creates a fresh temporary project containing a target folder and a file called `keep` outside it. If the agent strays outside the target, the test can detect the damage. `addCleanup(temp.cleanup)` tells the test runner to remove this temporary project afterward, even if an assertion fails.

[`invoke()`, lines 30–37](test_main.py#L30), lets a test call the program directly. It makes a few changes just for the duration of the `with` block.

- `patch.object(main, "PROJECT", self.project)` temporarily points the agent at the disposable project. This temporary replacement is called a **patch**.
- Patching `sys.argv`, the list of words typed on the command line, lets a test pretend you passed options such as `--dry-run`. The `*args` collects those extra words.
- `redirect_stdout` and `redirect_stderr` send the two kinds of output into `StringIO` objects. Think of each as a text file kept in memory. The test can read the messages with `getvalue()`.
- `main.main()` means “call the function named `main` inside the imported file named `main`.” Leaving the block restores the original settings.

### Walk through the new-directory test

Run just this test to see its name and result. The `-v` option asks for more detail.

```bash
python -m unittest -v test_main.CleanupTests.test_observe_again_after_action
```

Here is the key part of [lines 100–110](test_main.py#L100). The test has just created a file named `first`.

```python
unlink = os.unlink

def arrive(name, **kwargs):
    unlink(name, **kwargs)
    (self.target / "new").mkdir()

with patch.object(os, "unlink", arrive):
    self.assertEqual(self.invoke(), 0)
self.assertEqual(list(self.target.iterdir()), [])
```

1. Save the original delete function in `unlink`. Calling `os.unlink` inside `arrive` after patching would call `arrive` again and again.
2. Temporarily replace `os.unlink` with `arrive`. When the cleaner deletes `first`, the replacement performs the real deletion, then creates an empty directory called `new`. The `**kwargs` passes along named arguments like `dir_fd`.
3. Check both the program's return code and the actual directory listing. A program that blindly reports success after deleting `first` would leave `new` behind and fail the last assertion.

Now go back to [line 166 of main.py](main.py#L166). That second call to `observe(root)` is what lets the agent discover `new` and choose a different tool.

### What the other six tests check

| Test in [test_main.py](test_main.py) | Setup and expected result |
| --- | --- |
| [Run twice from another folder, lines 39–63](test_main.py#L39) | Copy the script into the temporary project and start it from another directory that has its own lookalike target. Run it twice. Only the target beside the copied script should be emptied. The original directory, the lookalike folder's file, and the outside file must survive. |
| [Preview and tool choice, lines 65–77](test_main.py#L65) | Preview one empty directory. Then add a directory with a file and preview again. The chosen tool should change from `remove_empty_dirs` to `remove_trees`. Both directories and the file must survive. |
| [Target is a link, lines 79–83](test_main.py#L79) | Replace the target with a link pointing back to the temporary project. The agent must report failure and leave `keep` in place. |
| [Different mounts, lines 85–89](test_main.py#L85) | Make two calls to `mount_id()` return 1 and 2. The agent must stop before deleting the test file. This tests the decision without having to mount a real disk. |
| [Permission denied, lines 91–98](test_main.py#L91) | Make file deletion raise `PermissionError`. The error output must mention `locked`, the agent must still remove the empty directory, and it must report failure without printing “Verified.” |
| [Ollama replies, lines 112–127](test_main.py#L112) | Give the agent a fake reply containing `../keep` and then one containing `unlink_files`. The first must be rejected and the second accepted. Inspect the outgoing message for the type label and check that the private sample name and contents are absent. |

Some of the test code looks more complicated than the cleanup itself. Here's why.

- In the first test, **CLI** means command-line interface, the way you run a program from a terminal. `subprocess.run` starts a separate Python process to exercise the real command. `cwd` sets its starting directory. `st_ino` is the directory's **inode number**, a number Linux uses to identify an object on a filesystem. The test checks that it stays the same. `os.mkfifo` creates a **named pipe**, a special entry programs can use to pass data to each other. The cleaner should remove its name without trying to read from it.
- In the last test, a **mock** is a stand-in for a real object. The fake connection lets the test choose exactly what Ollama “says.” `return_value` sets what a call gives back. `side_effect` in the earlier tests makes a call raise an error or return a sequence of different answers. `client.request.call_args.args[2]` retrieves the third argument sent to the fake connection, which contains the message being checked.

**What does a passing test suite tell you?** These seven examples behaved as expected. The Ollama test checks our handling of replies without running a real model. It can't tell you how well a specific model chooses tools. The new-directory test covers one carefully timed change. It doesn't guarantee a folder will stay empty if another program keeps writing to it.

## Build a support agent

Start with a task you can describe to a coworker. Imagine a customer says, “My dashboard takes forever and then times out.” A **timeout** means the request took longer than the system was willing to wait. A support **ticket** is the record of that customer request.

The first job is **triage**, deciding what needs attention next. Is there a known **outage**, meaning the service is unavailable? If there is, draft an update. Otherwise, ask for the **request ID**, a label the support team can use to find that particular request in the service's records. If the issue is outside this agent's scope, **escalate** it by flagging it for a person.

| Design question | Folder cleaner | Support helper |
| --- | --- | --- |
| What can it see? | Entry types | Issue, service status, existing draft |
| What can it do? | Remove groups of entries | Check status, draft a reply, flag for review |
| How does it recognize success? | A scan finds zero entries | A draft or review note exists |
| What stays outside its control? | Which folder to target | Sending a message to a customer |

### Write the loop once

Save this as `agent.py`. The functions passed in as arguments let the same loop work on different tasks.

```python
def run_agent(observe, choose, tools, done, limit=5):
    for _ in range(limit):
        state = observe()
        if done(state):
            return state
        action = choose(state)
        if action not in tools:
            raise ValueError("Unapproved action")
        tools[action]()

    state = observe()
    if not done(state):
        raise RuntimeError("Hand this case to a person")
    return state
```

In `tools[action]()`, the square brackets look up a function by name and the parentheses run it. The final observation gives the fifth action a chance to finish the job before the program asks for help.

### Give it a ticket

Save this as `support.py` beside `agent.py` and run `python support.py`. The status check uses a pretend answer so you can try it without a company account.

```python
from agent import run_agent

ticket = {"issue": "timeout", "outage": None, "draft": ""}

def check_status():
    ticket["outage"] = False  # Try True on the next run.

def choose(state):
    if state["issue"] != "timeout":
        return "escalate"
    if state["outage"] is None:
        return "check"
    return "incident" if state["outage"] else "ask_id"

tools = {
    "check": check_status,
    "incident": lambda: ticket.update(draft="We're tracking a service outage."),
    "ask_id": lambda: ticket.update(draft="Could you share the request ID?"),
    "escalate": lambda: ticket.update(draft="Internal review needed."),
}

result = run_agent(ticket.copy, choose, tools, lambda s: bool(s["draft"]))
print(result["draft"])
```

On the first pass, `None` means “we haven't checked yet.” The agent chooses `check`, which changes the answer to `False`, meaning “we checked and found no outage.” On the second pass it chooses `ask_id`. Now the draft contains text, so `bool(s["draft"])` becomes true and the loop stops.

```text
Could you share the request ID?
```

Try setting the status to `True`, then changing the issue to `"billing"`. You should see the outage draft and the internal review note on those two runs. The review note is just text. A real system would need a way to assign that ticket to a person.

### Let a model interpret the customer's words

The first version uses hand-written rules. Its weakness is easy to reproduce. Change `"timeout"` to `"My dashboard takes forever and then times out"`. The exact string comparison fails, so the agent flags it for review.

After [setting up Ollama](#run-the-agent-with-ollama), put the two example files beside `main.py`. If you downloaded a smaller model, use its exact name in place of `qwen3:4b` below. Replace the original `choose` function in `support.py` with this code.

```python
from main import ask_ollama

def choose(state):
    if state["outage"] is None:
        return ask_ollama(
            "qwen3:4b",
            f"Choose check for a timeout, else escalate. Issue: {state['issue']!r}",
            ["check", "escalate"],
        )
    return "incident" if state["outage"] else "ask_id"
```

Now the model can recognize a timeout described in everyday language. It can still misunderstand the request. Python limits its choices to checking status or flagging the case for review. Only the status check determines which customer draft is prepared. No tool here sends a reply.

For another task, change the answers in the design table. An inventory helper could read stock levels and pending orders, check a supplier, and draft a reorder. A person could approve the actual purchase.

## Offer the service to five companies

If you're a support engineer, start with one part of your work that repeats often enough to measure. For example, “I can help your team check outages and draft the first reply to timeout tickets.” The example above is a demonstration. A working service also needs real status information, a review process, and someone responsible when it fails.

1. **Show the problem and the result.** Create fictional tickets for a timeout, a known outage, an unrelated issue, and a failed status check. Demonstrate what the reviewer sees. Use only code and examples you're authorized to reuse.
2. **Run a pilot.** A pilot is a small trial with one team. Agree on which ticket fields the agent may read, when it should ask for help, and what counts as a good draft. Connect an approved status source. If that lookup fails, preserve “unknown” and request review. A failed lookup is no evidence that the service is healthy.
3. **Measure the outcome.** Compare similar tickets with and without the helper. Track review time, incorrect drafts, and cases that should have gone to a person. If 20 drafts save two minutes each but corrections take 15 extra minutes, the team saves 25 minutes overall. Use real pilot results in sales conversations.
4. **Give each company a separate deployment.** A deployment is a running copy set up for a particular team. You can package Python, the code, and required libraries together in a **container image**, a reusable bundle for starting those copies. Give each version a label so you can restore an earlier working one if an update causes trouble.
5. **Separate client data and access.** Each company gets its own settings, storage, activity records, and **credentials**, the passwords or access keys that let the program sign in. Keep keys out of the shared bundle. Test that one company's account cannot read another company's tickets. Start with permission to read tickets and leave sending to a reviewer.
6. **Agree on ongoing support.** Decide who handles errors, who can pause the agent, how fast you will respond, and who pays for the computers and model usage. Repeat the trial and checks for each new company. Plan for two clients needing help at the same time.

### Could a support engineer earn five salaries?

You could build an agent around repeatable parts of your support work and offer it to five companies. One way to structure that is five compatible part-time roles. Each employer would need to hire you, agree on hours and responsibilities, and approve how you use the agent. You'd still handle the difficult tickets, review mistakes, and meet your commitments to each team.

Another arrangement is to run the service for five clients who each pay a monthly fee. Those payments are business revenue. Your earnings depend on what remains after costs and the time you spend supporting each client. Five working installations are a technical milestone. Getting paid by five companies takes five agreements to deliver a service they value.
