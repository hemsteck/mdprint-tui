"""Prepare the pinned Vivliostyle runtime for an offline desktop package."""
import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

CLI_VERSION = "11.6.1"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", type=Path, required=True, help="Node executable to bundle")
    parser.add_argument("--browser-dir", type=Path, required=True, help="extracted Chrome for Testing directory")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    node_name = "node.exe" if os.name == "nt" else "node"
    chrome_name = "chrome.exe" if os.name == "nt" else "chrome"
    npm = shutil.which("npm")
    if not npm or not args.node.is_file() or not (args.browser_dir / chrome_name).is_file():
        parser.error(f"provide npm, Node, and an extracted Chrome directory containing {chrome_name}")
    output = args.out.resolve()
    if output.exists():
        parser.error(f"{output} already exists. Use a new staging directory.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "vivliostyle"
        stage.mkdir()
        subprocess.run(
            [npm, "install", "--no-audit", "--no-fund", "--ignore-scripts", "--omit=dev",
             f"@vivliostyle/cli@{CLI_VERSION}"], cwd=stage, check=True,
        )
        shutil.copy2(args.node, stage / node_name)
        node_license = args.node.with_name("LICENSE")
        if node_license.is_file():
            shutil.copy2(node_license, stage / "NODE-LICENSE")
        shutil.copytree(args.browser_dir, stage / "browser")
        entry = stage / "node_modules/@vivliostyle/cli/dist/cli.js"
        subprocess.run([str(stage / node_name), str(entry), "--version"], check=True)
        stage.rename(output)
    print(output)


if __name__ == "__main__":
    main()
