---
title: GitHub and Obsidian Markdown proof
lang: en
aliases: [Dialect fixture, Print syntax sampler]
tags: [fixture/markdown, print/proof]
status: draft
---

# GitHub and Obsidian Markdown proof

Use **Both** as the Markdown flavor in mdprint. The examples include published syntax
that relies on GitHub or Obsidian to render. Attachment placeholders and feature
fallbacks are called out where they appear. Keep the companion folder beside this file.

## CommonMark text and headings

### First heading

*Italic one* and _italic two_, **strong one** and __strong two__, and
***combined one*** and ___combined two___. Inline code includes `alpha()` and `beta()`.

#### Heading level four, first example

##### Heading level five, first example

###### Heading level six, first example

A soft line break
keeps this sentence together.  
A hard break starts this line.

### Second heading

#### Heading level four, second example

##### Heading level five, second example

###### Heading level six, second example

Another soft line break
keeps this sentence together.\
A backslash starts this line.

Setext heading, level one, first
================================

Setext heading, level one, second
=================================

Setext heading, level two, first
-------------------------------

Setext heading, level two, second
--------------------------------

Escapes are literal here, including \*first\* and \_second\_. Entities include &copy; and
&amp;. Two HTML comments follow.

<!-- GitHub HTML comment one -->
<!-- GitHub HTML comment two -->

***

___

## Lists, quotes, and links

- First unordered item
  - First nested unordered item
- Second unordered item
  - Second nested unordered item

1. First ordered item
   1. First nested ordered item
2. Second ordered item
   1. Second nested ordered item

> First quotation.
>
> > First nested quotation.

> Second quotation.
>
> > Second nested quotation.

