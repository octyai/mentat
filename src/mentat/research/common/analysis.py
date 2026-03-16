"""Base class for research analyses that generate figures and data outputs.

Ported from PMA src/common/analysis.py (MIT license).
"""

from __future__ import annotations

import importlib
import inspect
import sys
from abc import ABC, abstractmethod
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from matplotlib.animation import FuncAnimation
    from matplotlib.figure import Figure

    from mentat.research.common.chart import ChartConfig


@dataclass
class AnalysisOutput:
    """Output from an analysis run."""

    figure: Figure | FuncAnimation | None = None
    data: pd.DataFrame | None = None
    chart: ChartConfig | None = None
    metadata: dict | None = None


class Analysis(ABC):
    """Base class for generating analysis outputs.

    Subclasses implement ``run()`` to produce figures and data.
    The ``save()`` method handles exporting to multiple formats.
    """

    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description

    @contextmanager
    def progress(self, description: str) -> Generator[None, None, None]:
        """Show a progress spinner while executing a block of code."""
        from tqdm import tqdm

        with tqdm(
            total=None,
            desc=description,
            bar_format="{desc}: {elapsed}",
            file=sys.stderr,
            leave=False,
        ) as pbar:
            yield
            pbar.update()

    @abstractmethod
    def run(self) -> AnalysisOutput:
        """Execute the analysis and return outputs."""
        ...

    def save(
        self,
        output_dir: Path | str,
        formats: list[str] | None = None,
        dpi: int = 300,
    ) -> dict[str, Path]:
        """Run the analysis and save outputs to the specified directory."""
        if formats is None:
            formats = ["png", "pdf", "csv"]

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        output = self.run()
        saved: dict[str, Path] = {}

        if output.figure is not None:
            import matplotlib.pyplot as plt
            from matplotlib.animation import FuncAnimation
            from matplotlib.figure import Figure

            fig_formats = [f for f in formats if f in ("png", "pdf", "svg", "gif")]
            for fmt in fig_formats:
                path = output_dir / f"{self.name}.{fmt}"
                if fmt == "gif" and isinstance(output.figure, FuncAnimation):
                    output.figure.save(path, writer="pillow", dpi=dpi)
                elif fmt != "gif" and isinstance(output.figure, Figure):
                    output.figure.savefig(path, dpi=dpi, bbox_inches="tight")
                else:
                    continue
                saved[fmt] = path

            if isinstance(output.figure, Figure):
                plt.close(output.figure)

        if output.data is not None and "csv" in formats:
            path = output_dir / f"{self.name}.csv"
            output.data.to_csv(path, index=False)
            saved["csv"] = path

        if output.chart is not None and "json" in formats:
            path = output_dir / f"{self.name}.json"
            path.write_text(output.chart.to_json())
            saved["json"] = path

        return saved

    @classmethod
    def load(cls, analysis_dir: Path | str | None = None) -> list[type[Analysis]]:
        """Scan directory for Analysis subclass implementations."""
        if analysis_dir is None:
            analysis_dir = Path(__file__).parent.parent / "analysis"
        analysis_dir = Path(analysis_dir)
        if not analysis_dir.exists():
            return []

        analyses: list[type[Analysis]] = []

        for py_file in analysis_dir.glob("**/*.py"):
            if py_file.name.startswith("_"):
                continue

            relative_path = py_file.relative_to(analysis_dir)
            module_parts = relative_path.with_suffix("").parts
            module_name = "mentat.research.analysis." + ".".join(module_parts)
            try:
                module = importlib.import_module(module_name)
            except ImportError:
                continue

            for _, obj in inspect.getmembers(module, inspect.isclass):
                if issubclass(obj, cls) and obj is not cls and not inspect.isabstract(obj):
                    analyses.append(obj)

        return analyses
