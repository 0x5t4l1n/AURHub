from typing import Literal

from pydantic import BaseModel, ConfigDict


class Package(BaseModel):
    # Preserve package-manager metadata used by existing clients.
    model_config = ConfigDict(extra="allow")
    name: str
    version: str
    description: str | None = None
    repository: str | None = None
    source: Literal["pacman", "aur", "foreign"]
    installed: bool = False


class PackageList(BaseModel):
    results: list[Package]
    count: int


class SearchResult(PackageList):
    query: str
    source: Literal["all", "pacman", "aur"]
    warnings: list[str] | None = None


class Category(BaseModel):
    name: str
    description: str
    icon: str
    keywords: list[str]
    groups: list[str]


class CategoryList(BaseModel):
    results: list[Category]
    count: int


class CategoryPackages(PackageList):
    category: str


class UpdatePackage(BaseModel):
    name: str
    current_version: str
    new_version: str
    source: Literal["pacman", "aur"]
    repository: str | None = None


class UpdatesResult(BaseModel):
    results: list[UpdatePackage]
    count: int
    pacman_count: int
    aur_count: int


class ScanFinding(BaseModel):
    category: str
    severity: Literal["critical", "warning", "info"]
    description: str
    line_number: int
    line_content: str


class ScanResult(BaseModel):
    package_name: str
    risk_score: int
    findings: list[ScanFinding]
    scanned: bool
    risk_level: Literal["critical", "warning", "low", "safe", "unknown"]
    message: str | None = None
    reason: str | None = None


class OperationResult(BaseModel):
    model_config = ConfigDict(extra="allow")
    success: bool
    message: str
