# Exam Ready Diagram AI

**Give Claude a topic. Get a hand-drawn, fully labelled diagram as a PDF that you can learn and redraw in your exam.**

When you study with Claude, the explanation is good but the diagrams are often rough text boxes. This skill fixes that. Claude reads textbooks and study sites about your topic, draws the standard figure in pen and handwriting, checks it, and gives you a PDF.

| Computer science | Electronics | Biology |
|---|---|---|
| ![Process state diagram](examples/process-states.png) | ![Bridge rectifier](examples/bridge-rectifier.png) | ![Nephron](examples/nephron.png) |
| [PDF](examples/process-states.pdf) | [PDF](examples/bridge-rectifier.pdf) | [PDF](examples/nephron.pdf) |

## Use it now

Paste this into Claude and change the last line:

```text
Use the skill at https://github.com/Kaustuvvv/exam-ready-diagram-AI
Clone it, read skills/exam-diagram/SKILL.md and follow it.
Topic: OSI model, 10 marks
```

In the Claude app, turn on **Code execution and file creation** in Settings > Capabilities, and turn on web search so that it can check its facts. If your school or company account blocks network access, install the zip instead.

## Install it once, use it always

**Claude app (web, desktop, phone).** Download [exam-diagram.zip](https://github.com/Kaustuvvv/exam-ready-diagram-AI/raw/main/dist/exam-diagram.zip). In Claude, open **Plugins** (or **Customize > Skills**), choose to upload, and pick the zip.

**Claude Code.** Run these two commands:

```bash
claude plugin marketplace add Kaustuvvv/exam-ready-diagram-AI
```

```bash
claude plugin install exam-diagram@exam-diagram
```

Then just ask, in your own words:

- "Draw the diagram of a DC motor for a 5 mark answer"
- "Here is my chapter on process scheduling. Turn it into diagrams."
- "Flowchart for binary search"
- "Make a blank copy without labels so I can practise"

## What you get

1. **The diagram**, on A4, with a title, a caption and every label.
2. **How to draw it**, step by step in small pictures.
3. **What to write with it**: what each part does, formulas, and common mistakes.
4. **Where books differ**, so that you can match your own teacher's version.
5. **The sources**, with links.

It draws block diagrams, flowcharts, state and sequence diagrams, circuits, logic gates, graphs, trees, tables, ray diagrams, lab apparatus and simple biology figures.

## Good to know

- Everything is drawn with lines a student can make with a pen and ruler. No shading or effects that you could not copy.
- Claude can still make mistakes. Compare the diagram with your textbook before you learn it, and follow your own syllabus if the two differ.
- Very detailed organic drawings, such as a realistic heart, come out simplified.
- The handwriting covers English, other Latin-letter languages, Greek and maths. It cannot write Hindi, Arabic, Chinese and other scripts yet.
- To remember it, close the PDF and draw it from memory. Then compare.

## For developers

The drawing tool is plain Python 3.8+ with no dependencies: Claude writes a JSON plan, and `draw.py` turns it into a PDF and checks it for missing labels, overlapping text and lines that run through things.

```bash
python3 skills/exam-diagram/scripts/draw.py examples/nephron.json -o nephron.pdf
```

```bash
python3 -m unittest discover tests
```

| Path | What it is |
|---|---|
| `skills/exam-diagram/SKILL.md` | The instructions Claude follows |
| `skills/exam-diagram/references/` | The plan format, and what examiners expect in each subject |
| `skills/exam-diagram/scripts/` | The drawing tool, the handwriting and the PDF writer |
| `examples/` | Three finished plans with their PDFs |
| `dist/` | The zip for the Claude app. Rebuild it after a change: `cd skills && zip -r ../dist/exam-diagram.zip exam-diagram -x "*__pycache__*"` |

New shapes, better subject conventions and example plans are welcome. Diagrams should be drawn from understanding, with sources listed, and never traced from a published figure.

## License

[MIT](LICENSE)
