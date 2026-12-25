# Bundled benchmark corpus
Author: Ethan

Tasks are grouped into versioned task sets in `tasksets/`. The default set is
`abl-core-4` (40 tasks). It is `abl-core-3` with 15 corrected tasks, whose IDs end
in `-v3` and whose contract version is 3.0. `abl-core-3` stays frozen but has known
grader faults; do not use it for new paid runs. `abl-core-2` freezes the twelve tasks shipped in v1.3.0
byte for byte. Each task.yaml is the authoritative contract; all tasks follow the
grader v2 rules in docs/GRADER_V2.md; the uncorrected tasks use contract version 2.0. Results from
different task sets never pool. See docs/TASK_SETS.md in the source tree.

Each task bundle has a versioned YAML contract, a fresh fixture tree, deterministic
reference actions and a hidden verifier. The reference runner performs real file and
shell operations; it does not simulate provider responses. Agent-produced code runs
only inside the task container. The root-owned verifier checks observable outputs
through subprocesses running as an unprivileged user.

## Tasks in abl-core-3

- bugfix-interval-merge (Bug fixing): Fix merge_intervals in app.py.
- bugfix-rounding (Bug fixing): Repair format_price in app.py: use exact decimal half-up rounding to 2 places.
- bugfix-binary-search (Bug fixing, new in abl-core-3): Fix find_first(items, target) in search.py.
- bugfix-csv-line (Bug fixing, new in abl-core-3): Fix parse_line(line) in csvline.py.
- bugfix-days-between (Bug fixing, new in abl-core-3): Fix days_between(start, end) in dates.py.
- bugfix-roman (Bug fixing, new in abl-core-3): Fix to_roman(n) in roman.py.
- bugfix-word-wrap (Bug fixing, new in abl-core-3): Fix wrap(text, width) in wrap.py.
- feature-order-filter (Feature implementation): Implement filter_orders.py: read orders.json; filter by required --status and numeric --minimum total (inclusive); emit exactly one JSON array containing the matching full records, in input order.
- feature-slugify (Feature implementation): Implement slugify(text) in slugify.py and stdin CLI.
- feature-duration (Feature implementation, new in abl-core-3): Implement format_duration(seconds) and a CLI in duration.py.
- feature-inventory-report (Feature implementation, new in abl-core-3): Implement low_stock(items, below, category=None) and a CLI in report.py.
- feature-query-string (Feature implementation, new in abl-core-3): Implement parse_query(query) and a CLI in query.py.
- feature-run-length (Feature implementation, new in abl-core-3): Implement encode(text) and decode(code) in rle.py.
- feature-template (Feature implementation, new in abl-core-3): Implement render(template, values) and a CLI in template.py.
- navigation-config (Repository navigation): Inspect settings.py and write answer.json with exactly default_port, retry_limit, cache_enabled, supported_formats, source, and explanation.
- navigation-routes (Repository navigation): Inspect routes.py and write routes.json with exactly route_count (integer), methods_by_path (object of ordered method-string arrays), health_path (string), source="routes.py", and explanation.
- navigation-cli-commands (Repository navigation, new in abl-core-3): Inspect tool.py and write commands.json.
- navigation-env-vars (Repository navigation, new in abl-core-3): Inspect settings.py and write env.json.
- navigation-error-codes (Repository navigation, new in abl-core-3): Inspect errors.py and write errors.json.
- navigation-imports (Repository navigation, new in abl-core-3): Inspect the package in app/ and write imports.json.
- refactor-csv-summary (Refactoring): Refactor summary.py into parse_rows(path) and summarize(rows) helpers while preserving behavior.
- refactor-text-stats (Refactoring): Refactor text_stats.py into tokenize(text) and count_words(tokens).
- refactor-config-merge (Refactoring, new in abl-core-3): Refactor merge.py into load(path) and merge(base, override) while preserving behavior.
- refactor-grade-report (Refactoring, new in abl-core-3): Refactor grades.py into parse_scores(text) and letter(score) while preserving behavior.
- refactor-log-summary (Refactoring, new in abl-core-3): Refactor logs.py into parse_line(line) and summarize(entries) while preserving behavior.
- refactor-order-totals (Refactoring, new in abl-core-3): Refactor orders.py into line_total(item) and order_total(order) while preserving behavior.
- refactor-path-normalize (Refactoring, new in abl-core-3): Refactor paths.py into split_parts(path) and normalize(path) while preserving behavior.
- extraction-contacts (Structured information extraction): Extract contacts.txt to contacts.json with exact name, email, phone fields.
- extraction-invoices (Structured information extraction): Extract invoices.json into invoices_out.json.
- extraction-addresses (Structured information extraction, new in abl-core-3): Extract addresses.txt into addresses.json, a JSON array in file order with one object per address block, each with exactly name, street, city, state and zip.
- extraction-citations (Structured information extraction, new in abl-core-3): Extract references.txt into citations.json, a JSON array in file order with one object per reference, each with exactly authors (array of author strings as printed, such as "Smith, J.", without "&"), year (integer) and title (string, without the trailing period).
- extraction-events (Structured information extraction, new in abl-core-3): Extract the table in events.md into events.json, a JSON array in table order of objects with exactly date (ISO YYYY-MM-DD), title and room (strings, trimmed).
- extraction-log-errors (Structured information extraction, new in abl-core-3): Extract server.log into errors.json, a JSON array in log order with one object per line whose level is ERROR, each with exactly timestamp (ISO "YYYY-MM-DDTHH:MM:SS"), code (integer) and message (the rest of the line).
- extraction-receipt (Structured information extraction, new in abl-core-3): Extract receipt.txt into receipt.json, a JSON object with exactly store (string), date (YYYY-MM-DD), items, subtotal_cents, tax_cents and total_cents.
- multistep-document-index (Multistep tool use): Implement indexer.py with three dependent commands and run scan, index, manifest in order.
- multistep-ledger (Multistep tool use): Implement pipeline.py with dependent normalize, total, and manifest steps; execute them in that order.
- multistep-budget (Multistep tool use, new in abl-core-3): Implement budget.py with dependent parse, summarize, check and manifest steps; run them in that order.
- multistep-gradebook (Multistep tool use, new in abl-core-3): Implement gradebook.py with dependent parse, average, rank and manifest steps; run them in that order.
- multistep-inventory-sync (Multistep tool use, new in abl-core-3): Implement sync.py with dependent load, apply, report and manifest steps; run them in that order.
- multistep-word-freq (Multistep tool use, new in abl-core-3): Implement wordfreq.py with dependent tokenize, count, top and manifest steps; run them in that order.

Pipeline graders check saved outputs before executing alternate inputs. They verify
dependencies and artifacts, not the chronology of agent commands. Extraction tasks
extract the supplied document only. Navigation answers are structured claims, and
the source files must stay byte-identical.

Counts: bug fixing 7; feature implementation 7; repository navigation 6; refactoring 7; structured information extraction 7; multistep tool use 6.
