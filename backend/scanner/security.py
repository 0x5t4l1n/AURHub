"""
PKGBUILD Security Scanner for ArchStore.
Analyzes PKGBUILD files for suspicious or dangerous patterns.
"""

import re
import shlex
from dataclasses import dataclass, field

@dataclass
class ScanFinding:
    """A single security finding."""
    severity: str  # "critical", "warning", "info"
    category: str
    description: str
    line_number: int = 0
    line_content: str = ""


@dataclass
class ScanResult:
    """Complete scan result."""
    package_name: str
    risk_score: int = 0  # 0-100
    findings: list = field(default_factory=list)
    scanned: bool = False

    def to_dict(self) -> dict:
        return {
            "package_name": self.package_name,
            "risk_score": self.risk_score,
            "findings": [
                {
                    "severity": f.severity,
                    "category": f.category,
                    "description": f.description,
                    "line_number": f.line_number,
                    "line_content": f.line_content,
                }
                for f in self.findings
            ],
            "scanned": self.scanned,
            "risk_level": _risk_level(self.risk_score),
        }


def _risk_level(score: int) -> str:
    if score >= 70:
        return "critical"
    elif score >= 40:
        return "warning"
    elif score >= 10:
        return "low"
    return "safe"


# --- Pattern Definitions ---

CRITICAL_PATTERNS = [
    (r'curl\s+.*\|\s*(ba)?sh', "Remote code execution via curl pipe to shell"),
    (r'wget\s+.*\|\s*(ba)?sh', "Remote code execution via wget pipe to shell"),
    (r'curl\s+.*\|\s*python', "Remote code execution via curl pipe to python"),
    (r'eval\s*\$\(', "Dynamic code evaluation with command substitution"),
    (r'rm\s+-rf\s+(/\s|/\*|/home|/etc|/usr|/var)', "Dangerous recursive deletion of system paths"),
    (r'chmod\s+[0-7]*777', "Setting world-writable permissions"),
    (r'chmod\s+\+s', "Setting SUID/SGID bit"),
    (r'/dev/tcp/', "Direct TCP socket access"),
    (r'nc\s+-[el]', "Netcat listener (possible backdoor)"),
    (r'mkfifo.*\|.*sh', "Named pipe shell redirect (possible backdoor)"),
    (r'\b(ba)?sh\s+<\(\s*(curl|wget)\b', "Remote code execution via process substitution"),
    (r'\bsource\s+<\(\s*(curl|wget)\b', "Remote code execution via process substitution"),
    (r'\b(ba)?sh\s+-c\s+["\']?\$\(\s*(curl|wget)\b', "Remote code execution via command substitution"),
]

WARNING_PATTERNS = [
    (r'curl\s+', "Network request using curl"),
    (r'wget\s+', "Network request using wget"),
    (r'git\s+clone', "Git clone operation"),
    (r'pip\s+install', "Python pip install (may bypass pacman)"),
    (r'npm\s+install\s+-g', "Global npm install"),
    (r'sudo\s+', "Sudo usage in PKGBUILD"),
    (r'systemctl\s+(enable|start)', "Enabling/starting services"),
    (r'dd\s+if=', "Direct disk write with dd"),
    (r'mkfs\.', "Filesystem formatting command"),
    (r'eval\s+', "Use of eval"),
    (r'exec\s+', "Use of exec"),
]

INFO_PATTERNS = [
    (r'source=\(', "Source file declarations"),
    (r'makedepends=', "Build dependencies declared"),
    (r'^depends=', "Runtime dependencies declared"),
    (r'check\(\)', "Check function present (good practice)"),
]


def _read_source_arrays(content: str) -> dict[str, list[str]]:
    arrays = {}
    pattern = r"^\s*((?:source|sha256sums|sha512sums|b2sums)(?:_[A-Za-z0-9_]+)?)=\((.*?)\)"
    for name, values in re.findall(pattern, content, re.MULTILINE | re.DOTALL):
        try:
            arrays[name] = shlex.split(values, comments=True)
        except ValueError:
            continue
    return arrays


def _add_verification_findings(result: ScanResult, content: str):
    arrays = _read_source_arrays(content)
    algorithms = ("sha256sums", "sha512sums", "b2sums")
    has_checksums = any(
        value != "SKIP"
        for key, values in arrays.items()
        if key.split("_", 1)[0] in algorithms
        for value in values
    )
    has_non_vcs_source = any(
        not value.split("::", 1)[-1].startswith(("git+", "hg+", "svn+", "bzr+", "fossil+"))
        for key, values in arrays.items() if key == "source" or key.startswith("source_")
        for value in values
    )
    has_sources = any(values for key, values in arrays.items() if key == "source" or key.startswith("source_"))
    if not has_checksums and (not has_sources or has_non_vcs_source):
        result.findings.append(ScanFinding(
            severity="warning",
            category="missing_verification",
            description="No strong checksum verification (sha256/sha512/b2) found",
        ))
        result.risk_score += 10

    for key, sources in arrays.items():
        if key != "source" and not key.startswith("source_"):
            continue
        suffix = key.removeprefix("source")
        checksums = [arrays.get(algorithm + suffix, []) for algorithm in algorithms]
        for index, source in enumerate(sources):
            location = source.split("::", 1)[-1]
            uses_vcs = location.startswith(("git+", "hg+", "svn+", "bzr+", "fossil+"))
            verified = any(index < len(entries) and entries[index] != "SKIP" for entries in checksums)
            if not uses_vcs and not verified:
                result.findings.append(ScanFinding(
                    severity="warning",
                    category="unverified_source",
                    description=f"Source entry {index + 1} in {key} has no strong checksum",
                ))
                result.risk_score += 5
            if location.startswith("http://") or "+http://" in location:
                result.findings.append(ScanFinding(
                    severity="warning",
                    category="insecure_transport",
                    description=f"Source entry {index + 1} in {key} uses HTTP",
                ))
                result.risk_score += 5


