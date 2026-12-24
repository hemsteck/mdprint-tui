# Generated schema, settings exchange and job templates

All three surfaces derive from `mdprint/tokens.py` (`REGISTRY`) and `Job`'s schema
version (`JOB_SCHEMA_VERSION`, currently 2).

## `mdprint schema --json`

Prints a JSON Schema (draft 2020-12) describing a saved job document, generated from
the token registry plus the dataclass fallback for job-level fields:

```bash
mdprint schema --json
mdprint schema --json --compact -o job.schema.json
mdprint schema --settings --json          # flat key → token schema map
mdprint schema --registry-hash            # hash, token version, schema version, count
```

Each property carries `x-mdprint-kind`, `x-mdprint-section`, `x-mdprint-group`,
`x-mdprint-css-variables`, `x-mdprint-unit` and slider bounds. The root document
records `x-mdprint-schema-version`, `x-mdprint-token-version` and
`x-mdprint-registry-hash`. `mdprint.keys.cache_identity()` and
`mdprint.provenance.registry_digest()` use the same registry hash so cache/build
provenance records can be tied to the token vocabulary.

## Settings import/export (TOML, YAML, INI)

`mdprint/settings_io.py` exports the sparse difference from a fresh `Job()` (so files
stay readable like presets) and imports values onto a base job:

```bash
mdprint settings-export --format toml -o style.toml
mdprint settings-export --format yaml --job current.job.json -o style.yaml
mdprint settings-import style.yaml --base current.job.json -o next.job.json
```

- **TOML** is written by a small standard-library writer and read with `tomllib`.
- **YAML** uses a built-in nested-map subset writer/reader (no PyYAML dependency).
- **INI** stores JSON-encoded values in one `[settings]` section; keys are job paths.

Round trips are lossless for the sparse job diff (nested sections, CSS variable maps,
block layouts, lists and margins). Invalid formats and INI files without `[settings]`
raise `ValueError`.

## Constraint packs

`mdprint.settings_schema.constraint_pack_issues(job, pack)` evaluates small
data-driven policies and returns `ValidationIssue` warnings (`pack.*` codes) without
blocking a build:

| Pack | Rules |
| --- | --- |
| `a7-card` | A7 paper, body ≥ 6 pt, ≤ 4 columns |
| `a4-dense` | A4 paper, body ≥ 6.5 pt, ≤ 4 columns, bleed ≤ 5 mm |
| `print-safe` | body ≥ 6.5 pt, bleed ≤ 5 mm |

## Job templates and variants

`mdprint/job_templates.py` stores named templates in `<config>/templates.json`
(`MDPRINT_TEMPLATES` overrides) with variants stored as `JobDiff`s relative to the
base or a parent variant:

```python
from mdprint import job_templates as jt
from mdprint.spec import Job

base = jt.get_template("report")
template = jt.JobTemplate("report", base.job)
template.set_variant("compact", compact_job)                    # relative to base
template.set_variant("compact-dark", dark_job, based_on="compact")  # inherits
jt.save_template(template)
merged = template.merge_variants("", "left", "right", name="merged")  # three-way
report = template.three_way_diff("left", "right")               # paths + conflicts
```

`resolve()` follows `based_on` chains and rejects cycles; `remove_variant()` refuses
to orphan dependants; `save_template` writes atomically.

CLI (`mdprint/cli_templates.py`):

```bash
mdprint templates save report --job current.job.json
mdprint templates save report --variant compact --based-on "" --job compact.job.json
mdprint templates list --json
mdprint templates show report --variant compact --json
mdprint templates apply report --variant compact -o next.job.json
mdprint templates diff report --base "" --left compact --right wide
mdprint templates merge report --base "" --left compact --right wide --new-name merged
mdprint templates delete report
```

## Provenance timeline

`mdprint.provenance.timeline(job, key)` combines saved `setting_sources` history with
the live `field_provenance` origin (`explicit`/`preset`/`default`).
`record_event(job, key, label)` appends history and keeps the last 32 entries per
setting.
