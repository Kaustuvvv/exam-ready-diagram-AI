---
name: exam-diagram
description: Makes hand-drawn, fully labelled study diagrams as a PDF that a student can learn and redraw in an exam. Researches the topic in textbooks and trusted study sites first, then draws it like pen on paper with every label, plus a page on drawing order, what each part means and common mistakes. Use it whenever someone is studying and a picture would help - "draw the diagram of X", "explain X with a diagram", "make a flowchart of this", "diagram for a 10 mark answer", "turn these notes or this theory into diagrams" - for any subject (computer science, electronics, physics, chemistry, biology, economics, commerce, geography), and also when they paste theory or a syllabus topic and ask to revise it, even if they never say PDF or hand-drawn. Not for slide decks, charts of the user's own data, or polished graphics.
---

# Exam Diagram

The reader is a student. They will look at this drawing, copy it by hand until they know it, and draw it again under time pressure for marks. So the diagram has to be **correct**, **complete** (examiners mark labels) and **possible to redraw with a pen and ruler in a few minutes**. A beautiful drawing that fails one of these has failed.

You write a JSON plan of the drawing. `scripts/draw.py` in this skill's folder turns it into the PDF, in pen strokes and handwriting, and checks it for mistakes. It needs only Python 3.8 or newer, with nothing to install.

## 1. Work out what is needed

From the request, take the topic, subject, level (school, university, competitive exam), marks and exam board or book. Do not stop to ask about these. Assume a 10-mark university or senior-school answer, and say so in one line at the end.

Ask only when the topic has two unrelated meanings and nothing in the conversation settles it.

- **A topic** ("OSI model"): draw the one figure that textbooks print for it. Add a second only if a full answer normally has two, such as a circuit and its waveform.
- **Pasted theory, notes or a chapter:** list the ideas in it that have a standard figure, and draw each on its own page in one PDF. Something with no standard figure may still suit a flowchart (a process), a tree (types of something) or a comparison table (A versus B). Leave out ideas that a picture does not help.
- **Their teacher's notes, a photo or a book page:** that version wins. Use its names, layout and level, since that is what will be marked. Check it against other sources and point out anything that looks wrong; do not silently change it.

Marks set the detail: about 5-8 labels for 5 marks, 8-15 for 10 marks. More than about 20 labels should become two figures.

## 2. Research before drawing

Do this even for a topic you know well. Memory gets the general idea right and small things wrong: an arrow's direction, a pin's name, which label the syllabus uses.

Search the web and open at least three sources of different kinds:

1. a standard textbook for the subject, or notes that follow it (Silberschatz, Stallings, Morris Mano, Boylestad, NCERT, Campbell, Mankiw)
2. a teaching site (GeeksforGeeks, Khan Academy, LibreTexts, OpenStax, BYJU'S, Tutorialspoint)
3. university lecture notes, a virtual lab or an official specification

Search for the figure itself as well as the theory: "labelled diagram of X", "X block diagram". Pages often show the figure only as an image. If you cannot see it, rely on what the text says and do not claim to have seen the figure.

Then write down, before drawing anything:

- **every label**, in the exact words most sources use. This becomes `must_have`.
- **every connection** with its direction and its name
- the **usual layout** (what goes at the top, what sits inside what). Examiners recognise the standard shape at a glance.
- **where sources disagree**, such as names, numbering or number of stages. Follow the majority, or the student's own book, and mention the difference in the notes page.

Draw from this list, in your own arrangement. Do not trace a published figure or copy sentences from a source.

If you have no web access, say so clearly in your reply, draw only what you are sure of, and put "Not checked online" in place of the sources. Never list a source that you did not open.

## 3. Plan and draw

Read [references/spec.md](references/spec.md) for the plan's format, and the section for the subject in [references/conventions.md](references/conventions.md). The two files are short, and guessing the format costs more time than reading them.

Then:

1. Sketch the positions on the 1000-unit-wide page. Leave generous gaps, because arrow labels need 150 units or more between shapes.
2. Give every element a `step` number, in the order a person would draw it: outline first, then the insides, connections, and labels last. Use 3 to 6 steps.
3. Put your list of labels in `must_have`.
4. Add a notes page (below).
5. Run it, writing to the folder where the user expects files:

```bash
python3 <skill folder>/scripts/draw.py plan.json -o "Topic Name.pdf"
```

It writes the PDF and one PNG preview per page, and prints a report. Fix every `ERROR`, and consider every `warning`. Move things apart or route lines around; do not delete a required label or shrink text to silence the check.

### What to put on the notes page

Keep it to what earns marks. Usual sections, in this order; drop any that would be empty:

- **Draw it in this order**: `stages`, which makes small pictures of the drawing being built up
- **What each part does**: one short line for every label
- **How it works**: numbered steps, if it is a process
- **Formulas**: a table, if the topic has them
- **Common mistakes**: two to four real ones, such as a reversed arrow
- **If your book looks different**: other names, numbering or versions you found
- **Sources**: the pages you opened, with links

Write plainly, in short sentences that a student could copy into an answer.

## 4. Look at it before you hand it over

The report finds overlaps and missing labels. It cannot tell whether the diagram is *right*. Open every PNG preview and check it as a strict examiner would:

- Go through your research list: is each label there, spelled correctly, and pointing at the right thing?
- Follow every arrow from start to end: right direction, right name, touching what it should?
- For circuits, trace the current all the way round. For flowcharts, walk through every branch, and check that each decision has Yes and No. For cycles, check that the loop closes.
- Does it look like the figure in the textbook, so that an examiner knows it at once?
- Could a student draw it in the time? If not, simplify it.

Fix what you find and look again. Expect two or three rounds; the first version is rarely the best.

## 5. Reply

Give the student the PDF, and delete the previews and the plan unless they want them. Then, in a few lines: what the figure shows, the level you assumed, anything the sources disagree on, and anything you could not confirm. Do not repeat the notes in the chat, and do not promise full marks, because marking depends on their examiner. Offer the next useful thing, such as a simpler 5-mark version or a blank copy without labels to practise on.

For a blank practice copy, replace the text of each label with a number, set `must_have` to those numbers, and list the answers on a notes page at the end.
