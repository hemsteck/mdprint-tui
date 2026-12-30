"""Platform v13 CLI commands: renderers, rulepacks, plugins, ai-route, editions."""
from __future__ import annotations

import json
from pathlib import Path

from . import ai_router, editions, plugins, preflight, preflight_packs, presets, renderer_matrix


def _out(data, args, lines=None):
    if getattr(args, 'json', False):
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    else:
        for line in lines or []:
            print(line)
    return 0


def cmd_renderers(args):
    job = presets.default_job()
    if args.renderer:
        job.renderer = args.renderer
    markdown = Path(args.markdown).read_text(encoding='utf-8') if args.markdown else ''
    if args.check:
        data = renderer_matrix.capability_check(job, markdown)
        preview = renderer_matrix.fallback_preview(job, markdown)
        lines = [f"Renderer {data['engine']} · features: {', '.join(data['requested_features']) or 'none inferred'}", f"Compatible: {data['compatible']} · recommended: {data['recommended_engine']}"]
        for gap in data['gaps']:
            lines.append(f"  gap: {gap['feature']} ({gap['level']}) · {gap['note']}")
        return _out({'check': data, 'preview': preview}, args, lines)
    matrix = renderer_matrix.renderer_matrix()
    lines = ['Feature'.ljust(28) + '  '.join(engine.title().ljust(12) for engine in matrix['engines'])]
    for feature in matrix['features']:
        lines.append(feature['label'][:27].ljust(28) + '  '.join(feature['levels'][engine].ljust(12) for engine in matrix['engines']))
    return _out(matrix, args, lines)


def cmd_rulepacks(args):
    if args.list:
        data = {'builtins': sorted(preflight_packs.BUILTIN_PACKS), 'profiles': sorted(preflight.PROFILES)}
        return _out(data, args, ['Built-in packs: ' + ', '.join(data['builtins']), 'Profiles: ' + ', '.join(data['profiles'])])
    if args.evaluate:
        pack = preflight_packs.load_pack(args.pack) if args.pack else preflight_packs.pack_for_profile(args.profile)
        report = preflight.read(Path(args.evaluate))
        evaluation = preflight_packs.evaluate_report(report, pack=pack)
        if args.sarif:
            print(json.dumps(preflight_packs.to_sarif(evaluation['findings']), indent=2))
        else:
            lines = [f"Rule pack {evaluation['pack']} · {evaluation['blocked']} blocked / {evaluation['warnings']} warning(s) · ok={evaluation['ok']}"]
            for item in evaluation['findings']:
                lines.append(f"  [{item['severity']}] {item['code']}: {item['message']} — {item.get('explanation', '')}")
            _out(evaluation, args, lines)
        return 0 if evaluation['ok'] else 1
    return _out({'error': 'Use --list, or --evaluate PDF [--pack FILE]'}, args, ['Use --list, or --evaluate PDF [--pack FILE]'])


def cmd_plugins(args):
    dirs = args.dirs or None
    if args.load:
        result = plugins.load_all_plugins(dirs, allow_code=args.allow_code)
        data = {'plugins': [plugin.as_dict() for plugin in result['plugins']], 'errors': result['errors']}
        lines = [f"{p['id']} {p['version']} · {', '.join(p['kinds'])} · {p['name']}" for p in data['plugins']] + [f"ERROR {err['path']}: {err['error']}" for err in result['errors']]
    else:
        result = plugins.discover_plugins(dirs)
        data = {'plugins': [plugin.as_dict() for plugin in result['plugins']], 'errors': result['errors']}
        lines = [f"{p['id']} {p['version']} · {', '.join(p['kinds'])} · {p['root']}" for p in data['plugins']] + [f"ERROR {err['path']}: {err['error']}" for err in result['errors']]
    return _out(data, args, lines or ['No plugins found.'])


