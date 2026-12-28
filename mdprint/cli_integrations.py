"""CLI integration commands (GitHub import and AI style presets), split from cli_commands."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def cmd_github(args) -> int:
    """Search GitHub or fetch a repository's README/all Markdown files."""
    from . import github_import

    if args.search:
        try:
            results = github_import.search_repositories(args.search, limit=10)
        except (github_import.GitHubError, OSError) as error:
            print(f"GitHub search failed: {error}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(results, indent=2, ensure_ascii=False))
            return 0
        if not results:
            print("No repositories found.")
            return 0
        for number, item in enumerate(results, start=1):
            full = str(item.get("full_name") or item.get("name") or "?")
            description = str(item.get("description") or "").strip()
            stars = item.get("stargazers_count")
            suffix = f"  ({stars} stars)" if stars is not None else ""
            print(f"  {number}. {full}{suffix}")
            if description:
                print(f"     {description}")
        return 0
    repos = list(args.repo or [])
    if not repos:
        print("Give a repository link or owner/repo, or use --search QUERY.",
              file=sys.stderr)
        return 2
    if getattr(args, "branches", False):
        all_branches = {}
        try:
            for reference in repos:
                ref = github_import.parse_repo_reference(reference)
                key = f"{ref['owner']}/{ref['repo']}"
                all_branches[key] = github_import.list_branches(ref["owner"], ref["repo"])
        except (github_import.GitHubError, OSError, ValueError) as error:
            print(f"Branch lookup failed: {error}", file=sys.stderr)
            return 2
        if args.json:
            payload = next(iter(all_branches.values())) if len(all_branches) == 1 else all_branches
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            for repo_name, branches in all_branches.items():
                if len(all_branches) > 1:
                    print(f"{repo_name}:")
                for number, name in enumerate(branches, start=1):
                    print(f"  {number}. {name}")
                if not branches:
                    print("No branches returned.")
        return 0
    mode = "all" if args.all else "readme"
    if getattr(args, "preview", False):
        try:
            ref = github_import.parse_repo_reference(repos[0])
            info = github_import.repository_info(ref["owner"], ref["repo"])
            branch = (getattr(args, "branch", "") or ref["branch"] or info["default_branch"])
            sha, tree, sizes = github_import.list_tree_details(ref["owner"], ref["repo"], branch)
        except (github_import.GitHubError, OSError, ValueError) as error:
            print(f"GitHub preview failed: {error}", file=sys.stderr)
            return 2
        spec = github_import.GitHubFilter.from_dict({
            "include": getattr(args, "filter", "") or "", "subdir": args.subdir,
            "recursive": not bool(getattr(args, "no_recursive", False)),
            "markdown_only": not bool(getattr(args, "include_text", False)),
            "exclude": (github_import.DEFAULT_EXCLUDES
                        if getattr(args, "exclude", None) is None else args.exclude),
            "max_size_kb": getattr(args, "max_size_kb", None),
            "min_size_kb": getattr(args, "min_size_kb", None), "sort": args.sort,
        })
        outcome = github_import.filter_paths(
            tree, include=spec.include, subdir=spec.subdir, recursive=spec.recursive,
            markdown_only=spec.markdown_only, exclude=spec.exclude,
            max_size_kb=spec.max_size_kb, min_size_kb=spec.min_size_kb,
            sort=spec.sort, sizes=sizes)
        previews = []
        for path in outcome.paths:
            try:
                previews.append(github_import.preview_blob(
                    ref["owner"], ref["repo"], branch, path))
            except (github_import.GitHubError, OSError, ValueError) as error:
                previews.append({"path": path, "error": str(error), "bytes": 0,
                                 "words": 0, "snippet": ""})
        if args.json:
            print(json.dumps({"paths": outcome.paths, "total": outcome.total,
                              "matched": outcome.matched, "previews": previews,
                              "sizes": {p: sizes.get(p) for p in outcome.paths}},
                             indent=2, ensure_ascii=False))
            return 0
        print(f"Filter matched {outcome.matched} of {outcome.total} paths "
              f"({outcome.markdown} Markdown, {outcome.excluded} skipped)")
        by_path = {item.get("path"): item for item in previews}
        for path in outcome.paths:
            summary = by_path.get(path) or {}
            size = sizes.get(path)
            details = f"  [{size // 1024} KB]" if size else ""
            if summary.get("error"):
                details += f"  (preview failed: {summary['error']})"
            elif summary:
                details += f"  {summary.get('words', 0)} words"
            print(f"  {path}{details}")
            if summary.get("snippet"):
                print(f"      {str(summary['snippet'])[:160]}")
        return 0
    try:
        refresh = bool(getattr(args, "refresh", False))
        exclude = (github_import.DEFAULT_EXCLUDES
                   if getattr(args, "exclude", None) is None else args.exclude)
        filter_kwargs = {
            "include": getattr(args, "filter", "") or "",
            "recursive": not bool(getattr(args, "no_recursive", False)),
            "markdown_only": not bool(getattr(args, "include_text", False)),
            "exclude": exclude,
            "max_size_kb": getattr(args, "max_size_kb", None),
            "min_size_kb": getattr(args, "min_size_kb", None),
            "sort": getattr(args, "sort", "path") or "path",
        }
        only = None
        if getattr(args, "select", None):
            only = [p.strip() for p in str(args.select).split(",") if p.strip()]
        if len(repos) == 1:
            fetched = github_import.fetch_repository(
                repos[0], mode, destination=args.dest, branch=args.branch,
                subdir=args.subdir, refresh=refresh, only=only, **filter_kwargs)
        else:
            fetched = github_import.fetch_repositories(
                repos, mode, destination=args.dest, branch=args.branch,
                subdir=args.subdir, refresh=refresh, only=only, **filter_kwargs)
    except (github_import.GitHubError, OSError, ValueError) as error:
        print(f"GitHub import failed: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(fetched, indent=2, ensure_ascii=False))
        return 0
    if github_import.auth_source():
        print(f"Authenticated with token from {github_import.auth_source()}.")
    if fetched.get("cached"):
        print("Using cached download (use --refresh to fetch from GitHub again).")
    if "repositories" in fetched:
        for repo in fetched["repositories"]:
            print(f"{repo['owner']}/{repo['repo']} @ {repo['branch']} "
                  f"({repo['commit'][:8]}) → {repo['root']}")
        print(f"Fetched {len(fetched['files'])} Markdown file(s) from "
              f"{len(fetched['repositories'])} repositories"
              + (f", {len(fetched['assets'])} image(s)" if fetched.get("assets") else ""))
        for path in fetched.get("files", []):
            print(f"  {path}")
    else:
        print(f"{fetched['owner']}/{fetched['repo']} @ {fetched['branch']} "
              f"({fetched['commit'][:8]}) → {fetched['root']}")
        print(f"Fetched {len(fetched['files'])} Markdown file(s)"
              + (f", {len(fetched['assets'])} image(s)" if fetched.get("assets") else ""))
        counts = fetched.get("counts") or {}
        if counts:
            print(f"Filter matched {counts.get('matched', 0)} of {counts.get('total', 0)} paths"
                  f" ({counts.get('markdown', 0)} Markdown, {counts.get('excluded', 0)} skipped)")
        for path in fetched.get("files", []):
            print(f"  {path}")
    if getattr(args, "build", ""):
        _job, results = github_import.build_fetched_job(
            fetched, output_dir=args.build, style=getattr(args, "style", "") or "")
        failed = [result for result in results if not result.print_pdf]
        for result in results:
            if result.print_pdf:
                print("\n" + f"{Path(result.source).name}: {result.summary()}")
            else:
                reason = "; ".join(str(item) for item in result.warnings if item) or "build failed"
                print("\n" + f"{Path(result.source).name}: FAILED — {reason}",
                      file=sys.stderr)
        return 1 if failed else 0
    return 0


def cmd_ai_style(args) -> int:
    """Ask the configured AI endpoint for style presets; preview or save one."""
    from . import ai_providers, ai_styles, presets

    if getattr(args, "list_providers", False):
        items = ai_providers.list_providers()
        if args.json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
        elif not items:
            print("No saved AI providers yet.")
        else:
            for item in items:
                status = "API key saved" if item.get("has_key") else "no key saved"
                print(f"  {item['name']} · {item['base_url']} · {item['model']} · {status}")
        return 0
    if getattr(args, "delete_provider", ""):
        if ai_providers.delete_provider(args.delete_provider):
            print(f"Deleted provider: {args.delete_provider}")
            return 0
        print(f"Unknown provider: {args.delete_provider}", file=sys.stderr)
        return 2
    if getattr(args, "list_prompts", False):
        presets_list = ai_styles.prompt_presets()
        if args.json:
            print(json.dumps(presets_list, indent=2, ensure_ascii=False))
        else:
            for item in presets_list:
                print(f"  {item['id']}: {item['name']}")
                print(f"     {item['description']}")
        return 0
    if getattr(args, "delete_prompt", ""):
        if ai_styles.delete_custom_preset(args.delete_prompt):
            if args.json:
                print(json.dumps({"deleted_prompt": args.delete_prompt}, indent=2))
            else:
                print(f"Deleted prompt preset: {args.delete_prompt}")
            return 0
        print(f"Unknown custom prompt preset: {args.delete_prompt}", file=sys.stderr)
        return 2
    if getattr(args, "history", False):
        entries = ai_styles.load_history()
        if args.json:
            print(json.dumps(entries, indent=2, ensure_ascii=False))
        elif not entries:
            print("AI style history is empty.")
        else:
            for number, entry in enumerate(entries, start=1):
                count = len(entry.get("settings") or {})
                print(f"  {number}. {entry.get('timestamp', '')} · {entry.get('name', '')} "
                      f"· {count} setting(s) · {entry.get('model', '')}")
                request = entry.get("request") or entry.get("description") or ""
                if request:
                    print(f"     {request}")
        return 0
    description = " ".join(args.description).strip()
    provider_base_url = ""
    provider_model = ""
    provider_api_key = ""
    if getattr(args, "provider", ""):
        profile = ai_providers.get_provider(args.provider)
        if profile is None:
            print(f"Unknown provider: {args.provider}", file=sys.stderr)
            return 2
        provider_base_url = profile.get("base_url", "")
        provider_model = profile.get("model", "")
        provider_api_key = profile.get("api_key", "")
    base_url = args.base_url or provider_base_url
    model = args.model or provider_model
    api_key = args.api_key if getattr(args, "api_key", None) is not None else provider_api_key
    if getattr(args, "save_provider", ""):
        config = ai_styles.ai_config(base_url=base_url, model=model, api_key=api_key)
        try:
            path = ai_providers.save_provider(
                args.save_provider, config["base_url"], config["model"], config["api_key"])
        except (OSError, ValueError) as error:
            print(f"Could not save provider: {error}", file=sys.stderr)
            return 2
        if not args.json:
            print(f"Saved provider: {args.save_provider} ({path})")
        if (not description and not getattr(args, "restore", 0)
                and not getattr(args, "list_models", False)):
            if args.json:
                print(json.dumps({"saved_provider": args.save_provider,
                                  "base_url": config["base_url"],
                                  "model": config["model"]}, indent=2))
            return 0
    if getattr(args, "list_models", False):
        try:
            models = ai_styles.list_models(base_url=base_url, model=model, api_key=api_key)
        except (ai_styles.AIUnavailable, ai_styles.AIResponseError, ValueError, OSError) as error:
            print(f"Could not fetch models: {error}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(models, indent=2, ensure_ascii=False))
        else:
            for number, name in enumerate(models, start=1):
                print(f"  {number}. {name}")
        return 0
    base_job = None
    if getattr(args, "base_job", ""):
        from .spec import Job
        try:
            base_job = Job.load(args.base_job)
        except (OSError, ValueError, KeyError) as error:
            print(f"Could not load base job: {error}", file=sys.stderr)
            return 2
    elif args.base_preset:
        try:
            base_job = presets.get_preset(args.base_preset)
        except KeyError:
            print(f"Unknown base preset: {args.base_preset}", file=sys.stderr)
            return 2
    if getattr(args, "prompt_preset", "") and not description:
        preset = ai_styles.prompt_preset(args.prompt_preset)
        if preset is None:
            print(f"Unknown prompt preset: {args.prompt_preset}", file=sys.stderr)
            return 2
        description = preset["description"]
    if getattr(args, "save_prompt", ""):
        try:
            saved = ai_styles.save_custom_preset(args.save_prompt, description)
        except (OSError, ValueError) as error:
            print(f"Could not save prompt preset: {error}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps({"saved_prompt": saved}, indent=2, ensure_ascii=False))
        else:
            print(f"Saved prompt preset: {saved['name']} ({saved['id']})")
        return 0
    candidates_count = max(ai_styles.CANDIDATE_COUNT,
                           min(int(getattr(args, "candidates", 3) or 3),
                               ai_styles.MAX_CANDIDATES))
    candidates = []
    try:
        if getattr(args, "restore", 0):
            entries = ai_styles.load_history()
            restore_index = int(args.restore)
            if not 1 <= restore_index <= len(entries):
                print(f"History entry {restore_index} is out of range "
                      f"(1-{len(entries)}).", file=sys.stderr)
                return 2
            result = ai_styles.restore_history_entry(entries[restore_index - 1])
        else:
            if not description:
                print("Describe the look you want, or use --prompt-preset/--restore.",
                      file=sys.stderr)
                return 2
            if getattr(args, "module", ""):
                candidates = ai_styles.generate_module_candidates(
                    args.module, description, count=candidates_count, base_job=base_job,
                    base_url=base_url, model=model, api_key=api_key)
            else:
                candidates = ai_styles.generate_style_candidates(
                    description, count=candidates_count, base_job=base_job,
                    base_url=base_url, model=model, api_key=api_key)
            pick = int(getattr(args, "pick", 1) or 1)
            if not 1 <= pick <= len(candidates):
                print(f"Candidate {pick} is out of range (1-{len(candidates)}).",
                      file=sys.stderr)
                return 2
            if not args.json:
                print(ai_styles.describe_candidates(candidates))
                print()
            result = candidates[pick - 1]
        if getattr(args, "refine", ""):
            result = ai_styles.refine_style_preset(
                result, args.refine, base_job=base_job,
                base_url=base_url, model=model, api_key=api_key)
        if not getattr(args, "restore", 0):
            try:
                ai_styles.record_history(result)
            except OSError:
                pass
    except (ai_styles.AIUnavailable, ai_styles.AIResponseError, ValueError, OSError) as error:
        print(f"AI style failed: {error}", file=sys.stderr)
        return 2
    saved_name = ""
    saved_path = ""
    if args.save:
        name = (args.name or result.get("name") or "AI style").strip()
        if name in presets.all_presets() and not args.force:
            print(f"Preset already exists: {name} (use --force to replace it)",
                  file=sys.stderr)
            return 2
        try:
            path = presets.save_preset(name, result["job"], kind="format",
                                       module=result.get("module", ""))
        except (OSError, ValueError, KeyError) as error:
            print(f"Could not save preset: {error}", file=sys.stderr)
            return 2
        saved_name = name
        saved_path = str(path)
    if args.json:
        payload = {key: value for key, value in result.items() if key != "job"}
        payload["saved_name"] = saved_name
        payload["saved_path"] = saved_path
        if candidates:
            payload["candidates"] = [
                {key: item.get(key) for key in ("candidate", "name", "description",
                                                "module", "settings")}
                for item in candidates]
            payload["picked"] = int(getattr(args, "pick", 1) or 1)
        print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
        return 0
    print(ai_styles.describe_result(result))
    if saved_name:
        print(f"\nSaved style preset: {saved_name} ({saved_path})")
    else:
        print("\nNothing saved yet — rerun with --save to store this preset.")
    return 0
