# Guide for the coder

Thank you for helping with this study. This guide explains the task from the start. You do not
need to know the study.

## The study in short

The study tests AI models on one task. A model gets a picture of a UML diagram. It must write the
PlantUML text that draws the same diagram. A program then compares the model's text with the
original text of the diagram.

Some answers fail. We want to know what kinds of mistakes the models make. For this, 108 failed
answers were picked. Your task is to look at each one and to name its main mistake with a code
from a fixed list.

You are the only coder. Your codes are the result of this part of the study.

## What you need

- You can read UML class diagrams and sequence diagrams.
- You can read simple PlantUML text. The section "PlantUML in one page" below reminds you of it.
- A computer with a browser: Chrome, Edge or Firefox. A large screen helps. You do not need the
  internet.
- Several hours. You can stop at any time and continue later.

## Rules of the work

- Work alone. Do not discuss the cases with anyone before you send your file.
- Do not use AI tools, such as ChatGPT, Copilot or Gemini, for any part of the task. Every code
  must be your own judgement.
- You are not told which model wrote an answer. Do not try to guess it.
- There is no pass mark and no hidden right answer. Give your honest judgement.
- Code all 108 cases.

## Before the first case

1. Unzip the file you received. Keep the folder as it is.
2. Open `index.html` from the folder in your browser.
3. Open "Coding instructions" on the page and read all of it.

The coding instructions are the official rules for the codes. If this guide and the instructions
seem to differ, follow the instructions. The instructions speak about case files and a JSON format.
The page shows the same content and writes that format for you.

## What a case shows

- **Image shown to the model.** This picture is all the model saw.
- **Ground truth.** The original PlantUML text of the picture.
- **Answer.** The PlantUML text the model wrote. Lines that only change the look, such as colours,
  titles and comments, are removed.
- **Outcome.** It is written at the top of the case, and it is one of two.

The two outcomes are these:

- **compile fail**: PlantUML cannot draw the answer. The box "Renderer" gives the error, and often
  the line of the answer where it stops.
- **compiled low-structural**: PlantUML draws the answer, but its content is far from the original.
  The box "Structural diff" shows the difference.

## How to read the structural diff

The comparing program reads both texts as a graph.

- A **node** is an element: a class, an interface, an enum, a participant or an actor.
- An **edge** is a relation or a message between two nodes. It is written
  `source -> target : relation`.
- Names are written in lower case there.

Nodes and edges each have three lists:

- **matched**: found in both texts;
- **missed**: in the ground truth, but not in the answer;
- **spurious**: in the answer, but not in the ground truth.

The box also gives two scores from 0 to 1. Element F1 is for the nodes and Relationship F1 is for
the edges. A score of 1 means the lists agree fully, and 0 means nothing matches. Every case of
this outcome has at least one score below 0.5.

A name must match as a whole. One wrong letter gives one missed node and one spurious node, and
the edges of that node fail with it.

The diff uses these relation names: `inheritance`, `composition`, `aggregation`, `dependency`,
`association`, `association (one arrowhead)` and `message`. A realization is also named
`inheritance`.

## How to code one case

1. Look at the image first.
2. Read the outcome.
3. For a compile fail, read the "Renderer" box and find that place in the answer. Decide what
   makes the text invalid. The primary code is then C1, C2 or C3.
4. For a compiled low-structural case, read the missed and the spurious lists. Then find the cause
   in the answer.
5. Always compare the answer with the image, not only with the ground truth. The model saw only
   the image.
6. Choose the primary code. It names the defect that, fixed alone, would recover most of what the
   case lost.
7. Add secondary codes for the other defects, if there are any.
8. Write the reason: one sentence with the evidence. Name the line, the edge or the name that
   shows the defect.
9. If two codes fit equally, or none fits, choose the closer one and tick "Ask the author". Write
   your doubt in the reason.
10. Go to the next case.

## A small example

This example is made up. The image shows a class `Cat` with a solid line and a hollow triangle
that points to a class `Animal`.

```
Ground truth:   Cat --|> Animal
Answer:         Cat ..> Animal

nodes matched (2): animal, cat
edges missed (1): cat -> animal : inheritance
edges spurious (1): cat -> animal : dependency
```

Both classes are found. The missed edge and the spurious edge have the same two ends, but another
relation. So the answer wrote the inheritance as a dependency. The coding instructions call this a
wrong relation type, code S1. A reason could be: "the inheritance from Cat to Animal is written as
a dependency `..>`".

## PlantUML in one page

Every diagram starts with `@startuml` and ends with `@enduml`.

Class diagrams:

- `class A`, `interface A`, `enum A`, `abstract class A`: the kinds of element. Members stand in
  braces after the name.
- `A <|-- B` or `B --|> A`: a solid line with a hollow triangle at A. Inheritance: B extends A.
- `A <|.. B` or `B ..|> A`: a dashed line with a hollow triangle at A. Realization: B implements A.
- `A *-- B`: a solid line with a filled diamond at A. Composition.
- `A o-- B`: a solid line with a hollow diamond at A. Aggregation.
- `A --> B`: a solid line with an open arrowhead at B. Association with a direction.
- `A -- B`: a solid line. Association.
- `A ..> B`: a dashed line with an open arrowhead at B. Dependency.

Sequence diagrams:

- `participant A`, `actor A`: the lifelines.
- `A -> B : text`: a message from A to B, drawn as a solid arrow.
- `A --> B : text`: a message drawn as a dashed arrow, often a return.
- `alt`, `else`, `opt`, `loop`, `group`, `ref`, closed by `end`: frames around messages.
- `note left of A : text`: a note. It is not an element and not a message.

## Using the page

- **Primary**: click one code. Hold the mouse over a code to read when to use it. The line under
  the buttons shows the rule of the code you chose.
- **Secondary**: click as many codes as you need, or none.
- **Reason**: type your sentence in the box.
- **Ask the author**: tick it when you are not sure.
- **Show the removed lines**: use it only for a compile fail that the shown answer does not
  explain. The page records that you opened them.
- **Back** and **Next**, or the arrow keys, move between cases. **Next uncoded** jumps to a case
  without a primary code.
- Click the image to open it in full size. **Columns one under another** helps with wide diagrams.

The page keeps your answers in the browser while you work. Use the same browser each time, not a
private window, and do not clear the browser data. Press **Save answers** from time to time to
keep a copy. **Load a saved file** brings a saved copy back.

## When you finish

1. Check that the page says "coded: 108".
2. Press **Save answers**. The message tells you if a case has no primary code or no reason.
3. Send the saved file, for example `H1.json`, to the author.

## Questions

You may ask the author at any time how the page works. Do not ask which code fits a case. Tick
"Ask the author" for that case and write your doubt in the reason.
