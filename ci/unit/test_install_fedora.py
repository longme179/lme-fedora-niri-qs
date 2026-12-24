"""Behavioral unit tests for scripts/install-fedora.sh conflict guards and idempotency."""
import os
import pathlib
import shutil
import stat
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts/install-fedora.sh"


def _write_exec(path: pathlib.Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class InstallFedoraTests(unittest.TestCase):
    def _run_install(self, installed_rpms, extra_bins=(), args=("--install", "--optional")):
        with tempfile.TemporaryDirectory() as raw:
            tmp = pathlib.Path(raw)
            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            log_file = tmp / "sudo_dnf.log"
            os_release = tmp / "os-release"
            os_release.write_text("ID=fedora\nVERSION_ID=44\n", encoding="utf-8")

            installed_set = "\n".join(sorted(installed_rpms))
            _write_exec(
                bin_dir / "rpm",
                f"""#!/usr/bin/env bash
if [[ "$1" == "-q" ]]; then
    grep -Fxq -- "$2" <<'EOF'
{installed_set}
EOF
    exit $?
fi
exit 1
""",
            )
            _write_exec(
                bin_dir / "dnf",
                """#!/usr/bin/env bash
if [[ "$*" == *"repoquery"* ]]; then
    printf '%s\n' "${@: -1}"
    exit 0
fi
exit 0
""",
            )
            _write_exec(
                bin_dir / "sudo",
                f"""#!/usr/bin/env bash
printf '%s\\n' "$*" >> {str(log_file)!r}
exit 0
""",
            )
            for util in ("bash", "grep"):
                found = shutil.which(util)
                if found:
                    (bin_dir / util).symlink_to(found)
            for name in extra_bins:
                _write_exec(bin_dir / name, "#!/usr/bin/env bash\nexit 0\n")

            env = {
                "PATH": str(bin_dir),
                "HOME": str(tmp),
                "LME_OS_RELEASE_PATH": str(os_release),
            }
            res = subprocess.run(
                ["bash", str(SCRIPT), *args],
                capture_output=True,
                text=True,
                env=env,
                timeout=15,
            )
            logged = log_file.read_text(encoding="utf-8").splitlines() if log_file.exists() else []
            return res, logged

    def test_skips_ffmpeg_free_when_rpmfusion_ffmpeg_installed(self):
        res, logged = self._run_install(
            installed_rpms={"quickshell", "awww", "ffmpeg", "git"},
            extra_bins=("ffmpeg",),
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertEqual(len(logged), 1, msg=f"Expected one dnf call, got {logged}")
        tokens = logged[0].split()
        self.assertNotIn("ffmpeg-free", tokens)
        self.assertIn("niri", tokens)
        self.assertNotIn("git", tokens, "Already-installed packages should not be re-requested")

    def test_skips_firefox_when_another_browser_is_installed(self):
        res, logged = self._run_install(
            installed_rpms={"quickshell", "awww"},
            extra_bins=("helium",),
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertEqual(len(logged), 1)
        tokens = logged[0].split()
        self.assertNotIn("firefox", tokens)
        self.assertIn("ffmpeg-free", tokens, "ffmpeg-free should still be requested when no ffmpeg exists")

    def test_skips_sudo_dnf_when_all_packages_already_installed(self):
        # Simulate every package in preview already installed via rpm -q.
        preview = subprocess.run(
            ["bash", str(SCRIPT), "--optional"],
            capture_output=True,
            text=True,
            env={"PATH": "/usr/bin:/bin", "HOME": "/tmp"},
            timeout=10,
        )
        self.assertEqual(preview.returncode, 0)
        proposed_line = next(
            line for line in preview.stdout.splitlines() if line.startswith("Proposed command:")
        )
        pkgs = set(proposed_line.split("sudo dnf install ", 1)[1].split()) | {"awww", "ffmpeg", "firefox"}
        res, logged = self._run_install(installed_rpms=pkgs, extra_bins=("ffmpeg", "helium"))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        self.assertEqual(logged, [], msg=f"Expected zero sudo/dnf calls when all packages installed, got {logged}")
        self.assertIn("already installed", res.stdout.lower())


if __name__ == "__main__":
    unittest.main()
