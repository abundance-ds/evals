"""Run both Chrome suites against the public demo on an ephemeral loopback port."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from sample_jobs import make_jobs

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="evals-browser-") as directory:
        demo = Path(directory)
        jobs = demo / "jobs"
        tasks = demo / "records"
        tasks.mkdir()
        make_jobs(jobs)
        shutil.copy(ROOT / "examples/records.metrics.toml", demo)
        command = [sys.executable, "-m", "harbor_dash", jobs, "--tasks", tasks, "--port", "0"]
        with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, text=True) as server:
            try:
                line = server.stdout.readline()
                if not line:
                    raise SystemExit("Dashboard failed to start. Run npm run build first.")
                url = line.split()[-1]
                for script in ("tests/browser.cjs", "tests/report.cjs"):
                    subprocess.run(["node", script, url], cwd=ROOT, check=True)
            finally:
                server.terminate()


if __name__ == "__main__":
    main()