A [direct link](https://example.org/one "First title") and [another direct link](https://example.org/two).
A [reference link][ref-one] and [another reference link][ref-two].
Two local links jump to [the first heading](#first-heading) and [the second heading](#second-heading).
Two relative links open [the companion](markdown-fixture/companion.md) and [its figure](markdown-fixture/diagram.svg).
Angle autolinks include <https://example.org/three> and <hello@example.org>.
Bare autolinks include https://example.org/four and https://example.org/five.

[ref-one]: https://example.org/reference-one
[ref-two]: https://example.org/reference-two

![First inline illustration](markdown-fixture/diagram.svg "First figure")
![Second inline illustration](markdown-fixture/diagram.svg "Second figure")

![First reference illustration][art-one]
![Second reference illustration][art-two]

[art-one]: markdown-fixture/diagram.svg "Reference figure one"
[art-two]: markdown-fixture/diagram.svg "Reference figure two"

## GitHub tables, tasks, and inline extensions

Table: First aligned table
| Left | Center | Right |
| :--- | :----: | ----: |
| escaped \| pipe | `x\|y` | 12 mm |
| plain | ready | 14 mm |

Table: Second aligned table
| Key | Status | Value |
| :-- | :----: | ----: |
| escaped \| bar | `a\|b` | 18 mm |
| second | ready | 22 mm |

- [ ] First open task
- [x] First complete task
  - [ ] First nested task
- [ ] Second open task
- [x] Second complete task
  - [x] Second nested task

~~First deleted phrase~~ and ~~second deleted phrase~~. Emoji shortcodes include
`:sparkles:` and `:memo:` in source, and :sparkles: and :memo: as live examples.

GitHub references depend on repository context. Examples include #12 and #34,
octocat/Hello-World#1 and octocat/Hello-World#2, @octocat and @github, and two
example commit IDs 0123456789abcdef0123456789abcdef01234567 and
76543210fedcba9876543210fedcba9876543210. Full issue and pull request URLs are
https://github.com/octocat/Hello-World/issues/1 and https://github.com/octocat/Hello-World/issues/2,
and https://github.com/octocat/Hello-World/pull/1 and https://github.com/octocat/Hello-World/pull/2.

Here are two footnote references.[^first] The second attaches here.[^second]

[^first]: The first footnote contains **emphasis**.
[^second]: The second footnote contains [a link](https://example.org/footnote).

## GitHub alerts

> [!NOTE]
> First note.

> [!NOTE]
> Second note.

> [!TIP]
> First tip.

> [!TIP]
> Second tip.

> [!IMPORTANT]
> First important detail.

> [!IMPORTANT]
> Second important detail.

> [!WARNING]
> First warning.

> [!WARNING]
> Second warning.

> [!CAUTION]
> First caution.

> [!CAUTION]
> Second caution.

## Code, math, and diagrams

```python {2} title="Python listing"
def square(value):
    return value * value
```

~~~json
{"status": "ready", "pages": 2}
~~~

    first indented block
    retains indentation

A paragraph separates the indented blocks.

    second indented block
    retains indentation

```ascii
+------+      +------+
| LEFT | ---> |RIGHT |
+------+      +------+
```

```ascii-art
root/
+-- alpha/
|   +-- readme.md
+-- beta/
```

The two inline equations are $x^2 + y^2$ and $a_1 + a_2$.

$$
\frac{1}{2} + \frac{1}{3} = \frac{5}{6}
$$

$$
\sum_{k=1}^{n} k = \frac{n(n+1)}{2}
$$

The next diagrams can print as supplied images in the Mermaid **image** mode or
as source in the default mode.

```mermaid image="markdown-fixture/diagram.svg" title="First flow"
flowchart LR
  A[Input] --> B[Proof]
```

```mermaid image="markdown-fixture/diagram.svg" title="Second flow"
sequenceDiagram
  Reader->>Printer: Send proof
```

GitHub's rich map and model fences remain readable source when the print renderer
has no static representation.

```geojson
{"type":"Point","coordinates":[0,0]}
```

```geojson
{"type":"Point","coordinates":[1,1]}
```

```topojson
{"type":"Topology","objects":{"a":{"type":"Point","coordinates":[0,0]}},"arcs":[]}
```

```topojson
{"type":"Topology","objects":{"b":{"type":"Point","coordinates":[1,1]}},"arcs":[]}
```

```stl
solid first
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 1 0 0
vertex 0 1 0
endloop
endfacet
endsolid first
```

```stl
solid second
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 2 0 0
vertex 0 2 0
endloop
endfacet
endsolid second
```

<details open>
<summary>First collapsible section</summary>

First collapsible body with **Markdown**.

</details>

<details>
<summary>Second collapsible section</summary>

Second collapsible body with *Markdown*.

</details>

HTML inline samples use <kbd>Ctrl</kbd> and <kbd>P</kbd>,
<sub>one</sub> and <sub>two</sub>, and <sup>one</sup> and <sup>two</sup>.
Two custom anchors follow.

<a name="custom-first"></a>
<a name="custom-second"></a>

<img src="markdown-fixture/diagram.svg" alt="HTML illustration one" width="100">
<img src="markdown-fixture/diagram.svg" alt="HTML illustration two" width="120">

## Obsidian links, tags, blocks, and comments

Two highlights are ==first highlight== and ==second highlight==.
Two plain tags are #proof and #layout, and two nested tags are
#fixture/notes and #fixture/figures.

Two wiki links are [[markdown-fixture/companion]] and [[markdown-fixture/companion|the companion]].
Heading links include [[markdown-fixture/companion#First section]] and
[[markdown-fixture/companion#Second section|second fragment]].
Block references include [[markdown-fixture/companion#^companion-one]] and
[[markdown-fixture/companion#^companion-two|second block]].

First explicit block identifier. ^fixture-first

Second explicit block identifier. ^fixture-second

First inline comment %%hide this first note%% has visible text on both sides.
Second inline comment %%hide this second note%% has visible text on both sides.

%%
First multiline comment.
It contains two lines.
%%

%%
Second multiline comment.
It contains two lines.
%%

Two literal code spans are `%%literal one%%` and `%%literal two%%`.
They are included to catch comment processing inside code.

- [-] First cancelled task
- [/] First in-progress task
- [?] First question task
- [-] Second cancelled task
- [/] Second in-progress task
- [?] Second question task

## Obsidian transclusions and media

![[markdown-fixture/companion#First section]]

![[markdown-fixture/companion#Second section]]

Two block transclusions. These exercise the block-target fallback in print.

![[markdown-fixture/companion#^companion-one]]

![[markdown-fixture/companion#^companion-two]]

![[markdown-fixture/diagram.svg|120]]

![[markdown-fixture/diagram.svg|160x48]]

The following names are deliberate missing-resource fixtures. Obsidian uses
the same syntax with real files. Check that the proof reports missing assets.

![[missing-first.pdf#page=1]]
![[missing-second.pdf#page=2]]

![[missing-first.wav]]
![[missing-second.wav]]

![[missing-first.mp4]]
![[missing-second.mp4]]

![[missing-first.canvas]]
![[missing-second.canvas]]

![[missing-first.base]]
![[missing-second.base]]

## Obsidian callouts

> [!abstract] First abstract
> A summary with **emphasis**.

> [!abstract] Second abstract
> A summary with *emphasis*.

> [!info] First info
> Additional context.

> [!info] Second info
> Additional context.

> [!todo] First to-do callout
> Review the proof.

> [!todo] Second to-do callout
> Review the sheet.

> [!success] First success
> The rows survived.

> [!success] Second success
> The captions survived.

> [!question] First question
> Where does the table land?

> [!question] Second question
> Where does the code split?

> [!failure] First failure
> Check for clipped text.

> [!failure] Second failure
> Check for missing assets.

> [!danger] First danger
> Check the requested stock.

> [!danger] Second danger
> Check the duplex edge.

> [!bug] First bug
> Look for a missing marker.

> [!bug] Second bug
> Look for an unexpected break.

> [!example]+ First expanded example
> The outer note contains a nested callout.
>
> > [!quote] First nested quote
> > Keep this quote with its opening.

> [!example]- Second folded example
> The second note uses the other folding marker.
>
> > [!quote] Second nested quote
> > Keep this quote with its opening.

> [!custom-one] First custom callout
> A custom type tests neutral styling.

> [!custom-two] Second custom callout
> Another custom type tests neutral styling.

## Final checks

First definition
:   An mdprint extension used to check indentation.

Second definition
:   Another entry checks the same definition-list style.

First sidenote ^^[A margin note for the first passage.]

Second sidenote ^^[A margin note for the second passage.]

The span annotations below provide two width overrides for the proof.

<!-- mdprint:span=2 -->

| Span | Result |
| --- | --- |
| First | ASSIGNED-TWO |

<!-- mdprint:span=3 -->

| Span | Result |
| --- | --- |
| Second | ASSIGNED-THREE |

## Additional GitHub and Obsidian rendering cases

GitHub also accepts display math in fenced blocks. Renderers without this
extension can keep the code visible.

```math
a^2 + b^2 = c^2
```

```math
E = mc^2
```

Two theme-aware GitHub pictures use the same local artwork for a portable proof.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="markdown-fixture/diagram.svg">
  <img src="markdown-fixture/diagram.svg" alt="Theme picture one">
</picture>

<picture>
  <source media="(prefers-color-scheme: light)" srcset="markdown-fixture/diagram.svg">
  <img src="markdown-fixture/diagram.svg" alt="Theme picture two">
</picture>

Two whole-note transclusions deliberately reuse the same file.

![[markdown-fixture/companion]]

![[markdown-fixture/companion|Companion again]]

Two PDF embeds use a height argument. Missing PDF files are intentional here.

![[missing-first.pdf#height=240]]

![[missing-second.pdf#height=360]]

> [!note]+ Another expanded callout
> This is the second expanded example.

> [!note]- Another collapsed callout
> This is the second collapsed example.

> [!summary] First abstract alias
> This alias uses the abstract style.

> [!summary] Second abstract alias
> This alias uses the same style.

> [!help] First question alias
> Check that the alias shares its style.

> [!help] Second question alias
> Check the same alias again.