def cmd_ai_route(args):
    config = ai_router.load_config(args.config) if args.config else ai_router.load_config()
    router = ai_router.AITaskRouter(config)
    prompt = Path(args.prompt_file).read_text(encoding='utf-8') if args.prompt_file else args.prompt
    estimate = router.estimate(args.task, prompt, output_tokens=args.output_tokens)
    data = {'task': args.task, 'route': [f'{provider}/{model}' for provider, model in router.route(args.task)], 'estimate': estimate, 'redacted_preview': ai_router.redact_text(prompt) if router.routes[args.task].redact else prompt}
    lines = [f"Task {args.task} · chain: {' → '.join(data['route'])}", f"Estimate: {estimate['input_tokens']} in / {estimate['output_tokens']} out tokens · ${estimate['cost_usd']:.6f} · local={estimate['local']}", ('Redacted: ' if router.routes[args.task].redact else 'Prompt: ') + data['redacted_preview'][:400]]
    return _out(data, args, lines)


def _lang_args(values):
    languages = {}
    for item in values or []:
        if '=' not in item:
            raise ValueError(f'Expected LANGUAGE=PATH, got {item!r}')
        code, path = item.split('=', 1)
        languages[code.strip()] = path.strip()
    return languages


def cmd_editions(args):
    glossary = json.loads(Path(args.glossary).read_text(encoding='utf-8')) if args.glossary else None
    studio = editions.EditionStudio(Path(args.root), Path(args.source), languages=_lang_args(args.lang), glossary=glossary)
    if args.update_state:
        studio.update_state(args.language)
    if args.bundle:
        bundles = studio.build_bundles(language=args.language, output_dir=args.bundle)
        return _out(bundles, args, ['Editions written:'] + ['  ' + path for path in bundles['files']])
    status = studio.status(args.language)
    lines = []
    for lang, report in status.items():
        lines.append(f"{lang}: {report['badge']} · translated {report['translated']} · stale {report['stale']} · missing {report['missing']}")
    return _out(status, args, lines)


def add_platform_commands(sub):
    p = sub.add_parser('renderers', help='renderer capability matrix and fallback check')
    p.add_argument('--check', action='store_true', help='check a job/Markdown against the selected renderer')
    p.add_argument('--renderer', default='', help='renderer to check (default job default)')
    p.add_argument('--markdown', default='', help='Markdown file to infer needed features from')
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_renderers)
    p = sub.add_parser('rulepacks', help='list or apply preflight rule packs and export JSON/SARIF')
    p.add_argument('--list', action='store_true')
    p.add_argument('--pack', default='', help='JSON rule pack file')
    p.add_argument('--profile', default='office', choices=tuple(sorted(preflight.PROFILES)))
    p.add_argument('--evaluate', default='', metavar='PDF', help='evaluate a PDF with the selected pack/profile')
    p.add_argument('--sarif', action='store_true', help='export findings as SARIF 2.1.0')
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_rulepacks)
    p = sub.add_parser('plugins', help='discover and inspect manifest-based plugin packages')
    p.add_argument('--dirs', action='append', default=[], help='plugin directory (repeatable)')
    p.add_argument('--load', action='store_true', help='load declared content and report errors')
    p.add_argument('--allow-code', action='store_true', help='allow declared Python entry modules')
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_plugins)
    p = sub.add_parser('ai-route', help='show per-task provider/model routing and cost estimate')
    p.add_argument('--task', choices=ai_router.TASKS, default='style')
    p.add_argument('--prompt', default='')
    p.add_argument('--prompt-file', default='')
    p.add_argument('--config', default='', help='routing config JSON')
    p.add_argument('--output-tokens', type=int, default=None)
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_ai_route)
    p = sub.add_parser('editions', help='multilingual edition status and bundle generation')
    p.add_argument('--source', required=True, help='source Markdown')
    p.add_argument('--lang', action='append', default=[], metavar='CODE=PATH', help='translation language file (repeatable)')
    p.add_argument('--glossary', default='', help='glossary JSON file')
    p.add_argument('--root', default='.', help='project folder for state sidecar')
    p.add_argument('--language', default=None, help='single language for update/bundle')
    p.add_argument('--update-state', action='store_true', help='record source hashes as translation baseline')
    p.add_argument('--bundle', default='', help='write bilingual/per-language bundles to this folder')
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=cmd_editions)


__all__ = ['add_platform_commands', 'cmd_ai_route', 'cmd_editions', 'cmd_plugins', 'cmd_renderers', 'cmd_rulepacks']