def related_source_paths(content: str, limit: int = 12) -> tuple[list[str], bool]:
    """Read literal install and source declarations without evaluating shell code."""
    paths = {}
    remote = False
    for match in re.finditer(r"^\s*(?:install=([^\n]+)|source(?:_\w+)?=\((.*?)\))",
                             content, re.MULTILINE | re.DOTALL):
        try:
            values = shlex.split(match.group(1) or match.group(2), comments=True)
        except ValueError:
            continue
        for value in values:
            if "://" in value:
                remote = True
                continue
            if (re.fullmatch(r"[a-zA-Z0-9_.+-]+(?:/[a-zA-Z0-9_.+-]+)*", value)
                    and all(part not in (".", "..") for part in value.split("/"))
                    and value != "PKGBUILD"):
                paths[value] = None
    return list(paths)[:limit], remote or len(paths) > limit


def add_related_findings(result: ScanResult, path: str, content: str):
    findings = scan_pkgbuild(result.package_name, content).findings
    for finding in findings:
        if finding.category not in ("dangerous_command", "suspicious_command"):
            continue
        finding.description = f"{path}: {finding.description}"
        result.findings.append(finding)
        weight = 25 if finding.severity == "critical" else 5
        result.risk_score = min(100, result.risk_score + weight)


def scan_pkgbuild(package_name: str, content: str) -> ScanResult:
    """
    Scan a PKGBUILD file for security issues.
    Returns a ScanResult with findings and risk score.
    """
    result = ScanResult(package_name=package_name, scanned=True)

    if not content or not content.strip():
        result.findings.append(ScanFinding(
            severity="warning",
            category="empty",
            description="PKGBUILD is empty or could not be retrieved",
        ))
        result.risk_score = 20
        return result

    # Join backslash-continued physical lines into logical lines so that
    # patterns spanning a continuation (e.g. "curl ... \" + "| sh") match.
    # Each logical line keeps the line number where it starts. A comment line
    # is never continued: a trailing backslash inside a comment does not
    # continue in shell, so it must not swallow the following command.
    seen_patterns = set()
    has_check = False
    logical_lines = []
    buf = None
    start = 0
    for i, line in enumerate(content.split("\n"), 1):
        if buf is None:
            start, buf = i, line
            if line.strip().startswith("#"):
                logical_lines.append((start, buf))
                buf = None
                continue
        else:
            buf += " " + line.strip()
        if buf.rstrip().endswith("\\"):
            buf = buf.rstrip()[:-1]
            continue
        logical_lines.append((start, buf))
        buf = None
    if buf is not None:
        logical_lines.append((start, buf))

    for i, line in logical_lines:
        stripped = line.strip()
        # Skip comments
        if stripped.startswith("#"):
            continue

        # Check critical patterns
        for pattern, description in CRITICAL_PATTERNS:
            if pattern not in seen_patterns and re.search(pattern, stripped, re.IGNORECASE):
                seen_patterns.add(pattern)
                result.findings.append(ScanFinding(
                    severity="critical",
                    category="dangerous_command",
                    description=description,
                    line_number=i,
                    line_content=stripped[:200],
                ))
                result.risk_score += 25

        # Check warning patterns
        for pattern, description in WARNING_PATTERNS:
            if pattern not in seen_patterns and re.search(pattern, stripped, re.IGNORECASE):
                seen_patterns.add(pattern)
                result.findings.append(ScanFinding(
                    severity="warning",
                    category="suspicious_command",
                    description=description,
                    line_number=i,
                    line_content=stripped[:200],
                ))
                result.risk_score += 5

        if re.match(r"^(?:function\s+)?check\s*\(\s*\)\s*(?:\{|$)", stripped):
            has_check = True

        # Check info patterns
        for pattern, description in INFO_PATTERNS:
            if pattern not in seen_patterns and re.search(pattern, stripped, re.IGNORECASE):
                seen_patterns.add(pattern)
                result.findings.append(ScanFinding(
                    severity="info",
                    category="metadata",
                    description=description,
                    line_number=i,
                    line_content=stripped[:200],
                ))

    _add_verification_findings(result, content)

    # Check for missing check() function
    if not has_check:
        result.findings.append(ScanFinding(
            severity="info",
            category="best_practice",
            description="No check() function defined (testing not enforced)",
        ))

    # Cap score at 100
    result.risk_score = min(100, result.risk_score)

    return result
