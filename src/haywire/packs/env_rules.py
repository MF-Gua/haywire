from haywire.models import Finding, Project, Severity
from haywire.packs.base import Pack

PACK = Pack("env", detect=lambda p: bool(p.env_files))


@PACK.rule("HW401", "Environment file not protected from git")
def unprotected_env_file(project: Project) -> list[Finding]:
    findings = []
    for path in project.env_files:
        name = path.relative_to(project.root).as_posix()
        tracked = project.git_tracked is not None and name in project.git_tracked
        ignored = project.gitignore is not None and project.gitignore.match_file(name)
        if tracked:
            findings.append(Finding(
                "HW401", Severity.ERROR,
                f"{name} is tracked by git, so its contents are in the repository history",
                path, None,
                f"Run 'git rm --cached {name}', add it to .gitignore, and rotate every secret in it "
                "(history keeps the old versions)",
            ))
        elif not ignored:
            reason = "there is no .gitignore" if project.gitignore is None else "no .gitignore rule matches it"
            findings.append(Finding(
                "HW401", Severity.WARN,
                f"{name} is not ignored by git ({reason})",
                path, None,
                f"Add '{name}' to .gitignore and commit a {name}.example with dummy values instead",
            ))
    return findings