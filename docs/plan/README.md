# The Master Plan bundle

The plan documents this repository is built from, bundled so the code and
its specification travel together: anyone who clones Emporion-Chronos has
the full plan next to the implementation it describes.

| Document | What it is |
| --- | --- |
| `Trading_Platform_Master_Plan_Original.pdf` | The original Master Plan (the "(2)" upload, the source edition) |
| `Trading_Platform_Master_Plan_STE_Edition.pdf` | The STE Edition — the same plan with the software-trading-engine reading applied |
| `Trading_Platform_Master_Plan_Build_Edition.pdf` | The Build Edition — the edition this repository follows: 227 pages, 75 sections, decision records D1–D52, the phase roadmap (§42), and the numeric gates (Tables 10/11) |
| `How_Everything_Flows_and_Works.pdf` | The flows companion — how everything moves: data, orders, copy, certificates |
| `How_Everything_Is_Made.pdf` | The construction companion — how everything is made: surfaces, engines, rails |

## How the build maps to the bundle

`docs/roadmap.md` is the phase plan derived from the Build Edition's §42;
`docs/decisions.md` holds D1–D52; `docs/architecture.md` is the system as
built against those decisions. Every commit message in this repository
cites the plan sections it implements (for example `phase 5: the practice
layer + the analysis suite (Plan §54, §38, §37.5)`), so `git log` is a
running cross-reference between the bundle and the code.

The documents are the author's uploads, committed unmodified; the
extracted plain text used during development lives outside the repo.
