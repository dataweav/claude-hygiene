# The prompt to paste

Copy the block below into Claude Code, in the project folder you want checked. Nothing needs saving first: the command downloads the script and runs it. Python 3.9 or later and curl must be installed.

```text
Run this one command from the folder I am working in:

curl -fsSL https://raw.githubusercontent.com/dataweav/claude-hygiene/main/hygiene_check.py | python3 -

Then do these five things.

1. Show me the output exactly as the command printed it, in a code block. Do not shorten, reorder or reword any of it. The output ends with the evidence behind each check. Keep that part in.
2. Below it, for each failed check, add two or three sentences on how I would make that change in my setup. You may open the instruction, skill and memory files the output names so the advice fits them. Do not open any settings file. The output already says what to change there.
3. Leave the score and the results alone. Do not restate, round or recompute the score, and do not call a check passed or failed unless the output does. The script decides both.
4. Do not change or delete any file, and create no file except the ones in step 5. I will make the changes myself. The script saves one file on its own, a PDF of the same result, and its last line says where.
5. Then ask me: "Do you want the report as a PDF or as an md file?" Write nothing until I answer.
   - PDF: write your advice from step 2 to one new text file, claude-hygiene-advice.txt, in the current folder: plain text, one paragraph per failed check, starting with the check's number and title. If that file already exists, do not touch it: tell me and stop. Then run the same command again with the advice file added, so the PDF carries the advice under its own heading, "Claude's advice":

     curl -fsSL https://raw.githubusercontent.com/dataweav/claude-hygiene/main/hygiene_check.py | python3 - --advice claude-hygiene-advice.txt

     Do not make a PDF yourself. The script writes it. Tell me the path from its last line. Do not show the second run's output again, and do not restate the score.
   - md: write one new file, claude-hygiene-report.md, in the current folder, laid out like the script's PDF report. Copy every part of the script's output into it unchanged, in this order, as markdown headings and lists: the title "Claude Code setup check"; the report date, the folder checked and the note that nothing was changed or sent; "Score: N of M checks passed"; "The checks", one line per check with its status (Passed, To improve or Not counted); "What to improve, most important first", each check with its Found list, its Change and its Source; "Not counted"; and "Evidence behind each check". Under the Change of each failed check, add your own advice under the label "Claude's advice", so it is never mixed with the script's text. If that file already exists, do not touch it: tell me and stop. Write no other file, and none inside .claude/ or ~/.claude/.
   - Neither, or no answer: write nothing.

If the command fails, show me the error and stop.
```

## Why the prompt is written this way

The script computes the score, so the same setup gets the same score on every run. Claude only adds advice below the script's output. Its wording can differ between runs, and the score cannot.

The script never prints a value from a settings file, because those files can hold keys. The prompt keeps Claude out of them for the same reason.

The script's PDF holds the script's result. When you choose PDF, Claude passes its advice to the script in a text file, and the script adds it under its own heading, "Claude's advice", after the results, so the advice is never mixed with the score. The script does no AI work: it only places the text. Claude writes the advice file or the md file only after you pick one, as a new file that never replaces an existing one. The advice wording can differ between runs; the score cannot.
