# My money rules

Indian money rule changes (tax, PF, UPI, cards, loans), filtered to the reader's job, banks and cards. It is one file: `site/index.html`.

The rules are typed in by hand in the `R` list in that file. They do **not** update by themselves.

| Field | Meaning |
|---|---|
| `k` | `due` act by this date, `chg` rule starts, `live` already in force, `wait` announced only |
| `d` | The date, as `YYYY-MM-DD` |
| `on` | Who sees it |
| `t`, `x`, `a` | Title, what changes, what to do |
| `s` | Source links; add `1` at the end of a link for an official one |

When you change a rule, check it against an official source and update the "Rules checked" date at the top of the page.
