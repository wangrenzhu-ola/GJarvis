"""GJarvis MVP package.

GJarvis turns natural-language demand intake into structured GitHub Issue drafts
and a clear GCW handoff command.
"""

from .models import DemandCard, IssueDraft
from .parser import parse_demand
from .renderer import render_issue_draft

__all__ = ["DemandCard", "IssueDraft", "parse_demand", "render_issue_draft"]

__version__ = "0.1.0"
