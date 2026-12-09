# The prompt to paste

Copy the block below into Claude Code, in the project folder you want checked. Nothing needs saving first: the command downloads the script and runs it. Python 3.9 or later and curl must be installed.

```text
Run this one command from the folder I am working in:

curl -fsSL https://raw.githubusercontent.com/dataweav/claude-hygiene/main/hygiene_check.py | python3 -

Then do these four things.

1. Show me the output exactly as the command printed it, in a code block. Do not shorten, reorder or reword any of it. The output ends with the evidence behind each check. Keep that part in.
2. Below it, for each failed check, add two or three sentences on how I would make that change in my setup. You may open the instruction, skill and memory files the output names so the advice fits them. Do not open any settings file. The output already says what to change there.
3. Leave the score and the results alone. Do not restate, round or recompute the score, and do not call a check passed or failed unless the output does. The script decides both.
4. Do not change, create or delete any file. I will make the changes myself. The script saves one file on its own, a PDF of the same result, and its last line says where.

If the command fails, show me the error and stop.
```

## Why the prompt is written this way

The script computes the score, so the same setup gets the same score on every run. Claude only adds advice below the script's output. Its wording can differ between runs, and the score cannot.

The script never prints a value from a settings file, because those files can hold keys. The prompt keeps Claude out of them for the same reason.

The PDF report holds the script's result only, without Claude's advice.
