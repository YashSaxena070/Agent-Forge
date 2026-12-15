"""Typed contracts passed between agents."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

StackName = Literal["static", "node", "fastapi"]


class PageSpec(BaseModel):
    name: str = Field(description="Human name, e.g. 'Menu'")
    path: str = Field(description="URL path, e.g. '/' or '/menu'")
    purpose: str
    sections: list[str] = Field(default_factory=list)

    @field_validator("path")
    @classmethod
    def _normalize(cls, v: str) -> str:
        v = "/" + v.strip().strip("/")
        return v.removesuffix(".html") if v != "/" else v


class EntitySpec(BaseModel):
    name: str
    fields: list[str] = Field(description="e.g. ['name:str', 'email:str', 'message:str']")


class ProductSpec(BaseModel):
    app_name: str = Field(description="Short product name, e.g. 'Leaf & Kettle Tea Cafe'")
    slug: str = Field(description="lowercase-kebab-case identifier, max 40 chars")
    summary: str
    stack: StackName = Field(
        description="'static' for informational sites with no server logic; 'node' (Node.js + Express) "
        "when the app needs a backend: stored form submissions, data, an API; 'fastapi' only if Python is asked for"
    )
    pages: list[PageSpec] = Field(min_length=1, max_length=8)
    features: list[str] = Field(default_factory=list)
    entities: list[EntitySpec] = Field(default_factory=list)
    style: str = Field(default="", description="Visual direction: palette, typography, tone")
    acceptance_criteria: list[str] = Field(min_length=1, max_length=15)

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        import re

        v = re.sub(r"[^a-z0-9-]+", "-", v.lower()).strip("-")[:40]
        return v or "app"


class FilePlan(BaseModel):
    path: str
    purpose: str


class ArchitecturePlan(BaseModel):
    files: list[FilePlan] = Field(min_length=1)
    notes: str = ""


class TestReport(BaseModel):
    passed: bool
    total: int = 0
    failed: int = 0
    output: str = ""
    runner: str = ""
    duration_seconds: float = 0.0


class Finding(BaseModel):
    severity: Literal["low", "medium", "high"]
    rule: str
    file: str
    line: int = 0
    message: str


class SecurityReport(BaseModel):
    findings: list[Finding] = Field(default_factory=list)

    @property
    def blocking(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "high"]


class ReviewReport(BaseModel):
    score: int = Field(ge=0, le=10, description="Overall quality 0-10")
    approved: bool
    strengths: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list, description="Concrete, fixable problems")


class Deployment(BaseModel):
    target_id: str | None = None
    target_name: str = "local"
    image: str
    container: str
    url: str
    port: int
    status: Literal["healthy", "unhealthy", "failed"] = "healthy"
